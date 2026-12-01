from __future__ import annotations

from decimal import Decimal
from typing import Annotated, Literal
from datetime import date

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Probability = Annotated[float, Field(ge=0, le=1)]
NonNegative = Annotated[float, Field(ge=0)]
Positive = Annotated[float, Field(gt=0)]
EvidenceAmount = Annotated[Decimal, Field(allow_inf_nan=False)]
NonNegativeDecimal = Annotated[Decimal, Field(ge=Decimal("0"), allow_inf_nan=False)]
PositiveDecimal = Annotated[Decimal, Field(gt=Decimal("0"), allow_inf_nan=False)]
NonNegativeCurrency = Annotated[Decimal, Field(ge=Decimal("0"), allow_inf_nan=False)]
RevenueInterest = Annotated[Decimal, Field(ge=Decimal("0"), le=Decimal("1"), allow_inf_nan=False)]


class ProductionForecastInput(StrictModel):
    asset_name: str = Field(min_length=1, max_length=160)
    product: Literal["oil", "gas"]
    initial_rate_per_day: Positive
    nominal_decline_per_year: Annotated[float, Field(ge=0, le=5)]
    b_factor: Annotated[float, Field(ge=0, le=2)]
    months: Annotated[int, Field(ge=1, le=600)] = 60
    realized_price_per_unit: NonNegative
    operating_cost_per_unit: NonNegative
    net_revenue_interest: Probability = 1.0
    annual_discount_rate: Annotated[float, Field(ge=0, le=1)] = 0.1
    economic_limit_per_day: NonNegative = 0


class ProductionBacktestObservation(StrictModel):
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    actual_volume: NonNegativeDecimal
    low_forecast_volume: NonNegativeDecimal
    central_forecast_volume: NonNegativeDecimal
    high_forecast_volume: NonNegativeDecimal
    actual_source_ref: str = Field(min_length=1, max_length=500)
    forecast_source_ref: str = Field(min_length=1, max_length=500)

    @field_validator("period")
    @classmethod
    def valid_month(cls, value: str) -> str:
        date.fromisoformat(f"{value}-01")
        return value

    @model_validator(mode="after")
    def ordered_forecast_bounds(self):
        if not self.low_forecast_volume <= self.central_forecast_volume <= self.high_forecast_volume:
            raise ValueError("forecast volumes must satisfy low <= central <= high")
        return self


class ProductionBacktestInput(StrictModel):
    series_name: str = Field(min_length=1, max_length=160)
    product: Literal["oil", "gas"]
    observations: Annotated[list[ProductionBacktestObservation], Field(min_length=3, max_length=600)]

    @model_validator(mode="after")
    def consecutive_months(self):
        month_indexes = [int(row.period[:4]) * 12 + int(row.period[5:]) - 1 for row in self.observations]
        if any(current - previous != 1 for previous, current in zip(month_indexes, month_indexes[1:])):
            raise ValueError("observations must be unique, consecutive months in ascending order")
        return self


class PlannedWell(StrictModel):
    well_id: str = Field(min_length=1, max_length=100)
    drill_days: Annotated[int, Field(ge=1, le=365)]
    completion_days: Annotated[int, Field(ge=1, le=365)]
    capex: NonNegative
    expected_eur: NonNegative


class DevelopmentScheduleInput(StrictModel):
    project_name: str = Field(min_length=1, max_length=160)
    wells: Annotated[list[PlannedWell], Field(min_length=1, max_length=500)]
    drilling_rigs: Annotated[int, Field(ge=1, le=100)] = 1
    completion_crews: Annotated[int, Field(ge=1, le=100)] = 1
    start_date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")

    @field_validator("start_date")
    @classmethod
    def valid_calendar_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value

    @model_validator(mode="after")
    def unique_well_ids(self):
        ids = [well.well_id for well in self.wells]
        if len(ids) != len(set(ids)):
            raise ValueError("well_id values must be unique within a schedule")
        return self


