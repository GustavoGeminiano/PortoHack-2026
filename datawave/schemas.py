"""Pydantic data models and contracts for the DataWave system.

Standardizes integration contracts with the Logcomex Agent, tariff parameters,
dwell-time simulation results, and logistics recommendations (Quay vs. Dry Port).
"""
from __future__ import annotations

from datetime import date
from typing import Dict, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# 1. Logcomex Agent Communication Contracts
# ---------------------------------------------------------------------------

class ExtractedOperation(BaseModel):
    """Consolidated data extracted from BL, Invoice, and Packing List (U2)."""
    ncm: str = Field(..., description="Merchandise NCM code (with or without dot formatting)")
    description: str = Field(..., description="Brief product description")
    batch_value_usd: float = Field(..., ge=0.0, description="Customs or total batch value in USD")
    container_count: int = Field(1, ge=1, description="Number of containers involved")
    container_type: str = Field("40HC", description="Container type (e.g., 20DRY, 40DRY, 40HC, REEFER)")
    incoterm: Optional[str] = Field(None, description="International trade term (FOB, CIF, CFR, etc.)")
    discharge_port: Optional[str] = Field("Santos", description="Port of discharge")
    carrier: Optional[str] = Field(None, description="Ocean carrier issuing the BL")
    origin: Optional[str] = Field(None, description="Country of origin/provenance")
    loading_port: Optional[str] = Field(None, description="Port of loading (POL)")
    final_destination: Optional[str] = Field(None, description="Final cargo destination (bonded facility or plant)")
    full_route: Optional[str] = Field(None, description="Formatted logistics route: Origin -> Discharge Port -> Final Destination")
    route_teus_volume: Optional[str] = Field(None, description="Historical TEU volume statistics for the route")
    estimated_arrival_date: Optional[date] = Field(None, description="Estimated time of arrival (ETA)")
    discrepancies: List[str] = Field(default_factory=list, description="List of inconsistencies found across documents")


class NCMMarket(BaseModel):
    """Market statistics and dwell-time benchmarks in Santos (U1)."""
    ncm: str = Field(..., description="Queried NCM code")
    period: str = Field("Last 12 months", description="Analysis time window")
    monthly_volume: Optional[Dict[str, float]] = Field(None, description="Monthly import volume (tons or USD)")
    top_origins: Optional[List[str]] = Field(None, description="Top origin countries by volume")
    top_importers: Optional[List[str]] = Field(None, description="Top registered importers")
    total_importers: Optional[int] = Field(None, description="Number of importers mapped by Logcomex")
    total_exporters: Optional[int] = Field(None, description="Number of exporters mapped by Logcomex")
    total_market_fob_usd: Optional[float] = Field(None, description="Annual total FOB volume imported at Port of Santos")
    registered_teus: Optional[str] = Field(None, description="Total TEUs handled in Logcomex historical slice")
    arrival_to_clearance_days: Optional[Dict[str, float]] = Field(
        None, description="Average clearance time in days by parameterization channel"
    )


class AttributeSuggestion(BaseModel):
    """Mapping of DUIMP Catalog regulatory attributes suggested by the agent (U3)."""
    suggestions: Dict[str, str] = Field(default_factory=dict, description="Attribute code -> official option code")
    uncertain: List[str] = Field(default_factory=list, description="Attributes requiring human document review")


# ---------------------------------------------------------------------------
# 2. Tariff Configuration Models (Quay vs. Dry Port)
# ---------------------------------------------------------------------------

class StorageTier(BaseModel):
    """Progressive port storage tier at the quay."""
    start_day: int = Field(..., ge=1, description="Start day of the period")
    end_day: int = Field(..., ge=1, description="End day of the period")
    cif_percentage: float = Field(..., ge=0.0, description="Percentage rate on cargo CIF value for the period")
    min_fee_brl: float = Field(0.0, ge=0.0, description="Minimum fee in BRL if percentage calculation is lower")


def _default_storage_tiers() -> List[StorageTier]:
    return [
        StorageTier(start_day=1, end_day=7, cif_percentage=0.0055, min_fee_brl=950.0),
        StorageTier(start_day=8, end_day=14, cif_percentage=0.0120, min_fee_brl=1800.0),
        StorageTier(start_day=15, end_day=21, cif_percentage=0.0210, min_fee_brl=3200.0),
        StorageTier(start_day=22, end_day=30, cif_percentage=0.0350, min_fee_brl=5000.0),
        StorageTier(start_day=31, end_day=90, cif_percentage=0.0550, min_fee_brl=8500.0),
    ]


