"""Unit tests for DataWave Pydantic contracts."""
from pydantic import ValidationError

from datawave.schemas import (
    AttributeSuggestion,
    CustomsCorrection,
    CustomsCorrectionPlan,
    ExtractedOperation,
    NCMMarket,
    TariffsConfig,
)


def test_valid_extracted_operation():
    op = ExtractedOperation(
        ncm="8481.80.95",
        description="Flow control valve",
        batch_value_usd=50000.0,
        container_count=2,
        incoterm="FOB",
        discharge_port="Santos",
        carrier="Maersk",
        discrepancies=["Weight discrepancy"],
    )
    assert op.ncm == "8481.80.95"
    assert op.container_count == 2
    assert len(op.discrepancies) == 1


def test_extracted_operation_negative_value_error():
    error_raised = False
    try:
        ExtractedOperation(
            ncm="8481.80.95",
            description="Invalid Item",
            batch_value_usd=-100.0,
        )
    except ValidationError:
        error_raised = True
    assert error_raised, "Should raise ValidationError for negative value"


def test_ncm_market_with_channel_times():
    market = NCMMarket(
        ncm="8481.80.95",
        period="12 months",
        top_origins=["Germany", "China"],
        arrival_to_clearance_days={"green_channel": 3.0, "red_channel": 16.0},
    )
    assert market.ncm == "8481.80.95"
    assert market.arrival_to_clearance_days["green_channel"] == 3.0


def test_attribute_suggestion():
    suggestion = AttributeSuggestion(
        suggestions={"ATT_14200": "07"},
        uncertain=["ATT_14186"],
    )
    assert suggestion.suggestions["ATT_14200"] == "07"
    assert "ATT_14186" in suggestion.uncertain


def test_tariffs_config_defaults():
    cfg = TariffsConfig(
        exchange_rate_usd_brl=5.20,
        free_time_demurrage_days=7,
        demurrage_daily_usd=150.0,
    )
    assert cfg.exchange_rate_usd_brl == 5.20
    assert cfg.free_time_demurrage_days == 7
    assert cfg.demurrage_daily_usd == 150.0


def test_customs_correction_plan():
    corr = CustomsCorrection(
        id="CORR-01",
        category="Documentary",
        detected_issue="450 kg weight discrepancy between BL and Packing List",
        prescribed_action="Request formal rectification from carrier before DUIMP registration",
        deadline="Before DUIMP registration",
        legal_basis="Art. 711 of the Customs Regulation",
        mitigated_risk="1% fine on customs value and red-channel parameterization",
    )
    plan = CustomsCorrectionPlan(
        total_pending=1,
        blocks_duimp=True,
        corrections=[corr],
    )
    assert plan.total_pending == 1
    assert plan.blocks_duimp is True
    assert plan.corrections[0].id == "CORR-01"


if __name__ == "__main__":
    test_valid_extracted_operation()
    test_extracted_operation_negative_value_error()
    test_ncm_market_with_channel_times()
    test_attribute_suggestion()
    test_tariffs_config_defaults()
    test_customs_correction_plan()
    print("test_schemas: all tests passed successfully.")