class MineralCashflowInput(StrictModel):
    property_name: str = Field(min_length=1, max_length=160)
    net_mineral_acres: NonNegative
    unit_acres: Positive
    royalty_rate: Probability
    monthly_production: Annotated[list[NonNegative], Field(min_length=1, max_length=360)]
    commodity_price_per_unit: Annotated[list[NonNegative], Field(min_length=1, max_length=360)]
    deductions_per_unit: NonNegative = 0
    discount_rate_annual: Annotated[float, Field(ge=0, le=1)] = 0.08

    @model_validator(mode="after")
    def aligned_months_and_valid_interest(self):
        if len(self.monthly_production) != len(self.commodity_price_per_unit):
            raise ValueError("monthly_production and commodity_price_per_unit must have the same length")
        if self.net_mineral_acres / self.unit_acres * self.royalty_rate > 1:
            raise ValueError("net mineral acres / unit acres times royalty_rate must not exceed 1")
        return self


class LandLease(StrictModel):
    lease_id: str = Field(min_length=1, max_length=100)
    net_acres: NonNegative
    days_to_expiry: Annotated[int, Field(ge=0, le=36500)]
    title_status: Literal["clear", "partial", "unknown"]
    active_development_nearby: bool = False
    source_ref: str = Field(min_length=1, max_length=500)


class LandPortfolioInput(StrictModel):
    leases: Annotated[list[LandLease], Field(min_length=1, max_length=5000)]
    urgency_window_days: Annotated[int, Field(ge=1, le=3650)] = 365

    @model_validator(mode="after")
    def unique_lease_ids(self):
        ids = [lease.lease_id for lease in self.leases]
        if len(ids) != len(set(ids)):
            raise ValueError("lease_id values must be unique within a portfolio")
        return self


class MidstreamScenarioInput(StrictModel):
    asset_name: str = Field(min_length=1, max_length=160)
    throughput_per_day: NonNegative
    capacity_per_day: Positive
    commodity_price_per_unit: NonNegative
    gathering_fee_per_unit: NonNegative
    transport_fee_per_unit: NonNegative
    shrink_fraction: Probability = 0
    variable_cost_per_unit: NonNegative = 0
    annual_fixed_cost: NonNegative = 0
    uptime_fraction: Probability = 1
    discount_rate_annual: Annotated[float, Field(ge=0, le=1)] = 0.1
    years: Annotated[int, Field(ge=1, le=50)] = 10


class SiteCandidate(StrictModel):
    name: str = Field(min_length=1, max_length=160)
    available_land_acres: NonNegative
    required_land_acres: Positive
    interconnection_capacity_mw: NonNegative
    requested_capacity_mw: Positive
    substation_distance_miles: NonNegative
    maximum_substation_distance_miles: Positive
    queue_congestion_score: Probability = 0
    hazard_score: Probability = 0
    land_control_score: Probability = 1
    water_access_score: Probability = 1


class SiteScreenInput(StrictModel):
    technology: Literal["solar", "wind", "battery", "data-center"]
    candidates: Annotated[list[SiteCandidate], Field(min_length=1, max_length=500)]
    minimum_score: Probability = 0.55


class QueueProject(StrictModel):
    project_id: str = Field(min_length=1, max_length=100)
    requested_mw: Positive
    queue_year: Annotated[int, Field(ge=1980, le=2100)]
    milestone_stage: Literal["application", "study", "agreement", "construction", "withdrawn"]
    restudy_count: Annotated[int, Field(ge=0, le=100)] = 0
    site_control_fraction: Probability = 0
    source_ref: str = Field(min_length=1, max_length=500)


class QueueScreenInput(StrictModel):
    projects: Annotated[list[QueueProject], Field(min_length=1, max_length=5000)]
    as_of_year: Annotated[int, Field(ge=1980, le=2100)]

    @model_validator(mode="after")
    def unique_queue_ids(self):
        ids = [project.project_id for project in self.projects]
        if len(ids) != len(set(ids)):
            raise ValueError("project_id values must be unique within a queue screen")
        return self


