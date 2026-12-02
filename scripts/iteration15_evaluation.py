"""Matched API/MCP evaluation for Iteration 15.

Inputs and outputs are synthetic. The API database boundary is replaced by an
in-memory recorder so this repeatable evaluation never writes to a real DB.
The independent reference calculations below intentionally do not call the
application workflow engine.
"""

from __future__ import annotations

import argparse
import asyncio
import copy
import hashlib
import json
import logging
import os
import sys
from contextlib import contextmanager
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any
from unittest.mock import patch

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY_ROOT))

from fastapi.testclient import TestClient
from mcp import Client

from backend.app import main as api
from backend.app import mcp_server


WORKFLOW_ID = "production-history-backtest"
Q2 = Decimal("0.01")
Q6 = Decimal("0.000001")


def _decimal_text(value: Decimal) -> str:
    return "0" if value == 0 else format(value.normalize(), "f")


def _canonical_sha256(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def make_cases() -> list[dict[str, Any]]:
    """Return a deterministic 8-development/4-heldout case set."""
    cases = []
    for index in range(12):
        count = 3 + index % 3
        observations = []
        for month in range(count):
            year = 2026 + month // 12
            month_number = month % 12 + 1
            actual = Decimal(800 + index * 41 + month * 29)
            if index in {3, 10} and month == 0:
                actual = Decimal("0")
            delta = Decimal(((index + month) % 5 - 2) * 17)
            central = max(Decimal("0"), actual + delta)
            half_width = Decimal(12 + (index % 4) * 5)
            low = max(Decimal("0"), central - half_width)
            high = central + half_width
            cohort = "dev" if index < 8 else "holdout"
            case_id = f"{cohort}-{index:02d}"
            observations.append({
                "period": f"{year:04d}-{month_number:02d}",
                "actual_volume": _decimal_text(actual),
                "low_forecast_volume": _decimal_text(low),
                "central_forecast_volume": _decimal_text(central),
                "high_forecast_volume": _decimal_text(high),
                "actual_source_ref": f"synthetic:{case_id}:actual-{month_number:02d}",
                "forecast_source_ref": f"synthetic:{case_id}:forecast-{month_number:02d}",
            })
        cases.append({
            "case_id": f"{'dev' if index < 8 else 'holdout'}-{index:02d}",
            "inputs": {
                "series_name": f"Synthetic Iteration 15 case {index:02d}",
                "product": "oil" if index % 2 == 0 else "gas",
                "observations": observations,
            },
        })
    return cases


def independent_metrics(inputs: dict[str, Any]) -> dict[str, Any]:
    """Recompute all backtest metrics directly from the submitted values."""
    observations = inputs["observations"]
    actuals = [Decimal(row["actual_volume"]) for row in observations]
    lows = [Decimal(row["low_forecast_volume"]) for row in observations]
    centrals = [Decimal(row["central_forecast_volume"]) for row in observations]
    highs = [Decimal(row["high_forecast_volume"]) for row in observations]
    errors = [central - actual for central, actual in zip(centrals, actuals)]
    absolute = [abs(error) for error in errors]
    total_actual = sum(actuals, Decimal("0"))
    total_central = sum(centrals, Decimal("0"))
    nonzero_ape = [abs(error) / actual * Decimal("100") for error, actual in zip(errors, actuals) if actual]
    covered = [low <= actual <= high for low, actual, high in zip(lows, actuals, highs)]
    count = Decimal(len(observations))
    coverage_count = sum(covered)
    zero_actual_count = sum(actual == 0 for actual in actuals)
    flags: list[str] = []
    if total_actual == 0:
        flags.append("percentage_metrics_undefined_for_zero_total_actual")
    if zero_actual_count:
        flags.append("mape_excludes_zero_actual_periods")
    if coverage_count < len(observations):
        flags.append("some_actuals_outside_low_high_interval")
    result: dict[str, Any] = {
        "series_name": inputs["series_name"],
        "product": inputs["product"],
        "volume_unit": "bbl" if inputs["product"] == "oil" else "mcf",
        "period_count": len(observations),
        "total_actual_volume": _decimal_text(total_actual),
        "total_central_forecast_volume": _decimal_text(total_central),
        "mean_absolute_error": _decimal_text(sum(absolute, Decimal("0")) / count),
        "root_mean_squared_error": str((sum((error * error for error in errors), Decimal("0")) / count).sqrt().quantize(Q6, rounding=ROUND_HALF_UP)),
        "weighted_absolute_percentage_error_pct": None if total_actual == 0 else str((sum(absolute, Decimal("0")) / total_actual * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)),
        "forecast_bias_pct_of_actual": None if total_actual == 0 else str((sum(errors, Decimal("0")) / total_actual * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)),
        "mean_absolute_percentage_error_pct": None if not nonzero_ape else str((sum(nonzero_ape, Decimal("0")) / Decimal(len(nonzero_ape))).quantize(Q2, rounding=ROUND_HALF_UP)),
        "mape_period_count": len(nonzero_ape),
        "zero_actual_period_count": sum(actual == 0 for actual in actuals),
        "low_high_interval_coverage_pct": str((Decimal(coverage_count) / count * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)),
        "low_high_interval_covered_periods": coverage_count,
        "mean_low_high_interval_width": _decimal_text(sum((high - low for low, high in zip(lows, highs)), Decimal("0")) / count),
        "central_forecast_over_actual_periods": sum(error > 0 for error in errors),
        "central_forecast_under_actual_periods": sum(error < 0 for error in errors),
        "central_forecast_exact_periods": sum(error == 0 for error in errors),
        "flags": flags,
    }
    rows = []
    for row, actual, low, central, high, error, is_covered in zip(observations, actuals, lows, centrals, highs, errors, covered):
        row_flags: list[str] = []
        if actual == 0:
            row_flags.append("percentage_error_undefined_for_zero_actual")
        if not is_covered:
            row_flags.append("actual_outside_low_high_interval")
        rows.append({
            "period": row["period"],
            "actual_volume": _decimal_text(actual),
            "low_forecast_volume": _decimal_text(low),
            "central_forecast_volume": _decimal_text(central),
            "high_forecast_volume": _decimal_text(high),
            "error_central_minus_actual": _decimal_text(error),
            "absolute_error": _decimal_text(abs(error)),
            "absolute_percentage_error_pct": None if actual == 0 else str((abs(error) / actual * Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)),
            "interval_covered": is_covered,
            "actual_source_ref": row["actual_source_ref"],
            "forecast_source_ref": row["forecast_source_ref"],
            "flags": row_flags,
        })
    result["periods"] = rows
    return result


def assert_matches_reference(output: dict[str, Any], inputs: dict[str, Any]) -> None:
    expected = independent_metrics(inputs)
    for key, value in expected.items():
        assert output.get(key) == value, f"{key}: expected {value!r}, got {output.get(key)!r}"
    for actual_row, expected_row in zip(output["periods"], expected["periods"]):
        for key, value in expected_row.items():
            assert actual_row.get(key) == value, f"period {actual_row['period']} {key}: expected {value!r}, got {actual_row.get(key)!r}"


def _assert_evaluator_controls(inputs: dict[str, Any]) -> None:
    from backend.app.workflows.engine import validate_and_run

    _, _, good = validate_and_run(WORKFLOW_ID, inputs)
    assert_matches_reference(good, inputs)
    corrupted = copy.deepcopy(good)
    corrupted["mean_absolute_error"] = _decimal_text(Decimal(corrupted["mean_absolute_error"]) + 1)
    try:
        assert_matches_reference(corrupted, inputs)
    except AssertionError:
        return
    raise AssertionError("Independent evaluator accepted deliberately corrupted metrics")


class _RecordingConnection:
    def __init__(self, writes: list[dict[str, Any]]):
        self.writes = writes

    def execute(self, sql: str, params: list[Any]) -> None:
        self.writes.append({"sql": sql, "params": params})


@contextmanager
def _recording_db(writes: list[dict[str, Any]]):
    yield _RecordingConnection(writes)


async def evaluate(output_path: Path) -> dict[str, Any]:
    logging.getLogger("httpx").setLevel(logging.WARNING)
    cases = make_cases()
    _assert_evaluator_controls(cases[0]["inputs"])
    writes: list[dict[str, Any]] = []
    rows = []
    stable_hashes: dict[str, set[tuple[str, str]]] = {case["case_id"]: set() for case in cases}
    api_pending_review = 0
    mcp_db_calls = 0

    listed = None
    described = None
    async with Client(mcp_server.server) as mcp_client:
        tool_listing = await mcp_client.list_tools()
        names = {tool.name for tool in tool_listing.tools}
        assert {"list_workflows", "describe_workflow", "run_workflow"}.issubset(names)
        run_tool = next(tool for tool in tool_listing.tools if tool.name == "run_workflow")
        input_schema = run_tool.input_schema
        assert "workflow_id" in input_schema["properties"]
        listed = (await mcp_client.call_tool("list_workflows", {})).structured_content
        described = (await mcp_client.call_tool("describe_workflow", {"workflow_id": WORKFLOW_ID})).structured_content
        assert listed["count"] == 1 and listed["items"][0]["workflow_id"] == WORKFLOW_ID
        assert described["input_schema"]["properties"]["observations"]["minItems"] == 3

        for case in cases:
            case_id, inputs = case["case_id"], case["inputs"]
            source_refs = [ref for row in inputs["observations"] for ref in (row["actual_source_ref"], row["forecast_source_ref"])]
            for repeat in range(3):
                with patch.object(api, "db_connection", lambda: _recording_db(writes)):
                    response = TestClient(api.app).post("/api/v1/workflow-runs", json={
                        "workflow_id": WORKFLOW_ID,
                        "inputs": inputs,
                        "source_refs": source_refs,
                    })
                assert response.status_code == 200, response.text
                api_result = response.json()
                assert api_result["state"] == "pending_review"
                api_pending_review += 1
                assert_matches_reference(api_result["output"], inputs)

                def forbidden_db_connection():
                    nonlocal mcp_db_calls
                    mcp_db_calls += 1
                    raise AssertionError("MCP workflow execution tried to open the API database")

                with patch.object(api, "db_connection", forbidden_db_connection):
                    result = await mcp_client.call_tool("run_workflow", {"workflow_id": WORKFLOW_ID, "inputs": inputs})
                assert not result.is_error, result.content
                mcp_result = result.structured_content
                assert mcp_result["workflow_id"] == WORKFLOW_ID
                assert mcp_result["source_refs_verified"] is False
                assert mcp_result["source_refs"] == source_refs
                assert mcp_result["output"] == api_result["output"]
                assert mcp_result["input_sha256"] == api_result["input_sha256"]
                assert mcp_result["output_sha256"] == _canonical_sha256({"output": api_result["output"]})
                assert mcp_result["input_sha256"] == _canonical_sha256({"inputs": mcp_result["inputs"], "source_refs": source_refs})
                assert_matches_reference(mcp_result["output"], inputs)
                stable_hashes[case_id].add((mcp_result["input_sha256"], mcp_result["output_sha256"]))
                rows.append({
                    "case_id": case_id,
                    "cohort": "development" if case_id.startswith("dev-") else "heldout",
                    "repeat": repeat + 1,
                    "api_state": api_result["state"],
                    "api_output_sha256": _canonical_sha256({"output": api_result["output"]}),
                    "mcp_input_sha256": mcp_result["input_sha256"],
                    "mcp_output_sha256": mcp_result["output_sha256"],
                    "independent_check": "pass",
                })

        malformed_cases = []
        bad_months = copy.deepcopy(cases[0]["inputs"])
        bad_months["observations"][1]["period"] = "2026-03"
        malformed_cases.append(("nonconsecutive-months", bad_months, "consecutive months"))
        bad_bounds = copy.deepcopy(cases[0]["inputs"])
        first = bad_bounds["observations"][0]
        first["low_forecast_volume"] = str(Decimal(first["central_forecast_volume"]) + 1)
        malformed_cases.append(("unordered-forecast-bounds", bad_bounds, "low <= central <= high"))
        negative_results = []
        for control_id, invalid_inputs, expected_recovery in malformed_cases:
            before_writes = len(writes)
            def forbidden_db_connection():
                nonlocal mcp_db_calls
                mcp_db_calls += 1
                raise AssertionError("MCP validation opened the API database")
            with patch.object(api, "db_connection", forbidden_db_connection):
                invalid_result = await mcp_client.call_tool("run_workflow", {"workflow_id": WORKFLOW_ID, "inputs": invalid_inputs})
            error_text = " ".join(block.text for block in invalid_result.content if getattr(block, "text", None))
            assert invalid_result.is_error, f"{control_id} unexpectedly succeeded"
            assert expected_recovery in error_text, f"{control_id} lacked recovery detail: {error_text}"
            assert invalid_result.structured_content is None
            assert len(writes) == before_writes
            negative_results.append({"control_id": control_id, "failed_closed": True, "recovery_detail": expected_recovery, "partial_artifact": False})

    assert all(len(hashes) == 1 for hashes in stable_hashes.values())
    assert api_pending_review == 36
    assert len(writes) == api_pending_review
    assert mcp_db_calls == 0
    assert len(rows) == 36
    assert sum(row["cohort"] == "development" for row in rows) == 24
    assert sum(row["cohort"] == "heldout" for row in rows) == 12
    report = {
        "schema_version": "openenergy.iteration-15-evaluation/v1",
        "workflow_id": WORKFLOW_ID,
        "engine_version": listed["engine_version"],
        "workflow_version": described["version"],
        "synthetic_data_only": True,
        "case_count": len(cases),
        "independent_units": {"development": 8, "heldout": 4},
        "repeats_per_case": 3,
        "api_pending_review_runs": api_pending_review,
        "recorded_api_inserts_in_ephemeral_recorder": len(writes),
        "mcp_database_calls": mcp_db_calls,
        "mcp_local_artifact_write": "performed by the calling agent; this evaluator did not write the receipt file",
        "valid_runs": rows,
        "valid_case_outputs_pass": len(stable_hashes),
        "valid_case_outputs_total": len(cases),
        "valid_run_outputs_pass": len(rows),
        "valid_run_outputs_total": len(rows),
        "heldout_cases_pass": sum(case_id.startswith("holdout-") for case_id, hashes in stable_hashes.items() if len(hashes) == 1),
        "heldout_cases_total": 4,
        "heldout_run_outputs_pass": sum(row["cohort"] == "heldout" for row in rows),
        "heldout_run_outputs_total": sum(row["cohort"] == "heldout" for row in rows),
        "stable_digest_cases": len(stable_hashes),
        "negative_controls": negative_results,
        "evaluator_control": "known-good accepted; deliberately corrupted MAE rejected",
        "decision": "pass" if len(rows) == 36 and all(len(hashes) == 1 for hashes in stable_hashes.values()) else "fail",
        "limitations": [
            "Synthetic cases and an in-memory API database recorder do not establish customer value or live database integration.",
            "This compares the actual FastAPI route and official MCP SDK in-process client on the same code and inputs; it is not a commercial-vendor benchmark.",
            "Codex agent-side MCP execution is recorded separately; the tested host blocked agent-authored receipt persistence, so that acceptance remains open.",
        ],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(os.environ.get("TEMP", ".")) / "openenergy-iteration-15-evaluation.json")
    parser.add_argument("--receipt", type=Path, help="Independently validate one saved MCP result envelope instead of running the matched-case evaluation.")
    args = parser.parse_args()
    if args.receipt:
        envelope = json.loads(args.receipt.read_text(encoding="utf-8"))
        assert envelope["workflow_id"] == WORKFLOW_ID
        assert envelope["source_refs_verified"] is False
        refs = [ref for row in envelope["inputs"]["observations"] for ref in (row["actual_source_ref"], row["forecast_source_ref"])]
        assert envelope["source_refs"] == refs
        assert envelope["input_sha256"] == _canonical_sha256({"inputs": envelope["inputs"], "source_refs": refs})
        assert envelope["output_sha256"] == _canonical_sha256({"output": envelope["output"]})
        assert_matches_reference(envelope["output"], envelope["inputs"])
        file_sha256 = hashlib.sha256(args.receipt.read_bytes()).hexdigest()
        print(json.dumps({
            "receipt_path": str(args.receipt.resolve()),
            "artifact_sha256": file_sha256,
            "input_sha256": envelope["input_sha256"],
            "output_sha256": envelope["output_sha256"],
            "workflow_version": envelope["workflow_version"],
            "engine_version": envelope["engine_version"],
            "independent_metrics": {key: envelope["output"][key] for key in (
                "mean_absolute_error", "root_mean_squared_error", "weighted_absolute_percentage_error_pct",
                "forecast_bias_pct_of_actual", "mean_absolute_percentage_error_pct", "low_high_interval_coverage_pct",
            )},
            "source_refs_preserved": len(refs),
            "source_refs_verified": envelope["source_refs_verified"],
            "independent_check": "pass",
        }, indent=2))
        return 0
    report = asyncio.run(evaluate(args.output))
    print(json.dumps({key: report[key] for key in ("schema_version", "case_count", "valid_case_outputs_pass", "valid_case_outputs_total", "valid_run_outputs_pass", "valid_run_outputs_total", "heldout_cases_pass", "heldout_cases_total", "stable_digest_cases", "negative_controls", "mcp_database_calls", "decision", "limitations")}, indent=2))
    return 0 if report["decision"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
