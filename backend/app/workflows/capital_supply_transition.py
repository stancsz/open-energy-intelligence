from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any


def asset_valuation(data: dict[str, Any]) -> dict[str, Any]:
    outcomes = []
    for label, price_factor in (
        ("downside", 1 - data["commodity_price_downside_fraction"]),
        ("base", 1.0),
        ("upside", 1 + data["commodity_price_upside_fraction"]),
    ):
        annual = []
        npv = 0.0
        for row in data["forecast"]:
            revenue = row["production"] * row["realized_price"] * price_factor
            opex = row["production"] * row["operating_cost"]
            net_cashflow = (revenue - opex - row["capital_cost"] - row["other_cost"]) * data["net_revenue_interest"]
            terminal = max(0, (revenue - opex) * data["net_revenue_interest"] * data["terminal_multiple"]) if row["year"] == max(item["year"] for item in data["forecast"]) else 0
            discounted = (net_cashflow + terminal) / ((1 + data["discount_rate"]) ** row["year"])
            npv += discounted
            annual.append({
                "year": row["year"], "revenue": round(revenue, 2), "net_cashflow": round(net_cashflow, 2),
                "terminal_value": round(terminal, 2), "discounted_cashflow": round(discounted, 2),
            })
        outcomes.append({"case": label, "commodity_price_factor": price_factor, "npv": round(npv, 2), "annual": annual})
    return {
        "asset_name": data["asset_name"], "valuation_cases": outcomes,
        "method": "Discounted user-supplied annual operating cash flows; price-only sensitivity; optional terminal EBITDA multiple",
        "limitations": ["Not a reserve report, transaction opinion or investment advice; forecast, ownership, taxes, abandonment, hedges and comps are not independently verified."],
    }


def invoice_audit(data: dict[str, Any]) -> dict[str, Any]:
    def indexed(rows: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], set[str]]:
        index: dict[str, dict[str, Any]] = {}
        duplicates: set[str] = set()
        for row in rows:
            if row["line_id"] in index:
                duplicates.add(row["line_id"])
            index[row["line_id"]] = row
        return index, duplicates

    po, po_duplicates = indexed(data["purchase_order_lines"])
    tickets, ticket_duplicates = indexed(data["field_ticket_lines"])
    pricebook, pricebook_duplicates = indexed(data["pricebook_lines"])
    seen_invoices: set[tuple[str, str]] = set()
    results = []
    for line in data["invoices"]:
        flags = []
        key = (line["invoice_id"], line["line_id"])
        if key in seen_invoices:
            flags.append("duplicate_invoice_line")
        seen_invoices.add(key)
        references = (
            ("purchase_order_line_id", po, po_duplicates, "purchase_order"),
            ("ticket_line_id", tickets, ticket_duplicates, "field_ticket"),
            ("pricebook_line_id", pricebook, pricebook_duplicates, "pricebook"),
        )
        compared = {}
        for field, source, duplicates, label in references:
            ref_id = line.get(field)
            if ref_id is None:
                if label == "purchase_order":
                    flags.append("missing_purchase_order_reference")
                elif label == "field_ticket":
                    flags.append("missing_field_ticket_reference")
                elif pricebook:
                    flags.append("missing_pricebook_reference")
                continue
            if ref_id not in source:
                flags.append(f"unmatched_{label}_line")
                continue
            if ref_id in duplicates:
                flags.append(f"duplicate_{label}_source_line")
            reference = source[ref_id]
            quantity_delta = line["quantity"] - reference["quantity"]
            price_delta = line["unit_price"] - reference["unit_price"]
            compared[label] = {"quantity_delta": round(quantity_delta, 6), "unit_price_delta": round(price_delta, 6)}
            def outside_tolerance(delta: float, baseline: float) -> bool:
                return abs(delta) > max(data["absolute_tolerance"], abs(baseline) * data["relative_tolerance"])
            if outside_tolerance(quantity_delta, reference["quantity"]):
                flags.append(f"{label}_quantity_mismatch")
            if outside_tolerance(price_delta, reference["unit_price"]):
                flags.append(f"{label}_price_mismatch")
        results.append({
            "invoice_id": line["invoice_id"], "line_id": line["line_id"],
            "invoice_amount": round(line["quantity"] * line["unit_price"], 2),
            "flags": sorted(set(flags)), "compared": compared,
            "review_required": bool(flags),
        })
    flagged = sum(item["review_required"] for item in results)
    return {
        "invoice_lines": results, "line_count": len(results), "flagged_line_count": flagged,
        "method": "Exact reference linkage with quantity and unit-price tolerance checks",
        "limitations": ["Flags exceptions for human review; cannot establish fraud, contract interpretation or payment entitlement."],
    }


