"""DataWave Server and API (FastAPI with native HTTP fallback).

Integrates the deterministic Python engine (Monte Carlo simulation and Quay vs. Dry Port
cost matrix) with the executive frontend (index.html) and SQLite database.
"""
from __future__ import annotations

import json
import logging
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger(__name__)

# Ensure the datawave package is importable regardless of where the script is run from
HERE = Path(__file__).resolve().parent
WORKSPACE_ROOT = HERE.parent
if str(WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(WORKSPACE_ROOT))

from datawave.engine.cost import (
    calculate_curve_and_break_even,
    calculate_dry_port_cost,
    calculate_quay_storage,
    generate_recommendation,
    load_tariffs,
)
from datawave.engine.risk import simulate_dwell_monte_carlo
from datawave.schemas import ExtractedOperation

HERE = Path(__file__).parent
SCENARIOS_FILE = HERE / "mock_scenarios.json"
HTML_FILE = HERE / "datawave-6-1.html"
if not HTML_FILE.exists():
    HTML_FILE = HERE / "index.html"

# Global in-memory session state holding the latest pipeline or simulation result
last_pipeline_result: Optional[Dict[str, Any]] = None


def get_last_pipeline_result() -> Optional[Dict[str, Any]]:
    """Returns the latest pipeline or simulation result recorded in the session."""
    return last_pipeline_result


def set_last_pipeline_result(result: Dict[str, Any]) -> None:
    """Updates the global in-memory state of the latest pipeline or simulation result."""
    global last_pipeline_result
    last_pipeline_result = result


