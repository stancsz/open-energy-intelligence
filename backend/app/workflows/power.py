from __future__ import annotations

from typing import Any


def site_screen(data: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for candidate in data["candidates"]:
        land_fit = min(1, candidate["available_land_acres"] / candidate["required_land_acres"])
        interconnection_fit = min(1, candidate["interconnection_capacity_mw"] / candidate["requested_capacity_mw"])
        distance_fit = max(0, 1 - candidate["substation_distance_miles"] / candidate["maximum_substation_distance_miles"])
        components = {
            "land_fit": land_fit, "interconnection_fit": interconnection_fit, "distance_fit": distance_fit,
            "queue_headroom": 1 - candidate["queue_congestion_score"], "hazard_avoidance": 1 - candidate["hazard_score"],
            "land_control": candidate["land_control_score"], "water_access": candidate["water_access_score"],
        }
        weights = {"land_fit": .20, "interconnection_fit": .20, "distance_fit": .15, "queue_headroom": .15, "hazard_avoidance": .10, "land_control": .10, "water_access": .10}
        score = sum(components[key] * weight for key, weight in weights.items())
        gates = {
            "enough_land": candidate["available_land_acres"] >= candidate["required_land_acres"],
            "enough_interconnection_capacity": candidate["interconnection_capacity_mw"] >= candidate["requested_capacity_mw"],
            "within_distance_limit": candidate["substation_distance_miles"] <= candidate["maximum_substation_distance_miles"],
            "minimum_score": score >= data["minimum_score"],
        }
        rows.append({
            "name": candidate["name"], "score": round(score, 4),
            "screen_result": "advance_to_diligence" if all(gates.values()) else "hold_or_reject",
            "gates": gates, "score_components": {key: round(value, 4) for key, value in components.items()},
            "weights": weights,
        })
    rows.sort(key=lambda item: (-item["score"], item["name"]))
    return {
        "technology": data["technology"], "candidates": rows,
        "method": "Weighted transparent pre-screen with hard land, capacity and distance gates",
        "limitations": ["Not an engineering study, interconnection study, environmental review, permitting decision or production forecast."],
    }


def interconnection_queue_screen(data: dict[str, Any]) -> dict[str, Any]:
    stage_points = {"application": 0.35, "study": 0.6, "agreement": 0.85, "construction": 1.0, "withdrawn": 0.0}
    rows = []
    for project in data["projects"]:
        age = max(0, data["as_of_year"] - project["queue_year"])
        age_drag = min(0.35, age * 0.04)
        restudy_drag = min(0.3, project["restudy_count"] * 0.07)
        site_bonus = 0.15 * project["site_control_fraction"]
        score = max(0, min(1, stage_points[project["milestone_stage"]] - age_drag - restudy_drag + site_bonus))
        flags = []
        if project["milestone_stage"] == "withdrawn":
            flags.append("withdrawn_status")
        if age >= 4:
            flags.append("aged_in_queue")
        if project["restudy_count"]:
            flags.append("restudy_count_present")
        if project["site_control_fraction"] < 0.5:
            flags.append("limited_site_control_evidence")
        rows.append({
            "project_id": project["project_id"], "requested_mw": project["requested_mw"],
            "queue_age_years": age, "stage_score": stage_points[project["milestone_stage"]],
            "priority_score": round(score, 4), "flags": flags, "source_ref": project["source_ref"],
        })
    rows.sort(key=lambda item: (-item["priority_score"], item["project_id"]))
    return {
        "projects": rows, "method": "Milestone stage less explicit age and restudy penalties plus site-control evidence",
        "limitations": ["Score is a document-review priority, not a probability of project completion or a substitute for ISO/utility queue records."],
    }


def power_position_scenarios(data: dict[str, Any]) -> dict[str, Any]:
    baseline = data["positions"][0]["scenarios"]
    baseline_probs = {scenario["name"]: scenario["probability"] for scenario in baseline}
    if abs(sum(baseline_probs.values()) - 1) > 1e-6:
        raise ValueError("scenario probabilities for each position must sum to 1")
    if len(baseline_probs) != len(baseline):
        raise ValueError("scenario names must be unique within each position")
    positions_by_name = {position["position_id"]: {scenario["name"]: scenario for scenario in position["scenarios"]} for position in data["positions"]}
    for position_id, scenarios in positions_by_name.items():
        if set(scenarios) != set(baseline_probs) or any(abs(scenarios[name]["probability"] - probability) > 1e-6 for name, probability in baseline_probs.items()):
            raise ValueError(f"position {position_id} must use the same scenario names and probabilities as the other positions")
    outcomes = []
    for name, probability in baseline_probs.items():
        pnl = 0.0
        position_results = []
        for position in data["positions"]:
            market_price = positions_by_name[position["position_id"]][name]["price_per_mwh"]
            position_pnl = position["volume_mwh"] * (market_price - position["fixed_price_per_mwh"])
            pnl += position_pnl
            position_results.append({"position_id": position["position_id"], "market_price_per_mwh": market_price, "pnl": round(position_pnl, 2)})
        outcomes.append({"scenario": name, "probability": probability, "pnl": round(pnl, 2), "positions": position_results})
    outcomes.sort(key=lambda item: item["pnl"])
    expected_pnl = sum(item["pnl"] * item["probability"] for item in outcomes)
    tail_probability = 1 - data["confidence_level"]
    remaining = tail_probability
    weighted_tail_loss = 0.0
    for outcome in outcomes:
        portion = min(remaining, outcome["probability"])
        weighted_tail_loss += max(0, -outcome["pnl"]) * portion
        remaining -= portion
        if remaining <= 1e-12:
            break
    es = weighted_tail_loss / tail_probability if tail_probability else 0
    worst = outcomes[0]
    return {
        "scenario_outcomes": outcomes, "expected_pnl": round(expected_pnl, 2),
        "worst_scenario": worst["scenario"], "worst_scenario_pnl": worst["pnl"],
        "historical_var_not_estimated": True, "scenario_tail_expected_shortfall": round(es, 2),
        "confidence_level": data["confidence_level"],
        "method": "Finite user-supplied price scenarios; probability-weighted P&L and loss-tail average",
        "limitations": ["Scenario distribution is user supplied; not statistical VaR, a forecast, a hedge recommendation or a trading signal."],
    }
