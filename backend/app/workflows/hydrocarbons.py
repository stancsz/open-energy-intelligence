from __future__ import annotations

import math
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Any


def production_forecast(data: dict[str, Any]) -> dict[str, Any]:
    qi = data["initial_rate_per_day"]
    decline = data["nominal_decline_per_year"]
    b = data["b_factor"]
    limit = data["economic_limit_per_day"]
    if limit and qi <= limit:
        economic_time = 0.0
    elif not decline or not limit:
        economic_time = math.inf
    elif b < 1e-8:
        economic_time = math.log(qi / limit) / decline
    else:
        economic_time = ((qi / limit) ** b - 1) / (b * decline)

    def rate(t: float) -> float:
        if b < 1e-8:
            return qi * math.exp(-decline * t)
        return qi / (1 + b * decline * t) ** (1 / b)

    def cumulative(t1: float, t2: float) -> float:
        if t2 <= t1:
            return 0.0
        if decline < 1e-12:
            return qi * (t2 - t1) * 365.25
        if b < 1e-8:
            return qi / decline * (math.exp(-decline * t1) - math.exp(-decline * t2)) * 365.25
        if abs(b - 1) < 1e-8:
            daily_years = qi / decline * math.log((1 + decline * t2) / (1 + decline * t1))
        else:
            g1 = (1 + b * decline * t1) ** ((b - 1) / b)
            g2 = (1 + b * decline * t2) ** ((b - 1) / b)
            daily_years = qi * (g1 - g2) / (decline * (1 - b))
        return daily_years * 365.25

    monthly: list[dict[str, Any]] = []
    cumulative_volume = 0.0
    pv = 0.0
    unit_margin = data["realized_price_per_unit"] - data["operating_cost_per_unit"]
    for month in range(1, data["months"] + 1):
        t0 = (month - 1) / 12
        t1 = month / 12
        end_time = min(t1, economic_time)
        start_time = min(t0, end_time)
        volume = cumulative(start_time, end_time)
        cashflow = volume * unit_margin * data["net_revenue_interest"]
        pv_month = cashflow / ((1 + data["annual_discount_rate"]) ** (month / 12))
        cumulative_volume += volume
        pv += pv_month
        monthly.append({
            "month": month,
            "period_end_rate_per_day": round(rate(end_time) if math.isfinite(end_time) else rate(t1), 4),
            "volume": round(volume, 4),
            "net_cashflow": round(cashflow, 2),
            "discounted_cashflow": round(pv_month, 2),
            "economic": start_time < economic_time,
        })
    return {
        "asset_name": data["asset_name"], "product": data["product"],
        "unit": "bbl" if data["product"] == "oil" else "mcf",
        "cumulative_volume": round(cumulative_volume, 2),
        "discounted_net_cashflow": round(pv, 2),
        "months_until_economic_limit": None if not math.isfinite(economic_time) else round(economic_time * 12, 2),
        "monthly": monthly,
        "method": "Arps decline; nominal annual decline, continuous time, integrated monthly volumes",
        "limitations": ["Single-phase deterministic curve; no downtime, water, price deck, taxes, fixed costs or uncertainty distribution."],
    }