class MarketScenario(StrictModel):
    name: str = Field(min_length=1, max_length=100)
    price_per_mwh: float
    probability: Probability


class PowerPosition(StrictModel):
    position_id: str = Field(min_length=1, max_length=100)
    volume_mwh: float
    fixed_price_per_mwh: float = 0
    scenarios: Annotated[list[MarketScenario], Field(min_length=1, max_length=200)]

    @model_validator(mode="after")
    def normalized_scenarios(self):
        names = [scenario.name for scenario in self.scenarios]
        if len(names) != len(set(names)):
            raise ValueError("scenario names must be unique within each position")
        if abs(sum(scenario.probability for scenario in self.scenarios) - 1) > 1e-6:
            raise ValueError("scenario probabilities for each position must sum to 1")
        return self


class PowerRiskInput(StrictModel):
    positions: Annotated[list[PowerPosition], Field(min_length=1, max_length=1000)]
    confidence_level: Annotated[float, Field(gt=0.5, lt=1)] = 0.95


class CashflowYear(StrictModel):
    year: Annotated[int, Field(ge=0, le=100)]
    production: NonNegative
    realized_price: NonNegative
    operating_cost: NonNegative
    capital_cost: NonNegative = 0
    other_cost: NonNegative = 0


class AssetValuationInput(StrictModel):
    asset_name: str = Field(min_length=1, max_length=160)
    forecast: Annotated[list[CashflowYear], Field(min_length=1, max_length=100)]
    net_revenue_interest: Probability = 1
    discount_rate: Annotated[float, Field(ge=0, le=2)] = 0.1
    terminal_multiple: NonNegative = 0
    commodity_price_downside_fraction: Probability = 0.2
    commodity_price_upside_fraction: Annotated[float, Field(ge=0, le=5)] = 0.2

    @model_validator(mode="after")
    def unique_forecast_years(self):
        years = [row.year for row in self.forecast]
        if len(years) != len(set(years)):
            raise ValueError("forecast year values must be unique")
        return self


class ReferenceLine(StrictModel):
    line_id: str = Field(min_length=1, max_length=100)
    quantity: NonNegative
    unit_price: NonNegative


class InvoiceLine(StrictModel):
    invoice_id: str = Field(min_length=1, max_length=100)
    line_id: str = Field(min_length=1, max_length=100)
    purchase_order_line_id: str | None = None
    ticket_line_id: str | None = None
    pricebook_line_id: str | None = None
    quantity: NonNegative
    unit_price: NonNegative


class InvoiceAuditInput(StrictModel):
    invoices: Annotated[list[InvoiceLine], Field(min_length=1, max_length=10000)]
    purchase_order_lines: Annotated[list[ReferenceLine], Field(max_length=10000)] = []
    field_ticket_lines: Annotated[list[ReferenceLine], Field(max_length=10000)] = []
    pricebook_lines: Annotated[list[ReferenceLine], Field(max_length=10000)] = []
    relative_tolerance: Annotated[float, Field(ge=0, le=0.5)] = 0.01
    absolute_tolerance: NonNegative = 1.0


class CheckStubLine(StrictModel):
    statement_id: str = Field(min_length=1, max_length=100)
    line_id: str = Field(min_length=1, max_length=100)
    property_id: str = Field(min_length=1, max_length=120)
    payee_id: str = Field(min_length=1, max_length=120)
    period: str = Field(min_length=1, max_length=40)
    gross_amount: NonNegativeCurrency
    pre_interest_deductions: NonNegativeCurrency = Decimal("0")
    net_revenue_interest: RevenueInterest
    reported_net_amount: EvidenceAmount
    source_ref: str = Field(min_length=1, max_length=500)


