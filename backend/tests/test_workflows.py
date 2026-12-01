from __future__ import annotations

import copy

import pytest
from pydantic import ValidationError

from backend.app.workflows.engine import EXAMPLES, OUTPUT_UNIT_BASIS, WORKFLOWS, digest_json, validate_and_run


def test_every_registered_workflow_runs_its_published_synthetic_example():
    assert len(WORKFLOWS) == 16
    assert set(OUTPUT_UNIT_BASIS) == set(WORKFLOWS)
    for workflow_id, definition in WORKFLOWS.items():
        assert workflow_id in EXAMPLES
        returned, normalized, output = validate_and_run(workflow_id, EXAMPLES[workflow_id])
        assert returned is definition
        assert normalized
        assert output
        assert output.get("limitations")
        assert output.get("method")
        assert output["unit_basis"] == definition.public()["output_unit_basis"]
        assert output["unit_basis"]
        assert all(key and value for key, value in output["unit_basis"].items())
        assert definition.version == "1.1.0"


def test_workflow_input_schema_rejects_unknown_fields():
    inputs = copy.deepcopy(EXAMPLES["production-forecast"])
    inputs["vendor_private_model_weight"] = 0.95
    with pytest.raises(ValidationError):
        validate_and_run("production-forecast", inputs)


def test_decline_forecast_integrates_constant_rate_and_cuts_off_at_economic_limit():
    inputs = {
        "asset_name": "flat rate", "product": "oil", "initial_rate_per_day": 100,
        "nominal_decline_per_year": 0, "b_factor": 0, "months": 12,
        "realized_price_per_unit": 1, "operating_cost_per_unit": 0,
    }
    _, _, output = validate_and_run("production-forecast", inputs)
    assert output["cumulative_volume"] == pytest.approx(36525, rel=1e-6)

    inputs.update(nominal_decline_per_year=1, economic_limit_per_day=50, months=24)
    _, _, limited = validate_and_run("production-forecast", inputs)
    assert limited["months_until_economic_limit"] == pytest.approx(8.32, abs=0.005)
    assert any(row["volume"] == 0 for row in limited["monthly"])


def test_production_history_backtest_computes_decimal_error_and_interval_metrics():
    _, _, output = validate_and_run("production-history-backtest", EXAMPLES["production-history-backtest"])
    assert output["volume_unit"] == "bbl"
    assert output["total_actual_volume"] == "4190"
    assert output["total_central_forecast_volume"] == "4180"
    assert output["mean_absolute_error"] == "10"
    assert output["root_mean_squared_error"] == "12.909944"
    assert output["weighted_absolute_percentage_error_pct"] == "0.72"
    assert output["forecast_bias_pct_of_actual"] == "-0.24"
    assert output["mean_absolute_percentage_error_pct"] == "0.73"
    assert output["low_high_interval_coverage_pct"] == "100.00"
    assert output["central_forecast_over_actual_periods"] == 1
    assert output["central_forecast_under_actual_periods"] == 1
    assert output["central_forecast_exact_periods"] == 1
    assert output["periods"][1]["actual_source_ref"] == "synthetic:actual-2026-02"
    assert "does not fit" in output["limitations"][0]


def test_production_history_backtest_handles_zero_actuals_without_division_errors():
    inputs = {"series_name": "zero actual", "product": "gas", "observations": [
        {"period": "2025-12", "actual_volume": "0", "low_forecast_volume": "0", "central_forecast_volume": "1", "high_forecast_volume": "2", "actual_source_ref": "user:a0", "forecast_source_ref": "user:f0"},
        {"period": "2026-01", "actual_volume": "100", "low_forecast_volume": "80", "central_forecast_volume": "90", "high_forecast_volume": "110", "actual_source_ref": "user:a1", "forecast_source_ref": "user:f1"},
        {"period": "2026-02", "actual_volume": "100", "low_forecast_volume": "90", "central_forecast_volume": "100", "high_forecast_volume": "110", "actual_source_ref": "user:a2", "forecast_source_ref": "user:f2"},
    ]}
    _, _, output = validate_and_run("production-history-backtest", inputs)
    assert output["weighted_absolute_percentage_error_pct"] == "5.50"
    assert output["mean_absolute_percentage_error_pct"] == "5.00"
    assert output["mape_period_count"] == 2
    assert output["zero_actual_period_count"] == 1
    assert output["periods"][0]["absolute_percentage_error_pct"] is None
    assert "mape_excludes_zero_actual_periods" in output["flags"]