def production_history_backtest(data: dict[str, Any]) -> dict[str, Any]:
    observations = data["observations"]
    rows: list[dict[str, Any]] = []
    absolute_errors: list[Decimal] = []
    squared_errors: list[Decimal] = []
    percentage_errors: list[Decimal] = []
    actual_total = Decimal("0")
    central_total = Decimal("0")
    signed_error_total = Decimal("0")
    interval_width_total = Decimal("0")
    covered_count = 0
    over_count = 0
    under_count = 0
    exact_count = 0
    zero_actual_count = 0
    percent_quantum = Decimal("0.01")
    error_quantum = Decimal("0.000001")

    def decimal_text(value: Decimal) -> str:
        if value == 0:
            return "0"
        return format(value.normalize(), "f")

    for item in observations:
        actual = Decimal(str(item["actual_volume"]))
        low = Decimal(str(item["low_forecast_volume"]))
        central = Decimal(str(item["central_forecast_volume"]))
        high = Decimal(str(item["high_forecast_volume"]))
        error = central - actual
        absolute_error = abs(error)
        interval_covered = low <= actual <= high
        flags: list[str] = []
        if actual == 0:
            zero_actual_count += 1
            flags.append("percentage_error_undefined_for_zero_actual")
        else:
            percentage_errors.append(absolute_error / actual * Decimal("100"))
        if interval_covered:
            covered_count += 1
        else:
            flags.append("actual_outside_low_high_interval")
        if error > 0:
            over_count += 1
        elif error < 0:
            under_count += 1
        else:
            exact_count += 1

        absolute_errors.append(absolute_error)
        squared_errors.append(error * error)
        actual_total += actual
        central_total += central
        signed_error_total += error
        interval_width_total += high - low
        rows.append({
            "period": item["period"],
            "actual_volume": decimal_text(actual),
            "low_forecast_volume": decimal_text(low),
            "central_forecast_volume": decimal_text(central),
            "high_forecast_volume": decimal_text(high),
            "error_central_minus_actual": decimal_text(error),
            "absolute_error": decimal_text(absolute_error),
            "absolute_percentage_error_pct": (
                None if actual == 0 else str((absolute_error / actual * Decimal("100")).quantize(percent_quantum, rounding=ROUND_HALF_UP))
            ),
            "interval_covered": interval_covered,
            "actual_source_ref": item["actual_source_ref"],
            "forecast_source_ref": item["forecast_source_ref"],
            "flags": flags,
        })

    count = Decimal(len(observations))
    mae = sum(absolute_errors, Decimal("0")) / count
    rmse = (sum(squared_errors, Decimal("0")) / count).sqrt().quantize(error_quantum, rounding=ROUND_HALF_UP)
    flags: list[str] = []
    if actual_total == 0:
        wape = None
        bias = None
        flags.append("percentage_metrics_undefined_for_zero_total_actual")
    else:
        wape = str((sum(absolute_errors, Decimal("0")) / actual_total * Decimal("100")).quantize(percent_quantum, rounding=ROUND_HALF_UP))
        bias = str((signed_error_total / actual_total * Decimal("100")).quantize(percent_quantum, rounding=ROUND_HALF_UP))
    if zero_actual_count:
        flags.append("mape_excludes_zero_actual_periods")
    if covered_count < len(observations):
        flags.append("some_actuals_outside_low_high_interval")
    mape = None
    if percentage_errors:
        mape = str((sum(percentage_errors, Decimal("0")) / Decimal(len(percentage_errors))).quantize(percent_quantum, rounding=ROUND_HALF_UP))

    return {
        "series_name": data["series_name"],
        "product": data["product"],
        "volume_unit": "bbl" if data["product"] == "oil" else "mcf",
        "period_count": len(observations),
        "total_actual_volume": decimal_text(actual_total),
        "total_central_forecast_volume": decimal_text(central_total),
        "mean_absolute_error": decimal_text(mae),
        "root_mean_squared_error": str(rmse),
        "weighted_absolute_percentage_error_pct": wape,
        "forecast_bias_pct_of_actual": bias,
        "mean_absolute_percentage_error_pct": mape,
        "mape_period_count": len(percentage_errors),
        "zero_actual_period_count": zero_actual_count,
        "low_high_interval_coverage_pct": str((Decimal(covered_count) / count * Decimal("100")).quantize(percent_quantum, rounding=ROUND_HALF_UP)),
        "low_high_interval_covered_periods": covered_count,
        "mean_low_high_interval_width": decimal_text(interval_width_total / count),
        "central_forecast_over_actual_periods": over_count,
        "central_forecast_under_actual_periods": under_count,
        "central_forecast_exact_periods": exact_count,
        "flags": flags,
        "periods": rows,
        "method": "Exact Decimal comparison of user-supplied monthly actuals, central forecasts and low/high bounds; percentage metrics use total actual volume or non-zero periods as stated.",
        "limitations": ["Descriptive backtest only; does not fit, train or calibrate a forecast model, infer probability levels for low/high bounds, verify user source references, normalize revisions, or distinguish shut-ins from declines."],
    }


