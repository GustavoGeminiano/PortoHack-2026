"""Deterministic cost and dwell-time recommendation engine (Modules C and D).

Calculates comparative daily dwell costs at the quay (primary zone) versus
dry port (secondary zone), determines the break-even point, and generates
the optimal recommendation for the importer and customs broker.
"""
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import yaml

from datawave.schemas import (
    DailyCostResult,
    DecisionRecommendation,
    ExtractedOperation,
    TariffsConfig,
)


def load_tariffs(path: Optional[str | Path] = None) -> TariffsConfig:
    """Loads tariffs.yaml into a validated TariffsConfig object."""
    if path is None:
        path = Path(__file__).parent.parent / "data" / "tariffs.yaml"
    p = Path(path)
    with open(p, encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)
    return TariffsConfig.model_validate(raw)


def calculate_quay_storage(
    days: int,
    op: ExtractedOperation,
    tariffs: TariffsConfig,
) -> float:
    """Calculates progressive port storage at the quay for the given number of days."""
    if days <= 0:
        return 0.0

    cif_value_brl = op.batch_value_usd * tariffs.exchange_rate_usd_brl
    total_storage = 0.0

    for tier in tariffs.quay_storage_tiers:
        if days >= tier.start_day:
            tier_cost = max(
                tier.min_fee_brl,
                tier.cif_percentage * cif_value_brl,
            ) * op.container_count
            total_storage += tier_cost

    return round(total_storage, 2)


def calculate_quay_demurrage(
    days: int,
    op: ExtractedOperation,
    tariffs: TariffsConfig,
) -> float:
    """Calculates full container demurrage at the quay after free time expires."""
    excess_days = max(0, days - tariffs.free_time_demurrage_days)
    cost_usd = excess_days * tariffs.demurrage_daily_usd * op.container_count
    cost_brl = cost_usd * tariffs.exchange_rate_usd_brl
    return round(cost_brl, 2)


def calculate_quay_cost(
    days: int,
    op: ExtractedOperation,
    tariffs: TariffsConfig,
) -> Tuple[float, float, float]:
    """Returns (total_quay_cost, storage, demurrage)."""
    storage = calculate_quay_storage(days, op, tariffs)
    demurrage = calculate_quay_demurrage(days, op, tariffs)
    total = round(storage + demurrage, 2)
    return total, storage, demurrage


def calculate_dry_port_cost(
    days: int,
    op: ExtractedOperation,
    tariffs: TariffsConfig,
    empty_return_days: Optional[int] = None,
) -> Tuple[float, float, float, float]:
    """Returns (total_dry_port_cost, dry_port_storage, fixed_transfer_costs, detention)."""
    if days <= 0:
        return 0.0, 0.0, 0.0, 0.0

    cif_value_brl = op.batch_value_usd * tariffs.exchange_rate_usd_brl

    # 1. Fixed operational removal/transfer costs
    fixed_per_container = (
        tariffs.dta_transfer_freight_brl
        + tariffs.terminal_handling_brl
        + tariffs.dry_port_handling_brl
    )
    fixed_costs = round(fixed_per_container * op.container_count, 2)

    # 2. Daily storage and customs insurance at the dry port
    insurance = tariffs.dry_port_insurance_cif_percentage * cif_value_brl * op.container_count
    daily_charges = days * tariffs.dry_port_daily_brl_per_container * op.container_count
    dry_port_storage = round(daily_charges + insurance, 2)

    # 3. Detention (empty container overstay after stripping)
    # Operational premise: on transfer to dry port, stripping occurs within 4 days,
    # respecting standard free time unless an empty-return delay is specified.
    empty_time = empty_return_days if empty_return_days is not None else min(days, 4)
    excess_empty_days = max(0, empty_time - tariffs.free_time_detention_days)
    detention_usd = excess_empty_days * tariffs.detention_daily_usd * op.container_count
    detention = round(detention_usd * tariffs.exchange_rate_usd_brl, 2)

    total = round(fixed_costs + dry_port_storage + detention, 2)
    return total, dry_port_storage, fixed_costs, detention