class CheckStubReconciliationInput(StrictModel):
    lines: Annotated[list[CheckStubLine], Field(min_length=1, max_length=50000)]
    absolute_tolerance: NonNegativeCurrency = Decimal("0.01")


class OwnerDecimalEntry(StrictModel):
    payee_id: str = Field(min_length=1, max_length=120)
    source_interest: RevenueInterest
    payor_interest: RevenueInterest | None = None
    source_ref: str = Field(min_length=1, max_length=500)
    payor_ref: str | None = Field(default=None, min_length=1, max_length=500)


class OwnerDecimalReconciliationInput(StrictModel):
    property_id: str = Field(min_length=1, max_length=120)
    gross_acres: PositiveDecimal
    expected_total_interest: RevenueInterest = Decimal("1")
    decimal_tolerance: NonNegativeDecimal = Decimal("0.000001")
    owners: Annotated[list[OwnerDecimalEntry], Field(min_length=1, max_length=10000)]

    @model_validator(mode="after")
    def unique_payee_ids(self):
        ids = [owner.payee_id for owner in self.owners]
        if len(ids) != len(set(ids)):
            raise ValueError("payee_id values must be unique within an owner decimal comparison")
        return self


class JibChargeLine(StrictModel):
    line_id: str = Field(min_length=1, max_length=120)
    asset_id: str = Field(min_length=1, max_length=120)
    cost_category: str = Field(min_length=1, max_length=120)
    gross_charge_amount: EvidenceAmount
    participating_interest: RevenueInterest
    reported_partner_amount: EvidenceAmount
    source_ref: str = Field(min_length=1, max_length=500)


class JibReconciliationInput(StrictModel):
    statement_id: str = Field(min_length=1, max_length=120)
    partner_id: str = Field(min_length=1, max_length=120)
    period: str = Field(pattern=r"^\d{4}-(0[1-9]|1[0-2])$")
    currency_code: str = Field(pattern=r"^[A-Z]{3}$")
    statement_total: EvidenceAmount
    absolute_tolerance: NonNegativeCurrency = Decimal("0.01")
    lines: Annotated[list[JibChargeLine], Field(min_length=1, max_length=10000)]

    @field_validator("period")
    @classmethod
    def valid_month(cls, value: str) -> str:
        date.fromisoformat(f"{value}-01")
        return value


class EmissionSource(StrictModel):
    source_name: str = Field(min_length=1, max_length=160)
    activity_quantity: NonNegative
    activity_unit: str = Field(min_length=1, max_length=60)
    factor_kg_co2e_per_unit: NonNegative
    reduction_fraction: Probability = 0


class EmissionsScenarioInput(StrictModel):
    inventory_name: str = Field(min_length=1, max_length=160)
    sources: Annotated[list[EmissionSource], Field(min_length=1, max_length=1000)]
    factor_basis: str = Field(min_length=1, max_length=500)


class ActivityEvent(StrictModel):
    event_id: str = Field(min_length=1, max_length=100)
    event_type: Literal["permit", "rig", "frac", "completion", "production-start"]
    days_old: Annotated[int, Field(ge=0, le=3650)]
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]
    operator: str = ""
    evidence_ref: str = Field(min_length=1, max_length=500)


class ActivityOpportunityInput(StrictModel):
    events: Annotated[list[ActivityEvent], Field(min_length=1, max_length=10000)]
    target_latitude: Annotated[float, Field(ge=-90, le=90)]
    target_longitude: Annotated[float, Field(ge=-180, le=180)]
    target_operators: list[str] = []
    radius_miles: Positive = 50
    freshness_days: Annotated[int, Field(ge=1, le=3650)] = 90

    @model_validator(mode="after")
    def unique_event_ids(self):
        ids = [event.event_id for event in self.events]
        if len(ids) != len(set(ids)):
            raise ValueError("event_id values must be unique within an activity screen")
        return self