def test_production_history_backtest_disables_percentage_metrics_when_all_actuals_are_zero():
    inputs = copy.deepcopy(EXAMPLES["production-history-backtest"])
    for row in inputs["observations"]:
        row.update(actual_volume="0", low_forecast_volume="0", central_forecast_volume="0", high_forecast_volume="0")
    _, _, output = validate_and_run("production-history-backtest", inputs)
    assert output["weighted_absolute_percentage_error_pct"] is None
    assert output["forecast_bias_pct_of_actual"] is None
    assert output["mean_absolute_percentage_error_pct"] is None
    assert "percentage_metrics_undefined_for_zero_total_actual" in output["flags"]


def test_production_history_backtest_requires_contiguous_months_and_ordered_bounds():
    inputs = copy.deepcopy(EXAMPLES["production-history-backtest"])
    inputs["observations"][1]["period"] = "2026-03"
    with pytest.raises(ValidationError, match="consecutive months"):
        validate_and_run("production-history-backtest", inputs)

    inputs = copy.deepcopy(EXAMPLES["production-history-backtest"])
    inputs["observations"][0]["low_forecast_volume"] = "1501"
    with pytest.raises(ValidationError, match="low <= central <= high"):
        validate_and_run("production-history-backtest", inputs)


def test_development_schedule_respects_single_rig_and_crew_availability():
    inputs = copy.deepcopy(EXAMPLES["development-schedule"])
    inputs["drilling_rigs"] = 1
    inputs["completion_crews"] = 1
    _, _, output = validate_and_run("development-schedule", inputs)
    rows = output["schedule"]
    assert rows[0]["drill_start"] == "2027-01-01"
    assert rows[1]["drill_start"] >= rows[0]["drill_end"]
    assert rows[1]["completion_start"] >= rows[0]["first_production_target"]
    assert output["days_to_last_first_production"] > 0


def test_mineral_revenue_interest_and_discounted_cashflow_are_explicit():
    inputs = copy.deepcopy(EXAMPLES["mineral-cashflow"])
    _, _, output = validate_and_run("mineral-cashflow", inputs)
    assert output["net_revenue_interest"] == pytest.approx(80 / 640 * 0.1875)
    assert output["discounted_cashflow"] < output["gross_cashflow"]

    inputs["net_mineral_acres"] = 10000
    with pytest.raises(ValueError, match="must not exceed 1"):
        validate_and_run("mineral-cashflow", inputs)


def test_land_triage_ranks_expiring_unknown_title_ahead_of_clear_lease():
    _, _, output = validate_and_run("land-portfolio-screen", EXAMPLES["land-portfolio-screen"])
    assert output["leases"][0]["lease_id"] == "LEASE-C"
    assert "title_review_required" in output["leases"][0]["flags"]


def test_midstream_volume_is_capped_at_physical_capacity():
    inputs = copy.deepcopy(EXAMPLES["midstream-netback"])
    inputs["throughput_per_day"] = 100000
    _, _, output = validate_and_run("midstream-netback", inputs)
    assert output["requested_capacity_utilization_fraction"] == pytest.approx(1.25)
    assert output["capacity_limited_throughput_per_day"] == 80000


def test_activity_ranking_carries_evidence_refs_and_radius():
    _, _, output = validate_and_run("ofs-activity-opportunities", EXAMPLES["ofs-activity-opportunities"])
    assert output["opportunities"][0]["event_id"] == "EV-101"
    assert output["opportunities"][0]["in_radius"] is True
    assert output["opportunities"][0]["evidence_ref"] == "synthetic:activity-101"


def test_power_site_hard_gates_and_scores_are_reported_separately():
    _, _, output = validate_and_run("power-site-screen", EXAMPLES["power-site-screen"])
    by_name = {row["name"]: row for row in output["candidates"]}
    assert by_name["Synthetic Site North"]["screen_result"] == "advance_to_diligence"
    assert by_name["Synthetic Site South"]["screen_result"] == "hold_or_reject"
    assert not by_name["Synthetic Site South"]["gates"]["enough_land"]