def mineral_check_stub_reconciliation(data: dict[str, Any]) -> dict[str, Any]:
    cents = Decimal("0.01")
    tolerance = Decimal(str(data["absolute_tolerance"]))
    seen: set[tuple[str, str]] = set()
    expected_total = Decimal("0")
    reported_total = Decimal("0")
    results = []
    for line in data["lines"]:
        key = (line["statement_id"], line["line_id"])
        flags: list[str] = []
        if key in seen:
            flags.append("duplicate_statement_line")
        seen.add(key)

        gross = Decimal(str(line["gross_amount"]))
        deductions = Decimal(str(line["pre_interest_deductions"]))
        interest = Decimal(str(line["net_revenue_interest"]))
        reported = Decimal(str(line["reported_net_amount"])).quantize(cents, rounding=ROUND_HALF_UP)
        expected = ((gross - deductions) * interest).quantize(cents, rounding=ROUND_HALF_UP)
        variance = (reported - expected).quantize(cents, rounding=ROUND_HALF_UP)
        if abs(variance) > tolerance:
            flags.append("net_amount_mismatch")
        expected_total += expected
        reported_total += reported
        results.append({
            "statement_id": line["statement_id"], "line_id": line["line_id"],
            "property_id": line["property_id"], "payee_id": line["payee_id"], "period": line["period"],
            "gross_amount": format(gross.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
            "pre_interest_deductions": format(deductions.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
            "net_revenue_interest": format(interest, "f"),
            "expected_net_amount": format(expected, ".2f"),
            "reported_net_amount": format(reported, ".2f"),
            "variance_reported_minus_expected": format(variance, ".2f"),
            "flags": sorted(flags), "review_required": bool(flags), "source_ref": line["source_ref"],
        })
    flagged = sum(item["review_required"] for item in results)
    total_variance = reported_total - expected_total
    return {
        "lines": results, "line_count": len(results), "flagged_line_count": flagged,
        "expected_net_total": format(expected_total.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
        "reported_net_total": format(reported_total.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
        "total_variance_reported_minus_expected": format(total_variance.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
        "formula": "(gross_amount - pre_interest_deductions) * user_supplied_net_revenue_interest",
        "method": "Decimal currency arithmetic with half-up cent rounding and a user-supplied absolute tolerance",
        "limitations": ["Does not verify title, ownership decimal, lease terms, tax, operator deductions, source documents or payment entitlement; flags require human review."],
    }


def mineral_owner_decimal_reconciliation(data: dict[str, Any]) -> dict[str, Any]:
    tolerance = Decimal(str(data["decimal_tolerance"]))
    expected_total = Decimal(str(data["expected_total_interest"]))
    gross_acres = Decimal(str(data["gross_acres"]))
    source_total = Decimal("0")
    payor_total = Decimal("0")
    results = []
    global_flags: list[str] = []

    for owner in data["owners"]:
        source = Decimal(str(owner["source_interest"]))
        payor = Decimal(str(owner["payor_interest"])) if owner["payor_interest"] is not None else None
        flags: list[str] = []
        source_total += source

        if payor is None:
            flags.append("payor_decimal_missing")
        else:
            payor_total += payor
            variance = payor - source
            if abs(variance) > tolerance:
                flags.append("payor_decimal_mismatch")
            if not owner["payor_ref"]:
                flags.append("payor_source_ref_missing")

        results.append({
            "payee_id": owner["payee_id"],
            "source_interest": format(source, "f"),
            "payor_interest": format(payor, "f") if payor is not None else None,
            "variance_payor_minus_source": format(payor - source, "f") if payor is not None else None,
            "source_net_acres": format((gross_acres * source).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP), ".6f"),
            "payor_net_acres": format((gross_acres * payor).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP), ".6f") if payor is not None else None,
            "flags": sorted(flags),
            "review_required": bool(flags),
            "source_ref": owner["source_ref"],
            "payor_ref": owner["payor_ref"],
        })

    if abs(source_total - expected_total) > tolerance:
        global_flags.append("source_interest_total_not_expected")
    if abs(payor_total - expected_total) > tolerance:
        global_flags.append("payor_interest_total_not_expected")

    variance_total = payor_total - source_total
    return {
        "property_id": data["property_id"],
        "gross_acres": format(gross_acres, "f"),
        "expected_total_interest": format(expected_total, "f"),
        "source_total_interest": format(source_total, "f"),
        "payor_total_interest": format(payor_total, "f"),
        "aggregate_variance_payor_minus_source": format(variance_total, "f"),
        "owners": results,
        "owner_count": len(results),
        "flagged_owner_count": sum(owner["review_required"] for owner in results),
        "flags": sorted(global_flags),
        "status": "review_required" if global_flags or any(owner["review_required"] for owner in results) else "arithmetic_matches",
        "formula": "net_acres = gross_acres * user_supplied_interest; variance = payor_interest - source_interest",
        "method": "Exact Decimal arithmetic; interest comparisons use the user-supplied tolerance; acreage results round half-up to six decimal places.",
        "limitations": ["Arithmetic comparison of user-normalized values only; it does not determine title, identity, ownership, division-order validity, payment rights or legal entitlement."],
    }


def jib_statement_reconciliation(data: dict[str, Any]) -> dict[str, Any]:
    cents = Decimal("0.01")
    tolerance = Decimal(str(data["absolute_tolerance"]))
    statement_total = Decimal(str(data["statement_total"])).quantize(cents, rounding=ROUND_HALF_UP)
    seen: set[tuple[str, str]] = set()
    expected_total = Decimal("0")
    reported_total = Decimal("0")
    results = []

    for line in data["lines"]:
        key = (data["statement_id"], line["line_id"])
        flags: list[str] = []
        if key in seen:
            flags.append("duplicate_jib_line")
        seen.add(key)

        gross = Decimal(str(line["gross_charge_amount"]))
        interest = Decimal(str(line["participating_interest"]))
        reported = Decimal(str(line["reported_partner_amount"])).quantize(cents, rounding=ROUND_HALF_UP)
        expected = (gross * interest).quantize(cents, rounding=ROUND_HALF_UP)
        variance = (reported - expected).quantize(cents, rounding=ROUND_HALF_UP)
        if abs(variance) > tolerance:
            flags.append("partner_share_mismatch")

        expected_total += expected
        reported_total += reported
        results.append({
            "line_id": line["line_id"],
            "asset_id": line["asset_id"],
            "cost_category": line["cost_category"],
            "gross_charge_amount": format(gross.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
            "participating_interest": format(interest, "f"),
            "expected_partner_amount": format(expected, ".2f"),
            "reported_partner_amount": format(reported, ".2f"),
            "variance_reported_minus_expected": format(variance, ".2f"),
            "flags": sorted(flags),
            "review_required": bool(flags),
            "source_ref": line["source_ref"],
        })

    header_variance = (reported_total - statement_total).quantize(cents, rounding=ROUND_HALF_UP)
    partner_share_variance = (reported_total - expected_total).quantize(cents, rounding=ROUND_HALF_UP)
    global_flags: list[str] = []
    if abs(header_variance) > tolerance:
        global_flags.append("statement_header_total_mismatch")
    if abs(partner_share_variance) > tolerance:
        global_flags.append("aggregate_partner_share_mismatch")

    return {
        "statement_id": data["statement_id"],
        "partner_id": data["partner_id"],
        "period": data["period"],
        "currency_code": data["currency_code"],
        "line_count": len(results),
        "flagged_line_count": sum(line["review_required"] for line in results),
        "statement_header_total": format(statement_total, ".2f"),
        "reported_line_total": format(reported_total.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
        "expected_partner_total": format(expected_total.quantize(cents, rounding=ROUND_HALF_UP), ".2f"),
        "header_variance_reported_lines_minus_header": format(header_variance, ".2f"),
        "partner_share_variance_reported_minus_expected": format(partner_share_variance, ".2f"),
        "lines": results,
        "flags": sorted(global_flags),
        "status": "review_required" if global_flags or any(line["review_required"] for line in results) else "arithmetic_matches",
        "formula": "expected_partner_amount = gross_charge_amount * user_supplied_participating_interest",
        "method": "Decimal line arithmetic with half-up cent rounding; statement and aggregate comparisons use a user-supplied absolute tolerance",
        "limitations": ["User-normalized arithmetic only; does not parse vendor-specific layouts, validate joint operating agreements or allocations, determine tax or payment rights, or authorize payment."],
    }


def emissions_scenario(data: dict[str, Any]) -> dict[str, Any]:
    rows = []
    baseline = 0.0
    scenario = 0.0
    for source in data["sources"]:
        baseline_tonnes = source["activity_quantity"] * source["factor_kg_co2e_per_unit"] / 1000
        scenario_tonnes = baseline_tonnes * (1 - source["reduction_fraction"])
        baseline += baseline_tonnes
        scenario += scenario_tonnes
        rows.append({
            "source_name": source["source_name"], "activity_unit": source["activity_unit"],
            "baseline_tonnes_co2e": round(baseline_tonnes, 6), "scenario_tonnes_co2e": round(scenario_tonnes, 6),
            "reduction_fraction": source["reduction_fraction"],
            "reduction_tonnes_co2e": round(baseline_tonnes - scenario_tonnes, 6),
        })
    return {
        "inventory_name": data["inventory_name"], "factor_basis": data["factor_basis"],
        "baseline_tonnes_co2e": round(baseline, 6), "scenario_tonnes_co2e": round(scenario, 6),
        "reduction_tonnes_co2e": round(baseline - scenario, 6),
        "reduction_fraction": round((baseline - scenario) / baseline, 6) if baseline else 0,
        "sources": rows, "method": "Activity × user-supplied emission factor; scenario applies user-supplied reduction fractions",
        "limitations": ["Factors and boundaries are user supplied; this is not a verified GHG inventory, regulatory filing or assurance opinion."],
    }