class TariffsConfig(BaseModel):
    """Parametric port cost structure for the Port of Santos."""
    exchange_rate_usd_brl: float = Field(5.20, gt=0.0, description="PTAX USD/BRL exchange rate")
    free_time_demurrage_days: int = Field(7, ge=0, description="Free days for full container demurrage at quay")
    free_time_detention_days: int = Field(7, ge=0, description="Free days for empty container detention after stripping")

    # Daily container overstay fees charged by the carrier in USD
    demurrage_daily_usd: float = Field(150.0, ge=0.0, description="Daily demurrage rate in USD per container")
    detention_daily_usd: float = Field(130.0, ge=0.0, description="Daily detention rate in USD per container")

    # Progressive storage at the quay (primary zone)
    quay_storage_tiers: List[StorageTier] = Field(default_factory=_default_storage_tiers)

    # Storage in bonded dry port / CLIA (secondary zone)
    dry_port_daily_brl_per_container: float = Field(85.0, ge=0.0, description="Average daily dry port storage rate in BRL")
    dry_port_insurance_cif_percentage: float = Field(0.0015, ge=0.0, description="Customs insurance on CIF value in secondary zone")

    # Fixed operational transfer costs to dry port
    dta_transfer_freight_brl: float = Field(1200.0, ge=0.0, description="Road transfer freight quay -> dry port in BRL")
    terminal_handling_brl: float = Field(850.0, ge=0.0, description="Gate-out terminal handling fee (THC) in BRL")
    dry_port_handling_brl: float = Field(450.0, ge=0.0, description="Gate-in and internal handling fee at dry port in BRL")


# ---------------------------------------------------------------------------
# 3. Result and Decision Recommendation Models
# ---------------------------------------------------------------------------

class DailyCostResult(BaseModel):
    """Projected cumulative cost for a specific number of dwell days."""
    days: int
    quay_cost_brl: float
    dry_port_cost_brl: float
    quay_storage_brl: float
    quay_demurrage_brl: float
    dry_port_storage_brl: float
    fixed_transfer_costs_brl: float
    dry_port_detention_brl: float
    savings_diff_brl: float  # Quay Cost - Dry Port Cost (positive means dry port is cheaper)


class DecisionRecommendation(BaseModel):
    """Final strategic recommendation generated by the deterministic engine."""
    recommended_option: str = Field(..., description="'DRY_PORT' or 'QUAY'")
    break_even_day: Optional[int] = Field(None, description="Cutoff day when transferring to dry port becomes cheaper")
    expected_savings_brl: float = Field(..., description="Estimated net savings in BRL considering the probability curve")
    free_time_breach_probability: float = Field(..., ge=0.0, le=1.0, description="Cumulative probability P(Dwell > Free Time)")
    expected_quay_cost_brl: float = Field(..., description="Probability-weighted expected value E[Quay Cost]")
    expected_dry_port_cost_brl: float = Field(..., description="Probability-weighted expected value E[Dry Port Cost]")
    p90_dwell_days: int = Field(..., description="90th percentile of estimated dwell time")
    justification: str = Field(..., description="Technical explanation with audited numbers for the customs broker")
    sensitivity_curve: List[DailyCostResult] = Field(default_factory=list, description="Day-by-day projection for decision charts")


class DwellRiskResult(BaseModel):
    """Probabilistic metrics generated by Monte Carlo dwell simulation (Module B)."""
    mean_dwell: float = Field(..., ge=0.0, description="Weighted mean of dwell days")
    p50_dwell: float = Field(..., ge=0.0, description="Median (50th percentile) of dwell days")
    p90_dwell: float = Field(..., ge=0.0, description="90th percentile (worst case at 90% confidence)")
    free_time_breach_probability: float = Field(..., ge=0.0, le=1.0, description="P(Dwell > Demurrage Free Time)")
    days_distribution: Dict[int, float] = Field(..., description="Probability distribution by dwell day")
    most_likely_channel: str = Field(..., description="'green', 'yellow', or 'red'")
    applied_risk_factors: List[str] = Field(default_factory=list, description="List of activated risk modifiers")
    parameters_source: str = Field(..., description="Source of parameters (agent | assumption | simulated)")