def test_queue_triage_marks_withdrawn_and_aged_projects_without_success_probabilities():
    inputs = copy.deepcopy(EXAMPLES["interconnection-queue-screen"])
    inputs["projects"][0]["milestone_stage"] = "withdrawn"
    _, _, output = validate_and_run("interconnection-queue-screen", inputs)
    withdrawn = next(row for row in output["projects"] if row["project_id"] == "QUEUE-A")
    assert withdrawn["priority_score"] == 0
    assert "withdrawn_status" in withdrawn["flags"]
    assert "probability" not in withdrawn


def test_power_risk_rejects_non_normalized_or_misaligned_scenario_sets():
    inputs = copy.deepcopy(EXAMPLES["power-position-scenarios"])
    inputs["positions"][0]["scenarios"][0]["probability"] = 0.1
    with pytest.raises(ValueError, match="sum to 1"):
        validate_and_run("power-position-scenarios", inputs)

    inputs = copy.deepcopy(EXAMPLES["power-position-scenarios"])
    inputs["positions"][1]["scenarios"][0]["name"] = "different"
    with pytest.raises(ValueError, match="same scenario names"):
        validate_and_run("power-position-scenarios", inputs)


def test_valuation_returns_ordered_price_cases_and_disclosed_assumptions():
    _, _, output = validate_and_run("capital-asset-valuation", EXAMPLES["capital-asset-valuation"])
    cases = {item["case"]: item["npv"] for item in output["valuation_cases"]}
    assert cases["downside"] < cases["base"] < cases["upside"]
    assert "Not a reserve report" in output["limitations"][0]


def test_invoice_audit_flags_po_ticket_and_pricebook_variances():
    inputs = copy.deepcopy(EXAMPLES["invoice-audit"])
    _, _, output = validate_and_run("invoice-audit", inputs)
    flagged = next(row for row in output["invoice_lines"] if row["invoice_id"] == "INV-2")
    assert flagged["review_required"] is True
    assert "purchase_order_price_mismatch" in flagged["flags"]
    assert "field_ticket_price_mismatch" in flagged["flags"]
    assert "pricebook_price_mismatch" in flagged["flags"]


def test_check_stub_reconciliation_uses_decimal_interest_and_flags_variance():
    _, _, output = validate_and_run("mineral-check-stub-reconciliation", EXAMPLES["mineral-check-stub-reconciliation"])
    assert output["lines"][0]["expected_net_amount"] == "2350.00"
    assert output["lines"][0]["variance_reported_minus_expected"] == "0.00"
    assert "net_amount_mismatch" in output["lines"][2]["flags"]
    assert output["expected_net_total"] == "6490.00"
    assert output["total_variance_reported_minus_expected"] == "-40.00"
    assert output["formula"].startswith("(gross_amount - pre_interest_deductions)")


def test_check_stub_reconciliation_reports_duplicate_ids_and_rounds_half_up():
    inputs = {"absolute_tolerance": "0.00", "lines": [
        {"statement_id": "S-1", "line_id": "L-1", "property_id": "P-1", "payee_id": "O-1", "period": "2026-01", "gross_amount": "100.05", "net_revenue_interest": "0.5", "reported_net_amount": "50.03", "source_ref": "synthetic:check-1"},
        {"statement_id": "S-1", "line_id": "L-1", "property_id": "P-1", "payee_id": "O-1", "period": "2026-01", "gross_amount": "100.05", "net_revenue_interest": "0.5", "reported_net_amount": "50.03", "source_ref": "synthetic:check-1-duplicate"},
    ]}
    _, _, output = validate_and_run("mineral-check-stub-reconciliation", inputs)
    assert output["lines"][0]["expected_net_amount"] == "50.03"
    assert output["lines"][0]["review_required"] is False
    assert output["lines"][1]["flags"] == ["duplicate_statement_line"]


def test_check_stub_reconciliation_rejects_interest_above_one():
    inputs = copy.deepcopy(EXAMPLES["mineral-check-stub-reconciliation"])
    inputs["lines"][0]["net_revenue_interest"] = "1.001"
    with pytest.raises(ValidationError, match="less than or equal to 1"):
        validate_and_run("mineral-check-stub-reconciliation", inputs)