def calculate_curve_and_break_even(
    op: ExtractedOperation,
    tariffs: TariffsConfig,
    max_days: int = 60,
) -> Tuple[Optional[int], List[DailyCostResult]]:
    """Generates day-by-day cost projection and locates the break-even day (d*)."""
    curve: List[DailyCostResult] = []
    break_even_day: Optional[int] = None

    for d in range(1, max_days + 1):
        total_quay, quay_storage, quay_demurrage = calculate_quay_cost(d, op, tariffs)
        total_dry_port, dry_port_storage, fixed_transfer, dry_port_detention = calculate_dry_port_cost(
            d, op, tariffs
        )
        diff = round(total_quay - total_dry_port, 2)

        curve.append(
            DailyCostResult(
                days=d,
                quay_cost_brl=total_quay,
                dry_port_cost_brl=total_dry_port,
                quay_storage_brl=quay_storage,
                quay_demurrage_brl=quay_demurrage,
                dry_port_storage_brl=dry_port_storage,
                fixed_transfer_costs_brl=fixed_transfer,
                dry_port_detention_brl=dry_port_detention,
                savings_diff_brl=diff,
            )
        )

        # Break-even occurs on the first day where quay cost exceeds dry port cost
        if break_even_day is None and diff > 0:
            break_even_day = d

    return break_even_day, curve


def generate_recommendation(
    op: ExtractedOperation,
    tariffs: TariffsConfig,
    dwell_distribution: Dict[int, float],
    max_days: int = 60,
) -> DecisionRecommendation:
    """Computes the optimal recommendation based on expected value and P90 percentile."""
    break_even_day, curve = calculate_curve_and_break_even(op, tariffs, max_days=max_days)

    # 1. Normalize probability distribution and compute expected values
    prob_sum = sum(dwell_distribution.values())
    if prob_sum <= 0:
        raise ValueError("Dwell distribution has an invalid probability sum.")

    p_norm = {d: prob / prob_sum for d, prob in dwell_distribution.items()}

    expected_quay_cost = 0.0
    expected_dry_port_cost = 0.0
    breach_prob = 0.0

    # P90
    cum_prob = 0.0
    p90 = max_days
    p90_set = False

    for d in sorted(p_norm.keys()):
        prob = p_norm[d]
        cost_q, _, _ = calculate_quay_cost(d, op, tariffs)
        cost_dp, _, _, _ = calculate_dry_port_cost(d, op, tariffs)

        expected_quay_cost += prob * cost_q
        expected_dry_port_cost += prob * cost_dp

        if d > tariffs.free_time_demurrage_days:
            breach_prob += prob

        cum_prob += prob
        if not p90_set and cum_prob >= 0.90:
            p90 = d
            p90_set = True

    expected_quay_cost = round(expected_quay_cost, 2)
    expected_dry_port_cost = round(expected_dry_port_cost, 2)
    breach_prob = round(breach_prob, 4)

    # 2. Strategic decision
    if expected_dry_port_cost < expected_quay_cost:
        option = "DRY_PORT"
        savings = round(expected_quay_cost - expected_dry_port_cost, 2)
        justification = (
            f"Recommendation: TRANSFER TO DRY PORT. "
            f"Break-even occurs on day {break_even_day}. "
            f"With a {breach_prob * 100:.1f}% probability of exceeding free time ({tariffs.free_time_demurrage_days} days) "
            f"and an estimated P90 of {p90} days, transferring avoids progressive quay tiers and USD demurrage, "
            f"yielding expected savings of BRL {savings:,.2f} on the batch."
        )
    else:
        option = "QUAY"
        savings = round(expected_dry_port_cost - expected_quay_cost, 2)
        justification = (
            f"Recommendation: KEEP AND CLEAR AT QUAY. "
            f"Estimated dwell time (P90 of {p90} days) indicates low overstay probability. "
            f"Fixed road removal and dry port handling costs (BRL {curve[0].fixed_transfer_costs_brl:,.2f}) "
            f"exceed quay port storage for the expected period, with estimated savings of BRL {savings:,.2f}."
        )

    return DecisionRecommendation(
        recommended_option=option,
        break_even_day=break_even_day,
        expected_savings_brl=savings,
        free_time_breach_probability=breach_prob,
        expected_quay_cost_brl=expected_quay_cost,
        expected_dry_port_cost_brl=expected_dry_port_cost,
        p90_dwell_days=p90,
        justification=justification,
        sensitivity_curve=curve,
    )
