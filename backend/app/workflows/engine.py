from __future__ import annotations

import hashlib
import json
from typing import Any, Callable

from pydantic import BaseModel, ValidationError

from backend.app.workflows import capital_supply_transition as cst
from backend.app.workflows import hydrocarbons, power
from backend.app.workflows.contracts import (
    ActivityOpportunityInput,
    AssetValuationInput,
    CheckStubReconciliationInput,
    DevelopmentScheduleInput,
    EmissionsScenarioInput,
    EXAMPLES,
    InvoiceAuditInput,
    JibReconciliationInput,
    LandPortfolioInput,
    MidstreamScenarioInput,
    MineralCashflowInput,
    OwnerDecimalReconciliationInput,
    PowerRiskInput,
    ProductionBacktestInput,
    ProductionForecastInput,
    QueueScreenInput,
    SiteScreenInput,
)


ENGINE_VERSION = "0.7.0"
WORKFLOW_VERSION = "1.1.0"

OUTPUT_UNIT_BASIS: dict[str, dict[str, str]] = {
    "production-forecast": {
        "volume": "bbl for oil or mcf for gas, selected by product",
        "rate": "volume unit per day",
        "price_and_cost": "user-entered currency units per volume unit; currency code is not specified",
        "cashflow": "user-entered currency units",
    },
    "production-history-backtest": {
        "volume": "bbl for oil or mcf for gas, selected by product",
        "absolute_error": "same volume unit as product",
        "percentage_metrics": "percent",
    },
    "development-schedule": {
        "dates": "ISO 8601 calendar dates",
        "schedule_duration": "calendar days",
        "capex": "user-entered currency units; currency code is not specified",
        "expected_eur": "user-entered production volume units; not specified in contract",
    },
    "mineral-cashflow": {
        "acreage": "net mineral acres and unit acres",
        "interest": "fraction of revenue from 0 to 1",
        "production": "user-entered volume units; not specified in contract",
        "price_and_deductions": "user-entered currency units per volume unit; currency code is not specified",
        "cashflow": "user-entered currency units",
    },
    "land-portfolio-screen": {
        "acreage": "net acres",
        "time_to_expiry": "days",
        "priority_score": "unitless score from 0 to 1",
    },
    "midstream-netback": {
        "throughput": "user-entered volume units per day; capacity uses the same unit",
        "price_fees_and_costs": "user-entered currency units per volume unit; currency code is not specified",
        "annual_cost_and_cashflow": "user-entered currency units",
        "discount_rate": "annual fraction from 0 to 1",
    },
    "ofs-activity-opportunities": {
        "distance": "miles",
        "event_age_and_radius": "days and miles respectively",
        "priority_score": "unitless score from 0 to 1",
    },
    "power-site-screen": {
        "land": "acres",
        "capacity": "MW",
        "substation_distance": "miles",
        "scores": "unitless fractions from 0 to 1",
    },
    "interconnection-queue-screen": {
        "requested_capacity": "MW",
        "queue_age": "years",
        "priority_score": "unitless score from 0 to 1",
    },
    "power-position-scenarios": {
        "volume": "MWh",
        "market_and_fixed_price": "user-entered currency units per MWh; currency code is not specified",
        "pnl_and_expected_shortfall": "user-entered currency units",
        "probability_and_confidence": "fractions from 0 to 1",
    },
    "capital-asset-valuation": {
        "forecast_period": "year index",
        "cashflows_and_valuation": "user-entered currency units; currency code is not specified",
        "interest_and_discount_rate": "fractions",
        "terminal_multiple": "EBITDA multiple",
    },
    "invoice-audit": {
        "quantity": "user-entered source quantity units; no conversion is performed",
        "unit_price_and_invoice_amount": "user-entered currency units; currency code is not specified",
        "tolerance": "user-entered absolute amount or relative fraction",
    },
    "mineral-check-stub-reconciliation": {
        "gross_deductions_reported_and_expected_amounts": "user-entered currency units rounded to cents; currency code is not specified",
        "net_revenue_interest": "fraction from 0 to 1",
        "tolerance": "user-entered currency units",
    },
    "mineral-owner-decimal-reconciliation": {
        "gross_and_net_acres": "acres, rounded to six decimal places for results",
        "ownership_interest_and_variance": "fractions from 0 to 1",
        "tolerance": "fraction",
    },
    "jib-statement-reconciliation": {
        "charge_and_statement_amounts": "currency units named by currency_code, rounded to cents",
        "participating_interest": "fraction from 0 to 1",
        "tolerance": "currency units named by currency_code",
    },
    "emissions-scenario": {
        "activity_quantity": "activity_unit supplied for each source",
        "emission_factor": "kg CO2e per activity unit",
        "emissions": "tonnes CO2e",
        "reduction_fraction": "fraction from 0 to 1",
    },
}


class WorkflowDefinition:
    def __init__(self, workflow_id: str, family: str, title: str, description: str, model: type[BaseModel], runner: Callable[[dict[str, Any]], dict[str, Any]], limitations: list[str] | None = None):
        self.workflow_id = workflow_id
        self.family = family
        self.title = title
        self.description = description
        self.model = model
        self.runner = runner
        self.version = WORKFLOW_VERSION
        self.limitations = limitations or []

    def public(self) -> dict[str, Any]:
        return {
            "workflow_id": self.workflow_id, "family": self.family, "title": self.title,
            "description": self.description, "version": self.version, "input_schema": self.model.model_json_schema(),
            "example": EXAMPLES[self.workflow_id],
            "execution": "deterministic local calculation; no model or vendor service call",
            "output_unit_basis": dict(OUTPUT_UNIT_BASIS[self.workflow_id]),
        }


