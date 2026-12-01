"""Unit tests for the deterministic cost and recommendation engine."""
from datawave.engine.cost import (
    calculate_curve_and_break_even,
    calculate_dry_port_cost,
    calculate_quay_demurrage,
    calculate_quay_storage,
    generate_recommendation,
    load_tariffs,
)
from datawave.schemas import ExtractedOperation


def create_operation():
    return ExtractedOperation(
        ncm="8481.80.95",
        description="Industrial valves",
        batch_value_usd=50000.0,
        container_count=1,
        incoterm="FOB",
        discharge_port="Santos",
    )


def test_progressive_quay_storage():
    op = create_operation()
    tariffs = load_tariffs()

    # Day 5: Tier 1 (1 to 7 days)
    cost_5d = calculate_quay_storage(5, op, tariffs)
    assert cost_5d > 0

    # Day 10: Tier 1 + Tier 2 (cumulative across reached periods)
    cost_10d = calculate_quay_storage(10, op, tariffs)
    assert cost_10d > cost_5d

    # Day 20: Tiers 1 + 2 + 3
    cost_20d = calculate_quay_storage(20, op, tariffs)
    assert cost_20d > cost_10d


def test_quay_demurrage_free_time():
    op = create_operation()
    tariffs = load_tariffs()

    # Up to free time (7 days), demurrage is zero
    assert calculate_quay_demurrage(7, op, tariffs) == 0.0
    assert calculate_quay_demurrage(5, op, tariffs) == 0.0

    # On day 10 (3 excess days): 3 * 150 USD * 5.20 = 2340.0 BRL
    expected = round(3 * tariffs.demurrage_daily_usd * tariffs.exchange_rate_usd_brl, 2)
    assert calculate_quay_demurrage(10, op, tariffs) == expected


def test_dry_port_cost_fixed_and_linear():
    op = create_operation()
    tariffs = load_tariffs()

    # Fixed transfer costs: freight (1300) + terminal_handling (900) + dry_port_handling (500) = 2700 BRL
    total_1d, storage_1d, fixed, det = calculate_dry_port_cost(1, op, tariffs)
    assert fixed == 2700.0
    assert det == 0.0
    assert total_1d > fixed

    # Linear increase per storage day
    total_5d, storage_5d, _, _ = calculate_dry_port_cost(5, op, tariffs)
    assert total_5d > total_1d


def test_curve_and_break_even():
    op = create_operation()
    tariffs = load_tariffs()

    be_day, curve = calculate_curve_and_break_even(op, tariffs, max_days=40)
    assert len(curve) == 40
    # A cutoff day must exist where quay exceeds dry port
    assert be_day is not None
    assert 1 < be_day < 30

    # On the day before break-even, quay must be cheaper or equal
    if be_day > 1:
        assert curve[be_day - 2].savings_diff_brl <= 0
    # On the break-even day, dry port must be cheaper (positive diff)
    assert curve[be_day - 1].savings_diff_brl > 0


def test_recommendation_fast_quay_scenario():
    op = create_operation()
    tariffs = load_tariffs()

    # Green channel scenario: dwell concentrated in 2 to 4 days
    green_distribution = {2: 0.6, 3: 0.3, 4: 0.1}
    rec = generate_recommendation(op, tariffs, green_distribution)
    assert rec.recommended_option == "QUAY"
    assert rec.free_time_breach_probability == 0.0
    assert "KEEP AND CLEAR AT QUAY" in rec.justification


def test_recommendation_retention_dry_port_scenario():
    op = create_operation()
    tariffs = load_tariffs()

    # Red channel with retention scenario: dwell of 15 to 25 days
    red_distribution = {15: 0.2, 18: 0.4, 22: 0.3, 25: 0.1}
    rec = generate_recommendation(op, tariffs, red_distribution)
    assert rec.recommended_option == "DRY_PORT"
    assert rec.free_time_breach_probability == 1.0
    assert "TRANSFER TO DRY PORT" in rec.justification
    assert rec.expected_savings_brl > 0


if __name__ == "__main__":
    test_progressive_quay_storage()
    test_quay_demurrage_free_time()
    test_dry_port_cost_fixed_and_linear()
    test_curve_and_break_even()
    test_recommendation_fast_quay_scenario()
    test_recommendation_retention_dry_port_scenario()
    print("test_cost_engine: all tests passed successfully.")
