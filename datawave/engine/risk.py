"""Module B: Dwell Time and Risk Simulation (Monte Carlo).

Executes a deterministic Monte Carlo simulation (with fixed pseudo-random seed)
to estimate container dwell-time distribution at the Port of Santos,
integrating real Logcomex market data and statistical channel/agency priors.
"""
from __future__ import annotations

import math
import random
import statistics
from pathlib import Path
from typing import Dict, List, Optional
import yaml

from datawave.schemas import DwellRiskResult, ExtractedOperation, NCMMarket


def load_risk_priors(yaml_path: Optional[str] = None) -> dict:
    """Loads customs risk assumptions and statistical priors."""
    if yaml_path is None:
        path = Path(__file__).parent.parent / "data" / "risk_priors.yaml"
    else:
        path = Path(yaml_path)

    if not path.exists():
        raise FileNotFoundError(f"Priors file not found: {path}")

    with open(path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _calculate_percentile(data: List[float], percentile: float) -> float:
    """Computes the exact percentile from a list of values."""
    sorted_data = sorted(data)
    n = len(sorted_data)
    if n == 0:
        return 0.0
    idx = (percentile / 100.0) * (n - 1)
    low = math.floor(idx)
    high = math.ceil(idx)
    if low == high:
        return sorted_data[int(idx)]
    weight = idx - low
    return (1.0 - weight) * sorted_data[low] + weight * sorted_data[high]


def simulate_dwell_monte_carlo(
    operation: ExtractedOperation,
    ncm_market: Optional[NCMMarket] = None,
    consenting_agency: bool = False,
    aeo_operator: bool = False,
    free_time_days: int = 7,
    seed: int = 42,
    n_samples: int = 10000,
    priors_path: Optional[str] = None,
) -> DwellRiskResult:
    """Simulates cargo dwell time at the port via deterministic Monte Carlo.

    Args:
        operation: Consolidated customs operation data.
        ncm_market: Real market statistics obtained from Logcomex Agent (U1).
        consenting_agency: Whether MAPA, Anvisa, Inmetro, Ibama, etc. intervene.
        aeo_operator: Whether the importer holds AEO certification.
        free_time_days: Contracted demurrage free days.
        seed: Pseudo-random seed for mathematical reproducibility.
        n_samples: Number of Monte Carlo iterations.
        priors_path: Optional path to risk_priors.yaml.

    Returns:
        DwellRiskResult with metrics, percentiles, and day distribution.
    """
    # Fix seed to guarantee strict determinism
    random.seed(seed)
    priors = load_risk_priors(priors_path)

    applied_factors = []

    # 1. Define baseline channel probabilities
    p_green = priors["default_channel_probabilities"]["green"]
    p_yellow = priors["default_channel_probabilities"]["yellow"]
    p_red = priors["default_channel_probabilities"]["red"]

    # Adjustment for consenting agency intervention
    if consenting_agency:
        mod_agency = priors["risk_modifiers"]["consenting_agency_present"]
        p_red = mod_agency["adjusted_red_prob"]
        p_yellow = mod_agency["adjusted_yellow_prob"]
        p_green = mod_agency["adjusted_green_prob"]
        applied_factors.append("consenting_agency_present")

    # Adjustment for Document Discrepancies (U2)
    if operation.discrepancies:
        mod_disc = priors["risk_modifiers"]["document_discrepancy"]
        p_red += mod_disc["additional_red_prob"]
        p_yellow += mod_disc["additional_yellow_prob"]
        p_green = max(0.05, 1.0 - p_red - p_yellow)
        applied_factors.append("document_discrepancy")

    # Adjustment for AEO Certification
    if aeo_operator:
        mod_aeo = priors["risk_modifiers"]["aeo_operator"]
        reduction = p_red * mod_aeo["red_prob_reduction_pct"]
        p_red -= reduction
        p_green += reduction
        applied_factors.append("aeo_operator")

    # Normalize to guarantee strict sum of 1.0
    total_p = p_green + p_yellow + p_red
    probabilities = {
        "green": p_green / total_p,
        "yellow": p_yellow / total_p,
        "red": p_red / total_p,
    }

    most_likely_channel = max(probabilities, key=probabilities.get)

    # 2. Configure dwell-time parameters by channel
    dwell_data = priors["dwell_days_by_channel"]
    parameters_source = "santos_customs_statistics_assumption"

    means = {
        "green": dwell_data["green"]["mean"],
        "yellow": dwell_data["yellow"]["mean"],
        "red": dwell_data["red"]["mean"],
    }
    stds = {
        "green": dwell_data["green"]["std"],
        "yellow": dwell_data["yellow"]["std"],
        "red": dwell_data["red"]["std"],
    }
    bounds = {
        "green": (dwell_data["green"]["min"], dwell_data["green"]["max"]),
        "yellow": (dwell_data["yellow"]["min"], dwell_data["yellow"]["max"]),
        "red": (dwell_data["red"]["min"], dwell_data["red"]["max"]),
    }

    # If the agent provides observed NCM data (U1), calibrate means
    if ncm_market and ncm_market.arrival_to_clearance_days:
        agent_days = ncm_market.arrival_to_clearance_days
        if "green_channel" in agent_days and agent_days["green_channel"] is not None:
            means["green"] = float(agent_days["green_channel"])
            parameters_source = "logcomex_agent"
        if "yellow_channel" in agent_days and agent_days["yellow_channel"] is not None:
            means["yellow"] = float(agent_days["yellow_channel"])
            parameters_source = "logcomex_agent"
        if "red_channel" in agent_days and agent_days["red_channel"] is not None:
            means["red"] = float(agent_days["red_channel"])
            parameters_source = "logcomex_agent"

    # Acceleration factor for AEO or delay for consenting agency
    time_factor = 1.0
    extra_red_days = 0.0
    if aeo_operator:
        time_factor = priors["risk_modifiers"]["aeo_operator"]["clearance_time_factor"]
    if consenting_agency:
        extra_red_days = priors["risk_modifiers"]["consenting_agency_present"]["extra_red_days"]

    # 3. Execute Monte Carlo Simulation
    sampled_channels = random.choices(
        ["green", "yellow", "red"],
        weights=[probabilities["green"], probabilities["yellow"], probabilities["red"]],
        k=n_samples,
    )

    day_samples: List[float] = []
    integer_day_counts: Dict[int, int] = {}

    for channel in sampled_channels:
        m = means[channel]
        s = stds[channel]
        min_d, max_d = bounds[channel]

        if channel == "red":
            m += extra_red_days
            max_d += extra_red_days

        # Simulate value with truncated normal distribution within physical bounds
        val = random.gauss(m, s) * time_factor
        truncated_val = max(min_d * time_factor, min(val, max_d * time_factor))
        day_samples.append(truncated_val)

        int_day = max(1, round(truncated_val))
        integer_day_counts[int_day] = integer_day_counts.get(int_day, 0) + 1

    # 4. Compute Metrics and Probability Distribution
    final_mean = round(statistics.mean(day_samples), 2)
    final_p50 = round(statistics.median(day_samples), 2)
    final_p90 = round(_calculate_percentile(day_samples, 90.0), 2)

    breaches = sum(1 for d in day_samples if d > free_time_days)
    breach_prob = round(breaches / n_samples, 4)

    # Sort distribution by day
    days_distribution: Dict[int, float] = {}
    for d in sorted(integer_day_counts.keys()):
        days_distribution[d] = round(integer_day_counts[d] / n_samples, 4)

    return DwellRiskResult(
        mean_dwell=final_mean,
        p50_dwell=final_p50,
        p90_dwell=final_p90,
        free_time_breach_probability=breach_prob,
        days_distribution=days_distribution,
        most_likely_channel=most_likely_channel,
        applied_risk_factors=applied_factors,
        parameters_source=parameters_source,
    )