WORKFLOWS: dict[str, WorkflowDefinition] = {
    definition.workflow_id: definition for definition in (
        WorkflowDefinition("production-forecast", "Hydrocarbons / Subsurface", "Production Forecast", "Generate a deterministic Arps decline curve from explicit well assumptions.", ProductionForecastInput, hydrocarbons.production_forecast),
        WorkflowDefinition("production-history-backtest", "Hydrocarbons / Subsurface", "Production Forecast Backtest", "Compare user-supplied monthly actuals with a frozen central forecast and low/high bounds using transparent error and interval-coverage metrics.", ProductionBacktestInput, hydrocarbons.production_history_backtest, ["Descriptive forecast evaluation only; does not establish forecast calibration or source-data correctness."]),
        WorkflowDefinition("development-schedule", "Hydrocarbons / Field Development", "Field Development Schedule", "Sequence drilling and completion work under user-specified crew capacity.", DevelopmentScheduleInput, hydrocarbons.development_schedule),
        WorkflowDefinition("mineral-cashflow", "Hydrocarbons / Minerals", "Mineral Cashflow", "Estimate royalty cash flow from user-supplied acreage, production, price and deductions.", MineralCashflowInput, hydrocarbons.mineral_cashflow),
        WorkflowDefinition("land-portfolio-screen", "Hydrocarbons / Land", "Land Portfolio Triage", "Rank lease follow-up using expiry, title-review status and reported nearby activity.", LandPortfolioInput, hydrocarbons.land_portfolio_screen),
        WorkflowDefinition("midstream-netback", "Hydrocarbons / Midstream", "Midstream Netback", "Calculate steady-state capacity use, netback and discounted EBITDA under explicit assumptions.", MidstreamScenarioInput, hydrocarbons.midstream_netback),
        WorkflowDefinition("ofs-activity-opportunities", "Hydrocarbons / Oilfield Services", "OFS Activity Opportunities", "Rank submitted activity events by recency, distance, event class and target operator.", ActivityOpportunityInput, hydrocarbons.activity_opportunities),
        WorkflowDefinition("power-site-screen", "Power / Renewables / Data Centers", "Power Site Screen", "Apply visible land, grid-capacity, distance, queue, hazard and access criteria.", SiteScreenInput, power.site_screen),
        WorkflowDefinition("interconnection-queue-screen", "Power / Interconnection", "Interconnection Queue Triage", "Prioritize projects for document review using stage, age, restudies and site-control evidence.", QueueScreenInput, power.interconnection_queue_screen),
        WorkflowDefinition("power-position-scenarios", "Power / Trading & Risk", "Power Position Scenarios", "Revalue submitted positions across a finite, probability-weighted set of price scenarios.", PowerRiskInput, power.power_position_scenarios),
        WorkflowDefinition("capital-asset-valuation", "Capital / Financial Markets", "Asset Valuation Scenarios", "Build a downside, base and upside discounted cash-flow range from user-entered forecasts.", AssetValuationInput, cst.asset_valuation),
        WorkflowDefinition("invoice-audit", "Hydrocarbons / Source-to-Pay", "Invoice Exception Review", "Compare invoice lines with linked purchase order, field ticket and price-book references.", InvoiceAuditInput, cst.invoice_audit),
        WorkflowDefinition("mineral-check-stub-reconciliation", "Hydrocarbons / Minerals & Owner Accounting", "Mineral Check-Stub Reconciliation", "Compare user-supplied mineral statement lines with decimal-based expected net proceeds and flag discrepancies for review.", CheckStubReconciliationInput, cst.mineral_check_stub_reconciliation),
        WorkflowDefinition("mineral-owner-decimal-reconciliation", "Hydrocarbons / Minerals & Owner Accounting", "Mineral Owner Decimal Reconciliation", "Compare user-entered source and payor interests by payee, calculate net-acre differences and flag unresolved or mismatched arithmetic for review.", OwnerDecimalReconciliationInput, cst.mineral_owner_decimal_reconciliation, ["Arithmetic only; not a title opinion, ownership determination, division-order validation or payment instruction."]),
        WorkflowDefinition("jib-statement-reconciliation", "Hydrocarbons / Joint Interest Accounting", "JIB Statement Reconciliation", "Compare user-normalized joint-interest billing charges with expected partner shares and the statement header total.", JibReconciliationInput, cst.jib_statement_reconciliation, ["Requires the canonical contract or generic user-mapped CSV input; does not parse vendor-specific layouts, validate agreements or determine payment entitlement."]),
        WorkflowDefinition("emissions-scenario", "Energy Transition / Emissions", "Emissions Scenario", "Calculate a user-factor-based baseline and a transparent reduction scenario.", EmissionsScenarioInput, cst.emissions_scenario),
    )
}


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest_json(value: Any) -> str:
    return hashlib.sha256(canonical_json(value)).hexdigest()


def validate_and_run(workflow_id: str, inputs: dict[str, Any]) -> tuple[WorkflowDefinition, dict[str, Any], dict[str, Any]]:
    definition = WORKFLOWS.get(workflow_id)
    if definition is None:
        raise KeyError(workflow_id)
    try:
        normalized = definition.model.model_validate(inputs).model_dump(mode="json")
    except ValidationError:
        raise
    result = definition.runner(normalized)
    result["unit_basis"] = dict(OUTPUT_UNIT_BASIS[workflow_id])
    return definition, normalized, result