EXAMPLES: dict[str, dict] = {
    "production-forecast": {
        "asset_name": "Synthetic horizontal well A", "product": "oil", "initial_rate_per_day": 650,
        "nominal_decline_per_year": 0.8, "b_factor": 0.9, "months": 24,
        "realized_price_per_unit": 68, "operating_cost_per_unit": 11, "net_revenue_interest": 0.75,
        "annual_discount_rate": 0.1, "economic_limit_per_day": 8,
    },
    "production-history-backtest": {
        "series_name": "Synthetic producing well backtest", "product": "oil", "observations": [
            {"period": "2026-01", "actual_volume": "1500", "low_forecast_volume": "1400", "central_forecast_volume": "1500", "high_forecast_volume": "1600", "actual_source_ref": "synthetic:actual-2026-01", "forecast_source_ref": "synthetic:forecast-2026-01"},
            {"period": "2026-02", "actual_volume": "1400", "low_forecast_volume": "1300", "central_forecast_volume": "1380", "high_forecast_volume": "1450", "actual_source_ref": "synthetic:actual-2026-02", "forecast_source_ref": "synthetic:forecast-2026-02"},
            {"period": "2026-03", "actual_volume": "1290", "low_forecast_volume": "1200", "central_forecast_volume": "1300", "high_forecast_volume": "1400", "actual_source_ref": "synthetic:actual-2026-03", "forecast_source_ref": "synthetic:forecast-2026-03"},
        ],
    },
    "development-schedule": {
        "project_name": "Synthetic 4-well pad", "start_date": "2027-01-01", "drilling_rigs": 2,
        "completion_crews": 1, "wells": [
            {"well_id": "W-01", "drill_days": 28, "completion_days": 18, "capex": 8200000, "expected_eur": 480000},
            {"well_id": "W-02", "drill_days": 28, "completion_days": 18, "capex": 8200000, "expected_eur": 460000},
            {"well_id": "W-03", "drill_days": 30, "completion_days": 20, "capex": 8500000, "expected_eur": 440000},
            {"well_id": "W-04", "drill_days": 30, "completion_days": 20, "capex": 8500000, "expected_eur": 430000},
        ]},
    "mineral-cashflow": {
        "property_name": "Synthetic mineral tract", "net_mineral_acres": 80, "unit_acres": 640,
        "royalty_rate": 0.1875, "monthly_production": [900, 760, 640, 550, 480, 420],
        "commodity_price_per_unit": [67, 68, 66, 65, 64, 66], "deductions_per_unit": 2.5,
        "discount_rate_annual": 0.08,
    },
    "land-portfolio-screen": {"urgency_window_days": 365, "leases": [
        {"lease_id": "LEASE-A", "net_acres": 160, "days_to_expiry": 73, "title_status": "partial", "active_development_nearby": True, "source_ref": "synthetic:lease-A"},
        {"lease_id": "LEASE-B", "net_acres": 42, "days_to_expiry": 420, "title_status": "clear", "active_development_nearby": False, "source_ref": "synthetic:lease-B"},
        {"lease_id": "LEASE-C", "net_acres": 95, "days_to_expiry": 25, "title_status": "unknown", "active_development_nearby": False, "source_ref": "synthetic:lease-C"},
    ]},
    "midstream-netback": {
        "asset_name": "Synthetic gathering system", "throughput_per_day": 52000, "capacity_per_day": 80000,
        "commodity_price_per_unit": 2.8, "gathering_fee_per_unit": 0.25, "transport_fee_per_unit": 0.18,
        "shrink_fraction": 0.03, "variable_cost_per_unit": 0.06, "annual_fixed_cost": 2100000,
        "uptime_fraction": 0.94, "discount_rate_annual": 0.1, "years": 10,
    },
    "ofs-activity-opportunities": {"target_latitude": 31.8, "target_longitude": -102.1, "radius_miles": 70,
        "freshness_days": 120, "target_operators": ["Synthetic Operator"], "events": [
            {"event_id": "EV-101", "event_type": "frac", "days_old": 8, "latitude": 31.75, "longitude": -102.2, "operator": "Synthetic Operator", "evidence_ref": "synthetic:activity-101"},
            {"event_id": "EV-102", "event_type": "permit", "days_old": 42, "latitude": 31.9, "longitude": -102.0, "operator": "Other Synthetic Co", "evidence_ref": "synthetic:activity-102"},
        ]},
    "power-site-screen": {"technology": "solar", "minimum_score": 0.55, "candidates": [
        {"name": "Synthetic Site North", "available_land_acres": 900, "required_land_acres": 650, "interconnection_capacity_mw": 120, "requested_capacity_mw": 100, "substation_distance_miles": 4, "maximum_substation_distance_miles": 15, "queue_congestion_score": 0.3, "hazard_score": 0.1, "land_control_score": 0.9, "water_access_score": 0.7},
        {"name": "Synthetic Site South", "available_land_acres": 500, "required_land_acres": 650, "interconnection_capacity_mw": 55, "requested_capacity_mw": 100, "substation_distance_miles": 19, "maximum_substation_distance_miles": 15, "queue_congestion_score": 0.8, "hazard_score": 0.2, "land_control_score": 0.5, "water_access_score": 0.6},
    ]},
    "interconnection-queue-screen": {"as_of_year": 2026, "projects": [
        {"project_id": "QUEUE-A", "requested_mw": 120, "queue_year": 2022, "milestone_stage": "study", "restudy_count": 2, "site_control_fraction": 0.9, "source_ref": "synthetic:queue-A"},
        {"project_id": "QUEUE-B", "requested_mw": 80, "queue_year": 2025, "milestone_stage": "application", "restudy_count": 0, "site_control_fraction": 0.4, "source_ref": "synthetic:queue-B"},
    ]},
    "power-position-scenarios": {"confidence_level": 0.95, "positions": [
        {"position_id": "NODE-X", "volume_mwh": 12000, "fixed_price_per_mwh": 48, "scenarios": [
            {"name": "low", "price_per_mwh": 25, "probability": 0.2}, {"name": "base", "price_per_mwh": 52, "probability": 0.6}, {"name": "high", "price_per_mwh": 135, "probability": 0.2}]},
        {"position_id": "NODE-Y", "volume_mwh": -5000, "fixed_price_per_mwh": 61, "scenarios": [
            {"name": "low", "price_per_mwh": 25, "probability": 0.2}, {"name": "base", "price_per_mwh": 52, "probability": 0.6}, {"name": "high", "price_per_mwh": 135, "probability": 0.2}]},
    ]},
    "capital-asset-valuation": {"asset_name": "Synthetic producing asset", "net_revenue_interest": 0.78,
        "discount_rate": 0.12, "terminal_multiple": 0, "commodity_price_downside_fraction": 0.2,
        "commodity_price_upside_fraction": 0.2, "forecast": [
            {"year": 1, "production": 65000, "realized_price": 67, "operating_cost": 12, "capital_cost": 250000, "other_cost": 50000},
            {"year": 2, "production": 52000, "realized_price": 65, "operating_cost": 13, "capital_cost": 150000, "other_cost": 50000},
            {"year": 3, "production": 43000, "realized_price": 64, "operating_cost": 14, "capital_cost": 100000, "other_cost": 50000},
        ]},
    "invoice-audit": {"relative_tolerance": 0.01, "absolute_tolerance": 1,
        "purchase_order_lines": [{"line_id": "PO-1", "quantity": 100, "unit_price": 25}],
        "field_ticket_lines": [{"line_id": "T-1", "quantity": 100, "unit_price": 25}],
        "pricebook_lines": [{"line_id": "PB-1", "quantity": 100, "unit_price": 25}],
        "invoices": [
            {"invoice_id": "INV-1", "line_id": "1", "purchase_order_line_id": "PO-1", "ticket_line_id": "T-1", "pricebook_line_id": "PB-1", "quantity": 100, "unit_price": 25},
            {"invoice_id": "INV-2", "line_id": "1", "purchase_order_line_id": "PO-1", "ticket_line_id": "T-1", "pricebook_line_id": "PB-1", "quantity": 100, "unit_price": 28},
        ]},
    "mineral-check-stub-reconciliation": {"absolute_tolerance": "0.01", "lines": [
        {"statement_id": "STMT-26-01", "line_id": "1", "property_id": "SYN-LEASE-01", "payee_id": "SYN-OWNER-08", "period": "2026-01", "gross_amount": "20000.00", "pre_interest_deductions": "1200.00", "net_revenue_interest": "0.125", "reported_net_amount": "2350.00", "source_ref": "synthetic:check-stub-1"},
        {"statement_id": "STMT-26-02", "line_id": "2", "property_id": "SYN-LEASE-01", "payee_id": "SYN-OWNER-08", "period": "2026-02", "gross_amount": "20000.00", "pre_interest_deductions": "800.00", "net_revenue_interest": "0.125", "reported_net_amount": "2400.00", "source_ref": "synthetic:check-stub-2"},
        {"statement_id": "STMT-26-03", "line_id": "3", "property_id": "SYN-LEASE-02", "payee_id": "SYN-OWNER-08", "period": "2026-03", "gross_amount": "18000.00", "pre_interest_deductions": "600.00", "net_revenue_interest": "0.1", "reported_net_amount": "1700.00", "source_ref": "synthetic:check-stub-3"},
    ]},
    "mineral-owner-decimal-reconciliation": {
        "property_id": "SYN-TRACT-01", "gross_acres": "640.000", "expected_total_interest": "1.0", "decimal_tolerance": "0.000001",
        "owners": [
            {"payee_id": "SYN-OWNER-A", "source_interest": "0.25", "payor_interest": "0.25", "source_ref": "synthetic:owner-deck-A", "payor_ref": "synthetic:payor-deck-A"},
            {"payee_id": "SYN-OWNER-B", "source_interest": "0.75", "payor_interest": "0.70", "source_ref": "synthetic:owner-deck-B", "payor_ref": "synthetic:payor-deck-B"},
        ],
    },
    "jib-statement-reconciliation": {
        "statement_id": "SYN-JIB-2026-06-01", "partner_id": "SYN-PARTNER-10",
        "period": "2026-06", "currency_code": "USD", "statement_total": "756.25",
        "absolute_tolerance": "0.02", "lines": [
            {"line_id": "JIB-001", "asset_id": "SYN-WELL-01", "cost_category": "field labor",
             "gross_charge_amount": "1000.00", "participating_interest": "0.75",
             "reported_partner_amount": "750.00", "source_ref": "synthetic:jib-001"},
            {"line_id": "JIB-002", "asset_id": "SYN-WELL-01", "cost_category": "workover",
             "gross_charge_amount": "200.00", "participating_interest": "0.75",
             "reported_partner_amount": "151.25", "source_ref": "synthetic:jib-002"},
            {"line_id": "JIB-003", "asset_id": "SYN-WELL-02", "cost_category": "vendor credit",
             "gross_charge_amount": "-150.00", "participating_interest": "0.75",
             "reported_partner_amount": "-145.00", "source_ref": "synthetic:jib-003"},
        ],
    },
    "emissions-scenario": {"inventory_name": "Synthetic facility 2026", "factor_basis": "User-supplied illustrative factors; replace with an approved source.", "sources": [
        {"source_name": "Purchased electricity", "activity_quantity": 240000, "activity_unit": "kWh", "factor_kg_co2e_per_unit": 0.35, "reduction_fraction": 0.18},
        {"source_name": "Combustion fuel", "activity_quantity": 11000, "activity_unit": "GJ", "factor_kg_co2e_per_unit": 56100, "reduction_fraction": 0.08},
    ]},
}