class TimelineStage(BaseModel):
    """Estimated temporal and operational milestone for the comparative decision matrix."""
    day_range: str = Field(..., description="Stage day range (e.g., '0 to 5 days', '5 to 17 days', '17+ days')")
    phase: str = Field(..., description="Phase name (e.g., 'Contractual Free Time', 'MAPA Retention / Clearance', 'Final Delivery')")
    quay_status: str = Field(..., description="Status and cost impact at Quay")
    dry_port_status: str = Field(..., description="Status and cost impact at Dry Port")
    details: str = Field(..., description="Breakdown of customs and logistics operations")


class TimelineSchedule(BaseModel):
    """Set of operational milestones assessed and estimated by the Logcomex Agent."""
    ncm: str = Field(..., description="Analyzed NCM")
    expected_channel: str = Field("green", description="Estimated inspection channel")
    timeline_justification: Optional[str] = Field(None, description="Technical explanation of timelines assessed by the agent")
    stages: List[TimelineStage] = Field(default_factory=list, description="List of cargo operational stages")


# ---------------------------------------------------------------------------
# 4. Broker Spreadsheet & Prescriptive Audit Models
# ---------------------------------------------------------------------------

class CustomsSpreadsheetItem(BaseModel):
    """Canonical representation of an item extracted from a customs clearance spreadsheet."""
    ncm: str = Field(..., description="NCM tariff classification")
    description: str = Field(..., description="Merchandise description")
    quantity: float = Field(1.0, ge=0.0, description="Traded quantity")
    unit_of_measure: str = Field("UN", description="Statistical or measurement unit")
    unit_value_usd: float = Field(0.0, ge=0.0, description="Unit value in USD")
    total_value_usd: float = Field(0.0, ge=0.0, description="Total value in USD")
    net_weight_kg: Optional[float] = Field(None, ge=0.0, description="Net weight in kg")
    bl_gross_weight_kg: Optional[float] = Field(None, ge=0.0, description="Gross weight on Bill of Lading (BL)")
    packing_gross_weight_kg: Optional[float] = Field(None, ge=0.0, description="Gross weight on Packing List")
    incoterm: str = Field("FOB", description="International trade term")
    discharge_port: str = Field("Santos", description="Port of berthing/discharge")
    origin: Optional[str] = Field(None, description="Country or provenance of merchandise")
    loading_port: Optional[str] = Field(None, description="Port of loading (POL)")
    final_destination: Optional[str] = Field(None, description="Final cargo or plant destination")
    consignee: Optional[str] = Field(None, description="Consignee importer")
    carrier: Optional[str] = Field(None, description="Ocean carrier")
    container_type: str = Field("40HC", description="Equipment type")
    free_time_days: int = Field(5, ge=0, description="Demurrage free days")
    declared_attributes: Dict[str, str] = Field(default_factory=dict, description="DUIMP attributes declared in spreadsheet")
    notes: Optional[str] = Field(None, description="Additional notes")


class CustomsCorrection(BaseModel):
    """Prescriptive customs correction action recommended by the Logcomex Agent."""
    id: Optional[str] = Field(None, description="Unique identifier of the corrective recommendation")
    item_index: Optional[int] = Field(None, description="Ordinal item number in the spreadsheet")
    category: str = Field(..., description="Inconsistency type (Weight, DUIMP, Incoterm, etc.)")
    identified_issue: Optional[str] = Field(None, description="Objective description of the discrepancy")
    detected_issue: Optional[str] = Field(None, description="Synonym for identified_issue")
    suggested_corrective_action: Optional[str] = Field(None, description="Regulatory correction instruction")
    prescribed_action: Optional[str] = Field(None, description="Synonym for suggested_corrective_action")
    deadline: Optional[str] = Field(None, description="Deadline to comply with the instruction")
    legal_basis: Optional[str] = Field(None, description="Applicable legal provision or ordinance")
    mitigated_risk: Optional[str] = Field(None, description="Penalty or fine prevented")


class CustomsCorrectionPlan(BaseModel):
    """Consolidated prescriptive correction plan issued by the Logcomex Agent."""
    total_discrepancies: int = Field(0, ge=0, description="Number of non-conformities identified")
    total_pending: Optional[int] = Field(None, ge=0, description="Synonym for total_discrepancies")
    blocks_duimp: bool = Field(False, description="Indicates whether there is a blocking issue for DUIMP registration")
    corrections: List[CustomsCorrection] = Field(default_factory=list, description="List of rectification guidelines")