def development_schedule(data: dict[str, Any]) -> dict[str, Any]:
    start_date = date.fromisoformat(data["start_date"])
    rig_free = [start_date for _ in range(data["drilling_rigs"])]
    crew_free = [start_date for _ in range(data["completion_crews"])]
    schedule = []
    for well in data["wells"]:
        rig_index = min(range(len(rig_free)), key=rig_free.__getitem__)
        drill_start = rig_free[rig_index]
        drill_end = drill_start + timedelta(days=well["drill_days"])
        rig_free[rig_index] = drill_end

        crew_index = min(range(len(crew_free)), key=lambda index: max(crew_free[index], drill_end))
        completion_start = max(crew_free[crew_index], drill_end)
        first_production = completion_start + timedelta(days=well["completion_days"])
        crew_free[crew_index] = first_production
        schedule.append({
            "well_id": well["well_id"], "drill_start": drill_start.isoformat(),
            "drill_end": drill_end.isoformat(), "completion_start": completion_start.isoformat(),
            "first_production_target": first_production.isoformat(), "capex": well["capex"],
            "expected_eur": well["expected_eur"], "rig_assignment": rig_index + 1,
            "completion_crew_assignment": crew_index + 1,
        })
    end_date = max(date.fromisoformat(row["first_production_target"]) for row in schedule)
    return {
        "project_name": data["project_name"], "schedule": schedule,
        "total_capex": round(sum(well["capex"] for well in data["wells"]), 2),
        "total_expected_eur": round(sum(well["expected_eur"] for well in data["wells"]), 2),
        "days_to_last_first_production": (end_date - start_date).days,
        "method": "Greedy earliest-available rig and completion crew assignment in input order",
        "limitations": ["Calendar schedule only; no pad interference, service travel, weather, permitting or production ramp."],
    }


def mineral_cashflow(data: dict[str, Any]) -> dict[str, Any]:
    net_revenue_interest = data["net_mineral_acres"] / data["unit_acres"] * data["royalty_rate"]
    if net_revenue_interest > 1:
        raise ValueError("net_mineral_acres / unit_acres times royalty_rate must not exceed 1")
    monthly = []
    pv = 0.0
    total = 0.0
    for index, (volume, price) in enumerate(zip(data["monthly_production"], data["commodity_price_per_unit"], strict=True), start=1):
        cashflow = volume * max(0, price - data["deductions_per_unit"]) * net_revenue_interest
        discounted = cashflow / ((1 + data["discount_rate_annual"]) ** (index / 12))
        total += cashflow
        pv += discounted
        monthly.append({"month": index, "gross_volume": volume, "price": price, "owner_cashflow": round(cashflow, 2), "discounted_cashflow": round(discounted, 2)})
    return {
        "property_name": data["property_name"], "net_revenue_interest": round(net_revenue_interest, 8),
        "gross_cashflow": round(total, 2), "discounted_cashflow": round(pv, 2), "monthly": monthly,
        "method": "NMA / unit acres × stated royalty; user-supplied production, price and deductions",
        "limitations": ["Screening arithmetic only; does not determine title, lease validity, ownership decimals, tax or actual payor deductions."],
    }