def test_owner_decimal_reconciliation_reports_per_payee_and_total_differences():
    _, _, output = validate_and_run("mineral-owner-decimal-reconciliation", EXAMPLES["mineral-owner-decimal-reconciliation"])
    owner_b = next(row for row in output["owners"] if row["payee_id"] == "SYN-OWNER-B")
    assert owner_b["variance_payor_minus_source"] == "-0.05"
    assert owner_b["source_net_acres"] == "480.000000"
    assert owner_b["payor_net_acres"] == "448.000000"
    assert owner_b["flags"] == ["payor_decimal_mismatch"]
    assert output["source_total_interest"] == "1.00"
    assert output["payor_total_interest"] == "0.95"
    assert "payor_interest_total_not_expected" in output["flags"]
    assert output["status"] == "review_required"
    assert "does not determine title" in output["limitations"][0]


def test_owner_decimal_reconciliation_flags_missing_payor_value_and_source():
    inputs = {"property_id": "TRACT-1", "gross_acres": "100", "owners": [
        {"payee_id": "OWNER-1", "source_interest": "0.6", "payor_interest": None, "source_ref": "user:source-deck-1"},
    ]}
    _, _, output = validate_and_run("mineral-owner-decimal-reconciliation", inputs)
    assert output["owners"][0]["flags"] == ["payor_decimal_missing"]
    assert output["owners"][0]["payor_net_acres"] is None
    assert output["flags"] == ["payor_interest_total_not_expected", "source_interest_total_not_expected"]


def test_owner_decimal_reconciliation_rejects_duplicate_payees():
    inputs = copy.deepcopy(EXAMPLES["mineral-owner-decimal-reconciliation"])
    inputs["owners"].append(inputs["owners"][0].copy())
    with pytest.raises(ValidationError, match="payee_id values must be unique"):
        validate_and_run("mineral-owner-decimal-reconciliation", inputs)


def test_jib_reconciliation_uses_decimal_interest_checks_header_and_retains_credits():
    _, _, output = validate_and_run("jib-statement-reconciliation", EXAMPLES["jib-statement-reconciliation"])

    assert output["currency_code"] == "USD"
    assert output["statement_header_total"] == "756.25"
    assert output["reported_line_total"] == "756.25"
    assert output["expected_partner_total"] == "787.50"
    assert output["header_variance_reported_lines_minus_header"] == "0.00"
    assert output["partner_share_variance_reported_minus_expected"] == "-31.25"
    assert output["flags"] == ["aggregate_partner_share_mismatch"]
    assert output["lines"][1]["variance_reported_minus_expected"] == "1.25"
    assert output["lines"][1]["flags"] == ["partner_share_mismatch"]
    assert output["lines"][2]["expected_partner_amount"] == "-112.50"
    assert output["lines"][2]["source_ref"] == "synthetic:jib-003"
    assert output["status"] == "review_required"
    assert "does not parse vendor-specific layouts" in output["limitations"][0]


def test_jib_reconciliation_flags_duplicate_rows_and_header_total_variance():
    inputs = copy.deepcopy(EXAMPLES["jib-statement-reconciliation"])
    inputs["statement_total"] = "800.00"
    inputs["lines"].append(inputs["lines"][0].copy())

    _, _, output = validate_and_run("jib-statement-reconciliation", inputs)

    assert output["lines"][3]["flags"] == ["duplicate_jib_line"]
    assert "statement_header_total_mismatch" in output["flags"]
    assert output["status"] == "review_required"


def test_emissions_scenario_applies_user_reduction_factors_and_keeps_factor_basis():
    _, _, output = validate_and_run("emissions-scenario", EXAMPLES["emissions-scenario"])
    assert output["scenario_tonnes_co2e"] < output["baseline_tonnes_co2e"]
    assert output["factor_basis"].startswith("User-supplied")


def test_json_digests_are_order_independent_and_sensitive_to_values():
    assert digest_json({"a": 1, "b": 2}) == digest_json({"b": 2, "a": 1})
    assert digest_json({"a": 1}) != digest_json({"a": 2})
