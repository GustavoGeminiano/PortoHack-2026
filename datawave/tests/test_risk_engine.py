"""Unit tests for the deterministic risk and dwell-time engine (Module B)."""
from datawave.engine.risk import (
    load_risk_priors,
    simulate_dwell_monte_carlo,
)
from datawave.schemas import ExtractedOperation, NCMMarket


def create_operation(discrepancies=None):
    return ExtractedOperation(
        ncm="8481.80.95",
        description="Industrial valves",
        batch_value_usd=50000.0,
        container_count=1,
        incoterm="FOB",
        discharge_port="Santos",
        discrepancies=discrepancies or [],
    )


def test_load_risk_priors():
    priors = load_risk_priors()
    assert "default_channel_probabilities" in priors
    assert priors["default_channel_probabilities"]["green"] == 0.88
    assert "dwell_days_by_channel" in priors
    assert "risk_modifiers" in priors


def test_monte_carlo_fixed_seed_reproducibility():
    op = create_operation()
    # Two runs with the same seed must produce identical results
    res1 = simulate_dwell_monte_carlo(op, seed=42, n_samples=5000)
    res2 = simulate_dwell_monte_carlo(op, seed=42, n_samples=5000)

    assert res1.mean_dwell == res2.mean_dwell
    assert res1.p50_dwell == res2.p50_dwell
    assert res1.p90_dwell == res2.p90_dwell
    assert res1.free_time_breach_probability == res2.free_time_breach_probability
    assert res1.days_distribution == res2.days_distribution


def test_monte_carlo_default_green_scenario():
    op = create_operation()
    res = simulate_dwell_monte_carlo(op, free_time_days=7, seed=42, n_samples=5000)

    # In the default scenario (no agency, no discrepancy), most samples are green channel
    assert res.most_likely_channel == "green"
    assert 2.0 <= res.mean_dwell <= 4.5
    # Risk of exceeding 7-day free time in default scenario must be low (< 10%)
    assert res.free_time_breach_probability < 0.10
    # Sum of day distribution probabilities must be ~1.0
    assert abs(sum(res.days_distribution.values()) - 1.0) < 0.01


def test_monte_carlo_with_consenting_agency():
    op = create_operation()
    res_default = simulate_dwell_monte_carlo(op, free_time_days=7, seed=42, n_samples=5000)
    res_agency = simulate_dwell_monte_carlo(
        op, consenting_agency=True, free_time_days=7, seed=42, n_samples=5000
    )

    # With a consenting agency, mean dwell and breach probability increase significantly
    assert res_agency.mean_dwell > res_default.mean_dwell
    assert res_agency.p90_dwell > res_default.p90_dwell
    assert res_agency.free_time_breach_probability > res_default.free_time_breach_probability
    assert res_agency.free_time_breach_probability > 0.20
    assert "consenting_agency_present" in res_agency.applied_risk_factors


def test_monte_carlo_with_aeo_operator():
    op = create_operation()
    res_regular = simulate_dwell_monte_carlo(op, consenting_agency=True, seed=42, n_samples=5000)
    res_aeo = simulate_dwell_monte_carlo(
        op, consenting_agency=True, aeo_operator=True, seed=42, n_samples=5000
    )

    # AEO certification mitigates risk and reduces mean dwell time
    assert res_aeo.mean_dwell < res_regular.mean_dwell
    assert res_aeo.free_time_breach_probability < res_regular.free_time_breach_probability
    assert "aeo_operator" in res_aeo.applied_risk_factors


def test_monte_carlo_with_real_agent_data():
    op = create_operation()
    # Data simulating U1 return from Logcomex Agent
    real_market = NCMMarket(
        ncm="8481.80.95",
        period="Last 12 months",
        arrival_to_clearance_days={
            "green_channel": 1.8,
            "yellow_channel": 4.5,
            "red_channel": 14.0,
        },
    )
    res = simulate_dwell_monte_carlo(op, ncm_market=real_market, seed=42, n_samples=5000)
    assert res.parameters_source == "logcomex_agent"
    # Since real means are lower than default assumptions (1.8 vs 2.5), mean dwell must be lower
    res_assumption = simulate_dwell_monte_carlo(op, seed=42, n_samples=5000)
    assert res.mean_dwell < res_assumption.mean_dwell


def test_risk_and_cost_integration():
    from datawave.engine.cost import generate_recommendation, load_tariffs

    op = create_operation()
    tariffs = load_tariffs()

    # 1. Default scenario: Monte Carlo concentrates in green channel -> QUAY
    risk_green = simulate_dwell_monte_carlo(op, free_time_days=7, seed=42, n_samples=5000)
    rec_green = generate_recommendation(op, tariffs, risk_green.days_distribution)
    assert rec_green.recommended_option == "QUAY"

    # 2. Scenario with consenting agency and document discrepancy: risk shifts to retention -> DRY_PORT
    op_disc = create_operation(discrepancies=["450 kg weight discrepancy"])
    risk_retention = simulate_dwell_monte_carlo(
        op_disc, consenting_agency=True, free_time_days=7, seed=42, n_samples=5000
    )
    rec_retention = generate_recommendation(op_disc, tariffs, risk_retention.days_distribution)
    assert rec_retention.recommended_option == "DRY_PORT"
    assert rec_retention.free_time_breach_probability > 0.30


if __name__ == "__main__":
    test_load_risk_priors()
    test_monte_carlo_fixed_seed_reproducibility()
    test_monte_carlo_default_green_scenario()
    test_monte_carlo_with_consenting_agency()
    test_monte_carlo_with_aeo_operator()
    test_monte_carlo_with_real_agent_data()
    test_risk_and_cost_integration()
    print("test_risk_engine: all tests passed successfully.")