def load_mock_scenarios() -> List[Dict[str, Any]]:
    """Loads the scenarios defined in mock_scenarios.json."""
    if not SCENARIOS_FILE.exists():
        raise FileNotFoundError(f"Scenarios file not found: {SCENARIOS_FILE}")
    with open(SCENARIOS_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def _extract_fob_value(fob_str: str) -> float:
    """Converts 'USD 128,500.00' or 'US$ 128.500,00' to float (128500.0)."""
    s = re.sub(r"[^\d.,]", "", fob_str)
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."):
            s = s.replace(".", "").replace(",", ".")
        else:
            s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return 50000.0


def _extract_free_time(ft_str: str) -> int:
    """Extracts integer days from '5 days · USD 150/day (MSC)'."""
    m = re.search(r"(\d+)\s*(?:days|dias)", ft_str, re.IGNORECASE)
    return int(m.group(1)) if m else 7


def _extract_daily_demurrage(ft_str: str) -> float:
    """Extracts daily rate from 'USD 150/day' or 'US$ 150/dia'."""
    m = re.search(r"(?:USD|US\$)\s*(\d+(?:[.,]\d+)?)", ft_str, re.IGNORECASE)
    if m:
        return float(m.group(1).replace(",", "."))
    return 150.0


def calculate_dynamic_scenario(base_scenario: Dict[str, Any], exchange_rate_usd_brl: float = 5.50) -> Dict[str, Any]:
    """Runs the scenario through the deterministic Risk (Module B) and Cost (Modules C/D) engines."""
    c = dict(base_scenario)

    fob_value = _extract_fob_value(c.get("batch_fob", "USD 50,000.00"))
    free_time = _extract_free_time(c.get("free_time", "7 days"))
    dem_usd = _extract_daily_demurrage(c.get("free_time", "USD 150/day"))

    # Extract risk flags from metadata
    importer = c.get("importer_type", "")
    aeo_operator = ("AEO" in importer or "OEA" in importer) and ("Non-AEO" not in importer and "Não-OEA" not in importer)

    alert_text = (c.get("alert_text", "") + " " + c.get("alert_type", "")).upper()
    consenting_agency = any(ag in alert_text for ag in ["MAPA", "ANVISA", "INMETRO", "IBAMA", "VIGIAGRO"])

    discrepancies = []
    cat_status = c.get("catalog_status", "")
    if c.get("catalog_badge_class") == "missing" or "missing" in cat_status.lower() or "empty" in cat_status.lower():
        discrepancies.append(f"Catalog inconsistency: {cat_status}")

    # Build Pydantic model
    op = ExtractedOperation(
        ncm=c.get("ncm", "2204.21.00"),
        description=c.get("scenario_name", "General Cargo"),
        batch_value_usd=fob_value,
        container_count=2 if "2x" in c.get("route_detail", "") else 1,
        discharge_port="Santos",
        discrepancies=discrepancies,
    )

    tariffs = load_tariffs()
    tariffs.exchange_rate_usd_brl = exchange_rate_usd_brl
    tariffs.free_time_demurrage_days = free_time
    tariffs.demurrage_daily_usd = dem_usd

    # 1. Deterministic Monte Carlo simulation (Module B)
    risk = simulate_dwell_monte_carlo(
        operation=op,
        consenting_agency=consenting_agency,
        aeo_operator=aeo_operator,
        free_time_days=free_time,
        seed=42,
        n_samples=5000,
    )

    # 2. Cost Matrix & Recommendation (Modules C and D)
    rec = generate_recommendation(op, tariffs, risk.days_distribution)
    be_day, _ = calculate_curve_and_break_even(op, tariffs, max_days=30)

    # 3. Consolidate with frontend layout
    projected_dwell = int(round(risk.p90_dwell if rec.recommended_option == "DRY_PORT" else risk.mean_dwell))
    excess_days = max(0, projected_dwell - free_time)
    demurrage_brl = round(excess_days * dem_usd * exchange_rate_usd_brl * op.container_count, 2)
    demurrage_usd_tot = round(excess_days * dem_usd * op.container_count, 2)
    storage_brl = round(calculate_quay_storage(projected_dwell, op, tariffs), 2)
    total_quay_brl = round(demurrage_brl + storage_brl, 2)

    total_dry_port_brl, _, _, _ = calculate_dry_port_cost(
        min(projected_dwell, 5), op, tariffs
    )
    total_dry_port_brl = round(total_dry_port_brl, 2)
    savings_brl = round(abs(total_quay_brl - total_dry_port_brl), 2)

    # Update calculated values in scenario object
    c["retention_prob"] = f"{int(round(risk.free_time_breach_probability * 100))}%"
    c["quay_time"] = f"{projected_dwell} days ({excess_days}-day overrun)" if excess_days > 0 else f"{projected_dwell} days (Within Free Time)"
    c["quay_demurrage"] = f"USD {demurrage_usd_tot:,.2f} (BRL {demurrage_brl:,.2f})" if excess_days > 0 else "BRL 0.00"
    c["quay_storage"] = f"BRL {storage_brl:,.2f}"
    c["quay_total"] = f"BRL {total_quay_brl:,.2f}"
    c["dry_port_total"] = f"BRL {total_dry_port_brl:,.2f}"

    if rec.recommended_option == "DRY_PORT":
        c["savings"] = f"Savings of BRL {savings_brl:,.2f} at Dry Port (Scenario C)"
        c["decision_title"] = "Route to Secondary Zone — Scenario C"
        c["impact_savings"] = f"BRL {savings_brl:,.0f}"
        c["impact_risk"] = c["retention_prob"]
        c["impact_demurrage"] = "0 days"
    else:
        c["savings"] = f"Quay is BRL {savings_brl:,.2f} more advantageous than Dry Port!"
        c["decision_title"] = "Direct Over-Water Clearance at Quay — Scenario A"
        c["impact_savings"] = f"BRL {savings_brl:,.0f}"
        c["impact_risk"] = c["retention_prob"]
        c["impact_demurrage"] = "0 days"

    c["p90_days"] = risk.p90_dwell
    c["break_even_day"] = be_day
    c["engine_source"] = "DataWave Deterministic Engine v1.0"

    # 4. Timeline and Real Route
    milestone2_end = max(free_time + 1, projected_dwell)
    final_destination = c.get("final_destination", "Anapolis/GO (DAA)" if ("3808" in op.ncm or "2106" in op.ncm) else "Sao Paulo/SP")
    origin_scn = c.get("origin", "China (Qingdao)" if "3808" in op.ncm else ("China (Shenzhen)" if "8525" in op.ncm else "Argentina (Buenos Aires)"))
    discharge_port = c.get("discharge_port", "Santos/SP")
    route_fmt = c.get("route", f"{origin_scn} → {discharge_port} → {final_destination}")

    c["route"] = route_fmt
    c["origin"] = origin_scn
    c["discharge_port"] = discharge_port
    c["final_destination"] = final_destination
    c["route_detail"] = c.get("route_detail", "TEUs recorded in Logcomex history")
    c["suppliers"] = c.get("suppliers", "66 importers / 153 exporters (Logcomex)")
    c["batch_fob"] = c.get("batch_fob", f"USD {fob_value:,.2f}")
    c["annual_market_fob"] = c.get("annual_market_fob", "USD 1.037 billion" if "3808" in op.ncm else "USD 412 million")

    if "timeline" not in c or not c["timeline"]:
        c["timeline"] = [
            {
                "day_range": f"0 to {free_time} days",
                "phase": "Contractual Free Time",
                "quay_status": "Quay: No demurrage (USD 0.00)",
                "dry_port_status": "Dry Port: Removal under DTC/DTE initiated",
                "details": f"Berthing and discharge at Port of Santos. DUIMP registration and document reception during the {free_time}-day free time window.",
            },
            {
                "day_range": f"{free_time} to {milestone2_end} days",
                "phase": f"Inspection and Customs Clearance ({risk.most_likely_channel.upper()})",
                "quay_status": f"Quay: Progressive demurrage of USD {dem_usd:.0f}/day + tiered storage",
                "dry_port_status": "Dry Port: Fast stripping on day 2 and container returned (Demurrage BRL 0.00)",
                "details": f"Parameterization into {risk.most_likely_channel.upper()} channel and customs inspection. At the quay, USD daily charges apply; at the dry port, full financial protection.",
            },
            {
                "day_range": f"{milestone2_end}+ days",
                "phase": "Clearance, Transit, and Final Delivery",
                "quay_status": "Quay: Road loading with high accumulated demurrage",
                "dry_port_status": f"Dry Port: Protected loading to {final_destination}",
                "details": f"Issuance of Import Proof (CI), RFB release, road loading, and transit to {final_destination}.",
            },
        ]
    return c


def run_custom_simulation(params: Dict[str, Any]) -> Dict[str, Any]:
    """Runs an end-to-end simulation from user-provided parameters."""
    global last_pipeline_result
    ncm = params.get("ncm", "8481.80.95")
    batch_value = float(params.get("batch_value_usd", 50000.0))
    cont_count = int(params.get("container_count", 1))
    free_time = int(params.get("free_time_days", 7))
    dem_usd = float(params.get("demurrage_daily_usd", 150.0))
    fx = float(params.get("exchange_rate_usd_brl", 5.20))
    agency = bool(params.get("consenting_agency", False))
    aeo = bool(params.get("aeo_operator", False))
    discrepancies = params.get("discrepancies", [])

    op = ExtractedOperation(
        ncm=ncm,
        description=params.get("description", "Custom Operation"),
        batch_value_usd=batch_value,
        container_count=cont_count,
        discrepancies=discrepancies,
    )
    tariffs = load_tariffs()
    tariffs.exchange_rate_usd_brl = fx
    tariffs.free_time_demurrage_days = free_time
    tariffs.demurrage_daily_usd = dem_usd

    risk = simulate_dwell_monte_carlo(
        operation=op,
        consenting_agency=agency,
        aeo_operator=aeo,
        free_time_days=free_time,
        seed=42,
        n_samples=5000,
    )
    rec = generate_recommendation(op, tariffs, risk.days_distribution)

    res_sim = {
        "recommended_option": rec.recommended_option,
        "break_even_day": rec.break_even_day,
        "expected_savings_brl": rec.expected_savings_brl,
        "estimated_savings_brl": rec.expected_savings_brl,
        "expected_quay_cost_brl": rec.expected_quay_cost_brl,
        "expected_dry_port_cost_brl": rec.expected_dry_port_cost_brl,
        "free_time_breach_probability": rec.free_time_breach_probability,
        "p90_dwell_days": rec.p90_dwell_days,
        "justification": rec.justification,
        "days_distribution": risk.days_distribution,
    }

    # Update global in-memory state with simulation operational context
    dest_sim = params.get("final_destination", "Importer Plant")
    origin_sim = params.get("origin", "International Origin")
    port_sim = params.get("discharge_port", "Santos/SP")
    p90_val = int(round(rec.p90_dwell_days))

    last_pipeline_result = {
        "execution_source": "simulation",
        "operation": op.model_dump(mode="json"),
        "trade_route": {
            "ncm": ncm,
            "origin": origin_sim,
            "discharge_port": port_sim,
            "final_destination": dest_sim,
            "formatted_route": f"{origin_sim} → {port_sim} → {dest_sim}",
            "batch_fob_usd": batch_value,
        },
        "risk": risk.model_dump(),
        "cost": res_sim,
        "correction_plan": {"total_discrepancies": len(discrepancies), "corrections": []},
        "timeline": [
            {
                "day_range": f"0 to {free_time} days",
                "phase": "Contractual Free Time",
                "quay_status": "Quay: No demurrage (USD 0.00)",
                "dry_port_status": "Dry Port: Preventive removal under DTC/DTE initiated",
                "details": f"Berthing at {port_sim} and discharge of {cont_count} container(s).",
            },
            {
                "day_range": f"{free_time} to {p90_val} days",
                "phase": f"Customs Inspection ({risk.most_likely_channel.upper()})",
                "quay_status": f"Quay: Progressive demurrage of USD {dem_usd:.0f}/day + storage",
                "dry_port_status": "Dry Port: Fast stripping and demurrage exemption",
                "details": f"Customs inspection in {risk.most_likely_channel.upper()} channel.",
            },
            {
                "day_range": f"{p90_val}+ days",
                "phase": "Clearance Completed and Final Transit",
                "quay_status": "Quay: Port release and road dispatch",
                "dry_port_status": f"Dry Port: Protected loading to {dest_sim}",
                "details": f"Issuance of CI and road transport to {dest_sim}.",
            },
        ],
    }

    return res_sim


def build_operational_context_block(ctx: Optional[Dict[str, Any]]) -> str:
    """Builds the standardized DATAWAVE SESSION OPERATIONAL CONTEXT block from pipeline or scenario data."""
    if not ctx:
        return ""

    op = ctx.get("operation") or {}
    route_obj = ctx.get("trade_route") or {}

    route = (
        route_obj.get("formatted_route")
        or op.get("full_route")
        or ctx.get("route")
        or "Santos/SP"
    )
    ncm = op.get("ncm") or route_obj.get("ncm") or ctx.get("ncm") or "N/A"
    merchandise = op.get("description") or ctx.get("scenario_name") or ctx.get("description") or "General Cargo"

    fob_raw = op.get("batch_value_usd") or route_obj.get("batch_fob_usd") or ctx.get("batch_fob") or "N/A"
    if isinstance(fob_raw, (int, float)):
        fob_str = f"USD {fob_raw:,.2f}"
    else:
        fob_str = str(fob_raw)

    cont_count = op.get("container_count") or ctx.get("container_count") or 1

    discs = op.get("discrepancies") or ctx.get("discrepancies") or []
    if not discs and ctx.get("alert_text"):
        discs = [f"{ctx.get('alert_text')} ({ctx.get('alert_type', '')})"]
    if not discs and ctx.get("catalog_status") and "missing" in str(ctx.get("catalog_status")).lower():
        discs = [f"Catalog inconsistency: {ctx.get('catalog_status')}"]
    discs_str = "; ".join(discs) if discs else "No blocking discrepancies detected"

    risk_obj = ctx.get("risk") or {}
    channel = risk_obj.get("most_likely_channel") or ctx.get("alert_type") or "Green"
    p50 = risk_obj.get("p50_dwell")
    p90 = risk_obj.get("p90_dwell") or ctx.get("p90_days")
    if p50 is not None and p90 is not None:
        dwell_str = f"P50 = {float(p50):.1f} days | P90 = {float(p90):.1f} days"
    elif p90 is not None:
        dwell_str = f"P90 = {float(p90):.1f} days"
    else:
        dwell_str = ctx.get("quay_time") or "Per port parameters"

    cost_obj = ctx.get("cost") or {}
    decision = (
        cost_obj.get("recommended_option")
        or ctx.get("decision_title")
        or ctx.get("recommended_option")
        or "Analysis in progress"
    )

    savings_raw = cost_obj.get("expected_savings_brl") or ctx.get("impact_savings") or ctx.get("savings") or "BRL 0.00"
    if isinstance(savings_raw, (int, float)):
        savings_str = f"BRL {savings_raw:,.2f}"
    else:
        savings_str = str(savings_raw)

    quay_raw = cost_obj.get("expected_quay_cost_brl") or ctx.get("quay_total") or "N/A"
    if isinstance(quay_raw, (int, float)):
        quay_str = f"BRL {quay_raw:,.2f}"
    else:
        quay_str = str(quay_raw)

    dry_port_raw = cost_obj.get("expected_dry_port_cost_brl") or ctx.get("dry_port_total") or "N/A"
    if isinstance(dry_port_raw, (int, float)):
        dry_port_str = f"BRL {dry_port_raw:,.2f}"
    else:
        dry_port_str = str(dry_port_raw)

    opinion_obj = ctx.get("opinion") or {}
    if isinstance(opinion_obj, dict) and opinion_obj.get("text"):
        opinion_summary = opinion_obj.get("text", "")[:250].replace("\n", " ") + "..."
    else:
        opinion_summary = f"Prescriptive recommendation of {decision} with savings of {savings_str}."

    timeline_obj = ctx.get("timeline") or []
    if timeline_obj and isinstance(timeline_obj, list):
        phases = []
        for st in timeline_obj:
            if isinstance(st, dict):
                phases.append(f"{st.get('day_range', '')}: {st.get('phase', '')}")
        timeline_str = " | ".join(phases) if phases else "3 operational stages configured"
    else:
        timeline_str = "Schedule per regulatory deadlines"

    return (
        "DATAWAVE SESSION OPERATIONAL CONTEXT:\n"
        f"- Operation Route: {route}\n"
        f"- Tariff Classification (NCM): {ncm}\n"
        f"- Declared Merchandise: {merchandise}\n"
        f"- Volume: {cont_count} container(s)\n"
        f"- Declared FOB Value: {fob_str}\n"
        f"- Catalog and Document Discrepancies: {discs_str}\n"
        f"- Parameterized Channel: {channel}\n"
        f"- Projected Dwell Time: {dwell_str}\n"
        f"- Recommended Decision: {decision}\n"
        f"- Calculated Financial Savings: {savings_str}\n"
        f"- Projected Quay Cost: {quay_str}\n"
        f"- Projected Dry Port Cost: {dry_port_str}\n"
        f"- Timeline: {timeline_str}\n"
        f"- Opinion Summary: {opinion_summary}"
    )


def generate_assistant_response(
    message: str,
    scenario_idx: int = 0,
    context: Optional[Dict[str, Any]] = None,
) -> str:
    """Generates a consultative technical response from the DataWave Agent grounded in global context or active scenario."""
    global last_pipeline_result
    ctx = context or last_pipeline_result
    if ctx:
        op = ctx.get("operation") or {}
        route_obj = ctx.get("trade_route") or {}
        risk_obj = ctx.get("risk") or {}
        cost_obj = ctx.get("cost") or {}

        name = op.get("description") or ctx.get("scenario_name") or "Audited Operation"
        ncm = op.get("ncm") or ctx.get("ncm") or "N/A"
        route = route_obj.get("formatted_route") or op.get("full_route") or ctx.get("route") or "Santos/SP"
        fob = op.get("batch_value_usd") or route_obj.get("batch_fob_usd") or ctx.get("batch_fob") or "N/A"
        fob_str = f"USD {fob:,.2f}" if isinstance(fob, (int, float)) else str(fob)

        prob_val = risk_obj.get("free_time_breach_probability")
        prob = f"{int(round(float(prob_val) * 100))}%" if prob_val is not None else ctx.get("retention_prob", "N/A")

        decision = cost_obj.get("recommended_option") or ctx.get("decision_title") or "Analysis Completed"

        econ = cost_obj.get("expected_savings_brl") or ctx.get("savings") or "BRL 0.00"
        savings = f"BRL {econ:,.2f}" if isinstance(econ, (int, float)) else str(econ)

        quay = cost_obj.get("expected_quay_cost_brl") or ctx.get("quay_total") or "N/A"
        quay_tot = f"BRL {quay:,.2f}" if isinstance(quay, (int, float)) else str(quay)

        dry_port = cost_obj.get("expected_dry_port_cost_brl") or ctx.get("dry_port_total") or "N/A"
        dry_port_tot = f"BRL {dry_port:,.2f}" if isinstance(dry_port, (int, float)) else str(dry_port)

        discs = op.get("discrepancies") or ctx.get("discrepancies") or []
        discs_str = "; ".join(discs) if discs else "No blocking discrepancies detected"
    else:
        scenarios = load_mock_scenarios()
        idx = max(0, min(scenario_idx, len(scenarios) - 1))
        c_raw = scenarios[idx]
        c = calculate_dynamic_scenario(c_raw)
        name = c.get("scenario_name", f"Scenario {idx+1}")
        ncm = c.get("ncm", "N/A")
        route = c.get("route", "Santos")
        fob_str = str(c.get("batch_fob", "N/A"))
        prob = c.get("retention_prob", "N/A")
        decision = c.get("decision_title", "")
        savings = c.get("savings", "")
        quay_tot = c.get("quay_total", "")
        dry_port_tot = c.get("dry_port_total", "")
        discs_str = c.get("alert_text", "No blocking non-conformities")

    q = message.lower()

    if any(k in q for k in ("mcp", "connection", "auth", "online", "status")):
        from datawave.auth_manager import is_token_expired, load_token_data
        data = load_token_data()
        if not data.get("access_token") or is_token_expired(data):
            return (
                "The Logcomex MCP Agent requires active OAuth authentication. "
                "To connect the live agent, use the connection button or visit /api/agent/authenticate."
            )
        return "The Logcomex MCP Agent has registered credentials and is ready to execute real-time queries."

    intent_responses = [
        (("who are you", "what do you do", "how does it work", "role", "help", "capabilities", "skills"),
         "I act as the DataWave Customs Agent connected to the Logcomex AI ecosystem. "
         "I perform preventive DUIMP and product catalog audits, probabilistic customs retention prediction "
         "in Santos (Monte Carlo P50/P90), comparative Quay vs. Dry Port cost matrices, and formal technical opinion drafting with DTC/DTE prescription."),
        (("route", "origin", "path", "itinerary"),
         f"The route of the operation under analysis in the DataWave session is: {route}. Declared merchandise: {name} (NCM {ncm}), with FOB value of {fob_str}."),
        (("spreadsheet", "discrepanc", "inconsistenc"),
         f"In the audit conducted for merchandise {name} (NCM {ncm}), the following findings were identified: {discs_str}."),
        (("cost", "price", "value", "financial", "demurrage", "storage"),
         f"In the comparative cost analysis for {name}, clearance at the Quay is projected at {quay_tot}, "
         f"while removal to the Dry Port totals {dry_port_tot}. Economic differential: {savings}."),
        (("risk", "retention", "probability", "channel", "customs"),
         f"For merchandise {name} (NCM {ncm}), our stochastic model calculated a retention probability of {prob}. "
         f"This stems from the NCM's historical sample and the regulatory agencies associated with the operation."),
        (("recommend", "decision", "suggest", "prescri", "where", "best option"),
         f"The prescriptive recommendation for {name} is: {decision}. "
         f"This strategy maximizes operational efficiency and generates calculated savings of {savings}."),
        (("saving", "advantage", "save", "gain"),
         f"Estimated savings on the operation for {name} is {savings}, favoring option {decision}."),
        (("ncm", "product", "merchandise", "classif"),
         f"The operation under analysis refers to NCM {ncm} ({name}) on route {route}, "
         f"with a batch valued at {fob_str}."),
        (("scenario", "switch", "change"),
         f"You are currently viewing operation {name}. You can switch between demo scenarios "
         f"in the selector located on Screen 1."),
    ]

    for keywords, text in intent_responses:
        if any(p in q for p in keywords):
            return text

    return (
        f"As a DataWave consultant for operation {name} (NCM {ncm}), I can clarify any detail of the operation: "
        f"the route ({route}), customs inspection risk ({prob}), financial breakdown ({quay_tot} at quay vs. {dry_port_tot} at dry port, "
        f"savings of {savings}), or catalog discrepancies ({discs_str})."
    )


def start_agent_auth_api() -> Dict[str, Any]:
    """Triggers browser opening for OAuth authentication with callback on port 16951."""
    import threading
    from http.server import HTTPServer
    import webbrowser
    from datawave.auth_manager import CALLBACK_PORT, DEFAULT_CLIENT_ID, generate_authorization_url
    from datawave.authenticate_mcp import OAuthCallbackHandler

    auth_url, code_verifier, state = generate_authorization_url(DEFAULT_CLIENT_ID)
    OAuthCallbackHandler.code_verifier = code_verifier
    OAuthCallbackHandler.expected_state = state
    OAuthCallbackHandler.client_id = DEFAULT_CLIENT_ID

    def _listen_callback():
        try:
            srv = HTTPServer(("127.0.0.1", CALLBACK_PORT), OAuthCallbackHandler)
            srv.timeout = 180
            srv.handle_request()
            srv.server_close()
        except Exception as exc:
            logger.debug(f"Callback server closed: {exc}")

    t = threading.Thread(target=_listen_callback, daemon=True)
    t.start()

    try:
        webbrowser.open(auth_url)
    except Exception:
        pass

    return {
        "status": "AWAITING_AUTHORIZATION",
        "auth_url": auth_url,
        "callback_port": CALLBACK_PORT,
        "message": "Browser launched for OAuth consent with Logcomex AI. Token will be renewed automatically.",
    }


# ---------------------------------------------------------------------------
# Dual Compatibility: FastAPI (if installed) + Native HTTP Server
# ---------------------------------------------------------------------------

try:
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from fastapi.responses import HTMLResponse

    app = FastAPI(title="Datawave AI Engine API")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", response_class=HTMLResponse)
    @app.get("/index.html", response_class=HTMLResponse)
    @app.get("/datawave-6-1.html", response_class=HTMLResponse)
    @app.get("/datawave6.1", response_class=HTMLResponse)
    @app.get("/datawave-6.1", response_class=HTMLResponse)
    def index():
        if HTML_FILE.exists():
            return HTML_FILE.read_text(encoding="utf-8")
        return "<h1>Datawave Engine API</h1>"

    @app.get("/api/scenarios")
    def api_scenarios():
        raw_scenarios = load_mock_scenarios()
        return [calculate_dynamic_scenario(c) for c in raw_scenarios]

    @app.post("/api/simulate")
    def api_simulate(params: Dict[str, Any]):
        return run_custom_simulation(params)

    @app.post("/api/chat")
    def api_chat(payload: Dict[str, Any]):
        msg = payload.get("message", "")
        idx = int(payload.get("scenario_idx", 0))
        response = generate_assistant_response(msg, idx)
        return {"response": response}

    @app.post("/api/pipeline")
    def api_pipeline(payload: Dict[str, Any]):
        global last_pipeline_result
        from datawave.pipeline import run_datawave_pipeline
        use_ag = payload.get("use_agent", True)
        use_mcp = payload.get("use_mcp", False)
        result = run_datawave_pipeline(payload, use_agent=use_ag, use_mcp=use_mcp)
        last_pipeline_result = result
        return result

    @app.get("/api/agent/status")
    def api_agent_status():
        return get_logcomex_agent_status()

    @app.get("/api/agent/authenticate")
    @app.post("/api/agent/authenticate")
    def api_agent_authenticate():
        return start_agent_auth_api()

    @app.post("/api/agent/chat")
    def api_agent_chat(payload: Dict[str, Any]):
        return reply_agent_chat(payload)

    @app.post("/api/agent/configure-token")
    def api_configure_token(payload: Dict[str, Any]):
        token = payload.get("access_token") or payload.get("token")
        if not token:
            return {"status": "ERROR", "message": "Token not provided."}
        from datawave.auth_manager import save_refreshed_tokens
        save_refreshed_tokens(access_token=str(token).strip(), expires_in=86400 * 365)
        return {"status": "SUCCESS", "message": "Token registered successfully."}

    @app.post("/api/broker/process-spreadsheet")
    def api_broker_process(payload: Dict[str, Any]):
        return process_broker_spreadsheet_api(payload)

except ImportError:
    # Transparent fallback when FastAPI is not installed in the environment
    app = None


def get_logcomex_agent_status() -> Dict[str, Any]:
    from datawave.agent_client import LogcomexMCPAgent
    agent = LogcomexMCPAgent()
    is_online = agent.check_health()

    if is_online:
        mode = "ONLINE_MCP"
        status = "ONLINE"
    else:
        mode = "AUTONOMOUS_ENGINE"
        status = "ONLINE_LOCAL"

    return {
        "status": status,
        "mode": mode,
        "agent_id": agent.agent_id,
        "agent_name": "DataWave Agent",
        "company": "Data Wave",
        "mcp_endpoint": agent.base_url,
        "tool": "chat_with_agent",
        "token_expired": False,
        "mcp_health": is_online,
        "skills": [
            "Customs Document Analysis",
            "Comexstat | Brazil Import & Export",
            "DUIMP Product Catalog",
            "Product Tax Rules",
            "Clearance Channel Prediction",
            "Normative Instructions & Customs Regulations",
        ],
    }


def process_broker_spreadsheet_api(payload: Dict[str, Any]) -> Dict[str, Any]:
    global last_pipeline_result
    from datawave.pipeline import run_datawave_pipeline
    csv_content = payload.get("csv_content", "")
    use_ag = payload.get("use_agent", True)
    use_mcp = payload.get("use_mcp", False)
    result = run_datawave_pipeline(
        payload=payload,
        use_agent=use_ag,
        use_mcp=use_mcp,
        spreadsheet_csv=csv_content if csv_content else None,
    )
    last_pipeline_result = result
    return result


def reply_agent_chat(payload: Any, scenario_idx: int = 0, agent_client: Optional[Any] = None) -> Dict[str, Any]:
    global last_pipeline_result
    import time
    t_start = time.perf_counter()
    from datawave.agent_client import FakeAgent, LogcomexMCPAgent
    if isinstance(payload, str):
        msg = payload
        idx = scenario_idx
        ctx_param = None
        use_mcp = False
    else:
        msg = payload.get("message", "") if isinstance(payload, dict) else str(payload or "")
        idx = int(payload.get("scenario_idx", scenario_idx)) if isinstance(payload, dict) else scenario_idx
        ctx_param = payload.get("context") if isinstance(payload, dict) else None
        use_mcp = payload.get("use_mcp", False) if isinstance(payload, dict) else False

    # Global application context resolution (explicit context > last_pipeline_result > active scenario)
    active_context = ctx_param
    if not active_context:
        if last_pipeline_result:
            active_context = last_pipeline_result
        else:
            scenarios = load_mock_scenarios()
            safe_idx = max(0, min(idx, len(scenarios) - 1))
            active_context = calculate_dynamic_scenario(scenarios[safe_idx])

    ctx_block = build_operational_context_block(active_context) if active_context else ""
    full_prompt = f"{msg}\n\n{ctx_block}" if ctx_block else msg

    if agent_client:
        agent = agent_client
        mode = "INJECTED_CLIENT"
        source = "DataWave Agent · Injected Client"
    elif not use_mcp:
        agent = FakeAgent()
        mode = "AUTONOMOUS_ENGINE"
        source = "DataWave Agent · Autonomous Hybrid Engine"
    else:
        mcp_ag = LogcomexMCPAgent()
        if mcp_ag.check_health():
            agent = mcp_ag
            mode = "ONLINE_MCP"
            source = "DataWave Agent · Logcomex AI (MCP)"
        else:
            agent = mcp_ag._fallback
            mode = "AUTONOMOUS_ENGINE"
            source = "DataWave Agent · Autonomous Hybrid Engine"

    try:
        if mode == "ONLINE_MCP":
            agent_response = agent.ask_agent(full_prompt, skill="customs_audit")
        else:
            agent_response = agent.ask_agent(full_prompt)

        if agent_response and not agent_response.startswith("[Fallback"):
            duration_s = round(time.perf_counter() - t_start, 3)
            return {
                "response": agent_response,
                "source": source,
                "mode": mode,
                "response_time_s": duration_s,
                "duration_ms": int(duration_s * 1000),
            }
    except Exception as exc:
        logger.warning(f"Exception in Logcomex Agent chat: {exc}")
    fallback = generate_assistant_response(msg, idx, context=active_context)
    duration_s = round(time.perf_counter() - t_start, 3)
    return {
        "response": fallback,
        "source": "DataWave Agent · Autonomous Hybrid Engine",
        "mode": "AUTONOMOUS_ENGINE",
        "response_time_s": duration_s,
        "duration_ms": int(duration_s * 1000),
    }


def run_fallback_server(host: str = "127.0.0.1", port: int = 8000):
    """Native pure-Python HTTP server with no external dependencies."""
    import http.server
    import socketserver

    class DatawaveHandler(http.server.SimpleHTTPRequestHandler):
        def end_headers(self):
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            super().end_headers()

        def do_OPTIONS(self):
            self.send_response(200)
            self.end_headers()

        def do_GET(self):
            html_routes = ["/", "/index.html", "/datawave-6-1.html", "/datawave6.1", "/datawave-6.1"]
            req_clean = self.path.split("?")[0]
            if req_clean in html_routes:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                if HTML_FILE.exists():
                    self.wfile.write(HTML_FILE.read_bytes())
                else:
                    self.wfile.write(b"<h1>DataWave Engine</h1>")
            elif self.path == "/favicon.ico":
                self.send_response(204)
                self.end_headers()
            elif self.path.startswith("/api/scenarios") or self.path.startswith("/api/operations"):
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                raw_scenarios = load_mock_scenarios()
                calculated = [calculate_dynamic_scenario(c) for c in raw_scenarios]
                self.wfile.write(json.dumps(calculated, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/agent/status"):
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                st = get_logcomex_agent_status()
                self.wfile.write(json.dumps(st, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/agent/authenticate"):
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                res = start_agent_auth_api()
                self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            else:
                super().do_GET()

        def do_POST(self):
            content_length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_length).decode("utf-8")
            payload = json.loads(body) if body else {}

            if self.path.startswith("/api/simulate"):
                result = run_custom_simulation(payload)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/chat"):
                msg = payload.get("message", "")
                idx = int(payload.get("scenario_idx", 0))
                resp = generate_assistant_response(msg, idx)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps({"response": resp}, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/agent/chat"):
                resp = reply_agent_chat(payload)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(resp, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/agent/authenticate"):
                res = start_agent_auth_api()
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/broker/process-spreadsheet"):
                result = process_broker_spreadsheet_api(payload)
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/pipeline"):
                global last_pipeline_result
                from datawave.pipeline import run_datawave_pipeline
                use_ag = payload.get("use_agent", True)
                use_mcp = payload.get("use_mcp", False)
                result = run_datawave_pipeline(payload, use_agent=use_ag, use_mcp=use_mcp)
                last_pipeline_result = result
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(result, ensure_ascii=False).encode("utf-8"))
            elif self.path.startswith("/api/agent/configure-token"):
                token = payload.get("access_token") or payload.get("token")
                if token:
                    from datawave.auth_manager import save_refreshed_tokens
                    save_refreshed_tokens(access_token=str(token).strip(), expires_in=86400 * 365)
                    res = {"status": "SUCCESS", "message": "Token registered successfully."}
                else:
                    res = {"status": "ERROR", "message": "Token not provided."}
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.end_headers()
                self.wfile.write(json.dumps(res, ensure_ascii=False).encode("utf-8"))
            else:
                self.send_response(404)
                self.end_headers()

    class ReusableTCPServer(socketserver.TCPServer):
        allow_reuse_address = True

    print(f"Starting DataWave Native Server at http://{host}:{port}/")
    with ReusableTCPServer((host, port), DatawaveHandler) as httpd:
        httpd.serve_forever()


if __name__ == "__main__":
    if app is not None:
        try:
            import uvicorn
            import os
            port = int(os.environ.get("PORT", 8000))

            uvicorn.run(
                app,
                host="0.0.0.0",
                port=port,
            )
        except ImportError:
            run_fallback_server()
    else:
        run_fallback_server()