def land_portfolio_screen(data: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for lease in data["leases"]:
        days = lease["days_to_expiry"]
        urgency = max(0, 1 - days / data["urgency_window_days"])
        title_risk = {"clear": 0.0, "partial": 0.55, "unknown": 1.0}[lease["title_status"]]
        activity = 1.0 if lease["active_development_nearby"] else 0.0
        score = min(1.0, 0.45 * urgency + 0.35 * title_risk + 0.20 * activity)
        flags = []
        if days <= data["urgency_window_days"]:
            flags.append("expiry_within_configured_window")
        if lease["title_status"] != "clear":
            flags.append("title_review_required")
        if lease["active_development_nearby"]:
            flags.append("nearby_development_reported")
        rows.append({
            "lease_id": lease["lease_id"], "net_acres": lease["net_acres"],
            "priority_score": round(score, 4), "flags": flags,
            "source_ref": lease["source_ref"], "score_components": {
                "expiry_urgency": round(urgency, 4), "title_followup": title_risk,
                "nearby_activity": activity,
            },
        })
    rows.sort(key=lambda item: (-item["priority_score"], item["lease_id"]))
    return {
        "leases": rows, "lease_count": len(rows), "total_net_acres": round(sum(row["net_acres"] for row in rows), 4),
        "method": "Transparent triage score: 45% expiry urgency, 35% title follow-up, 20% nearby activity",
        "limitations": ["Priority score is a workflow queue aid, not a title opinion, valuation or legal conclusion."],
    }


def midstream_netback(data: dict[str, Any]) -> dict[str, Any]:
    requested_utilization = data["throughput_per_day"] / data["capacity_per_day"]
    constrained_throughput = min(data["throughput_per_day"], data["capacity_per_day"])
    gross_annual = constrained_throughput * 365.25 * data["uptime_fraction"]
    delivered = gross_annual * (1 - data["shrink_fraction"])
    gross_revenue = delivered * data["commodity_price_per_unit"]
    variable_costs = gross_annual * (data["gathering_fee_per_unit"] + data["transport_fee_per_unit"] + data["variable_cost_per_unit"])
    annual_ebitda = gross_revenue - variable_costs - data["annual_fixed_cost"]
    pv_factor = sum(1 / ((1 + data["discount_rate_annual"]) ** year) for year in range(1, data["years"] + 1))
    return {
        "asset_name": data["asset_name"], "requested_capacity_utilization_fraction": round(requested_utilization, 6),
        "capacity_limited_throughput_per_day": round(constrained_throughput, 4),
        "annual_gross_volume": round(gross_annual, 2), "annual_delivered_volume": round(delivered, 2),
        "annual_revenue": round(gross_revenue, 2), "annual_variable_cost": round(variable_costs, 2),
        "annual_ebitda_before_tax_and_capex": round(annual_ebitda, 2),
        "undiscounted_life_ebitda": round(annual_ebitda * data["years"], 2),
        "pv_of_ebitda_before_capex": round(annual_ebitda * pv_factor, 2),
        "method": "Steady-state throughput × uptime; shrink applied to delivered sales volume",
        "limitations": ["No tariff escalation, commodity basis, take-or-pay, tax, capital project cost, fuel, quality or contract constraints."],
    }


def activity_opportunities(data: dict[str, Any]) -> dict[str, Any]:
    def distance_miles(latitude: float, longitude: float) -> float:
        radius = 3958.7613
        lat1, lat2 = math.radians(data["target_latitude"]), math.radians(latitude)
        dlat = lat2 - lat1
        dlon = math.radians(longitude - data["target_longitude"])
        hav = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
        return radius * 2 * math.asin(math.sqrt(min(1, hav)))

    type_score = {"permit": 0.45, "rig": 0.65, "frac": 1.0, "completion": 0.85, "production-start": 0.7}
    rows = []
    operators = {value.casefold() for value in data["target_operators"]}
    for event in data["events"]:
        distance = distance_miles(event["latitude"], event["longitude"])
        freshness = max(0, 1 - event["days_old"] / data["freshness_days"])
        proximity = max(0, 1 - distance / data["radius_miles"])
        type_value = type_score[event["event_type"]]
        operator_match = bool(event["operator"] and event["operator"].casefold() in operators)
        score = 0.4 * freshness + 0.3 * proximity + 0.2 * type_value + 0.1 * float(operator_match)
        rows.append({
            "event_id": event["event_id"], "event_type": event["event_type"], "operator": event["operator"],
            "days_old": event["days_old"], "distance_miles": round(distance, 2), "priority_score": round(score, 4),
            "in_radius": distance <= data["radius_miles"], "fresh": event["days_old"] <= data["freshness_days"],
            "operator_match": operator_match, "evidence_ref": event["evidence_ref"],
        })
    rows.sort(key=lambda item: (-item["priority_score"], item["event_id"]))
    return {
        "opportunities": rows, "qualifying_count": sum(row["in_radius"] and row["fresh"] for row in rows),
        "method": "Rule-based rank: 40% recency, 30% distance, 20% event type, 10% target-operator match",
        "limitations": ["Priority is not a sales forecast; only the submitted events and target criteria are considered."],
    }
