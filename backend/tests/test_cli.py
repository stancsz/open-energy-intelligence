from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path
from uuid import uuid4

import psycopg

from backend.app import cli


def _record(*, dataset_id: str | None = None, source_key: str = "INC-1", granularity: str = "reported point"):
    return {
        "id": str(uuid4()),
        "dataset_id": dataset_id or str(uuid4()),
        "source_key": source_key,
        "record_type": "reported_incident",
        "name": None,
        "operator": None,
        "county": None,
        "status": None,
        "latitude": 52.4,
        "longitude": -108.2,
        "geometry_type": "POINT",
        "geometry": {"type": "Point", "coordinates": [-108.2, 52.4]},
        "location_datum": "EPSG:4326",
        "location_reliability": "reported",
        "location_granularity": granularity,
        "attributes": {"reported": True},
        "dataset_name": "Saskatchewan reported incidents",
        "source_url": "https://example.invalid/incidents",
        "data_as_of": "2026-11-30",
        "rights_state": "documented",
        "terms_label": "Open licence v2",
        "sha256": "a" * 64,
        "dataset_retrieved_at": "2026-11-30T00:00:00+00:00",
    }


def _csv_response(rows, *, extra_bytes: int = 0):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=["dataset_id", "source_key", "payload"])
    writer.writeheader()
    for row in rows:
        writer.writerow({"dataset_id": row["dataset_id"], "source_key": row["source_key"], "payload": ""})
    if extra_bytes:
        stream.write("x" * extra_bytes)

    class Response:
        body = stream.getvalue().encode("utf-8")

    return Response()


def _install_rows(monkeypatch, rows):
    monkeypatch.setattr(cli.api, "assets", lambda **kwargs: {
        "count": len(rows), "limit": kwargs["limit"], "offset": 0, "items": rows,
    })
    by_id = {row["id"]: row for row in rows}
    monkeypatch.setattr(cli.api, "asset_detail", lambda asset_id: by_id[str(asset_id)])
    monkeypatch.setattr(cli.api, "export_assets", lambda *, format, max_rows, **kwargs: _csv_response(rows))


def _invoke(tmp_path: Path, capsys, *extra: str):
    output = tmp_path / "screen.csv"
    receipt = tmp_path / "screen.json"
    code = cli.main([
        "assets", "screen", "--bbox=-108.5,52,-107.5,53", "--record-type=reported_incident",
        "--output", str(output), "--receipt", str(receipt), *extra,
    ])
    return code, output, receipt, capsys.readouterr()


def test_csv_screen_writes_machine_readable_receipt_with_provenance(monkeypatch, tmp_path, capsys):
    row = _record(granularity="legacy legal-subdivision centroid")
    _install_rows(monkeypatch, [row])

    code, output, receipt_path, captured = _invoke(tmp_path, capsys)

    assert code == 0
    result = json.loads(captured.out)
    saved = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert result == saved
    assert result["schema"] == "openenergy.asset-screen/v1"
    assert result["record_count"] == 1
    assert result["artifact"]["format"] == "csv"
    assert result["artifact"]["sha256"] == hashlib.sha256(output.read_bytes()).hexdigest()
    assert result["sources"][0]["sha256"] == "a" * 64
    assert "centroid" in " ".join(result["warnings"])
    assert result["representative_records"][0]["source_key"] == row["source_key"]
    assert not captured.err


def test_geojson_screen_verifies_keys_and_allows_zero_matches(monkeypatch, tmp_path, capsys):
    output = tmp_path / "empty.geojson"
    receipt = tmp_path / "empty.json"
    monkeypatch.setattr(cli.api, "assets", lambda **kwargs: {"count": 0, "limit": kwargs["limit"], "offset": 0, "items": []})
    monkeypatch.setattr(cli.api, "asset_detail", lambda _asset_id: None)

    class Response:
        body = b'{"type":"FeatureCollection","features":[]}'

    monkeypatch.setattr(cli.api, "export_assets", lambda **kwargs: Response())
    code = cli.main([
        "assets", "screen", "--bbox=-108.5,52,-107.5,53", "--format=geojson",
        "--output", str(output), "--receipt", str(receipt),
    ])
    captured = capsys.readouterr()

    assert code == 0
    result = json.loads(captured.out)
    assert result["record_count"] == 0
    assert result["artifact"]["format"] == "geojson"
    assert result["sources"] == []
    assert json.loads(output.read_text(encoding="utf-8"))["features"] == []
    assert json.loads(receipt.read_text(encoding="utf-8")) == result
    assert not captured.err


def test_cli_returns_actionable_filter_errors_before_database_access(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.api, "assets", lambda **_kwargs: (_ for _ in ()).throw(AssertionError("database called")))
    output, receipt = tmp_path / "out.csv", tmp_path / "receipt.json"

    code = cli.main(["assets", "screen", "--output", str(output), "--receipt", str(receipt)])
    missing = json.loads(capsys.readouterr().err)
    assert code == 2
    assert missing["code"] == "FILTER_REQUIRED"
    assert missing["next_action"]

    code = cli.main([
        "assets", "screen", "--bbox=190,52,-107.5,53", "--output", str(output), "--receipt", str(receipt),
    ])
    invalid = json.loads(capsys.readouterr().err)
    assert code == 2
    assert invalid["code"] == "INVALID_FILTER"


def test_dataset_uuid_and_max_rows_are_validated(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.api, "assets", lambda **_kwargs: (_ for _ in ()).throw(AssertionError("database called")))
    output, receipt = tmp_path / "out.csv", tmp_path / "receipt.json"
    for option, value in (("--dataset-id", "not-a-uuid"), ("--max-rows", "1001")):
        code = cli.main([
            "assets", "screen", "--bbox=-108.5,52,-107.5,53", option, value,
            "--output", str(output), "--receipt", str(receipt),
        ])
        error = json.loads(capsys.readouterr().err)
        assert code == 2
        assert error["code"] == "INVALID_FILTER"


def test_screen_rejects_row_cap_without_creating_outputs(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.api, "assets", lambda **kwargs: {"count": 3, "limit": kwargs["limit"], "offset": 0, "items": []})
    output, receipt = tmp_path / "out.csv", tmp_path / "receipt.json"
    code = cli.main([
        "assets", "screen", "--bbox=-108.5,52,-107.5,53", "--max-rows=2",
        "--output", str(output), "--receipt", str(receipt),
    ])
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert error["code"] == "LIMIT_EXCEEDED"
    assert not output.exists()
    assert not receipt.exists()


def test_screen_refuses_existing_and_identical_output_paths_before_database(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cli.api, "assets", lambda **_kwargs: (_ for _ in ()).throw(AssertionError("database called")))
    output = tmp_path / "existing.csv"
    receipt = tmp_path / "receipt.json"
    output.write_text("keep", encoding="utf-8")
    code = cli.main([
        "assets", "screen", "--bbox=-108.5,52,-107.5,53", "--output", str(output), "--receipt", str(receipt),
    ])
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert error["code"] == "OUTPUT_EXISTS"
    assert output.read_text(encoding="utf-8") == "keep"

    code = cli.main([
        "assets", "screen", "--bbox=-108.5,52,-107.5,53", "--output", str(receipt), "--receipt", str(receipt),
    ])
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert error["code"] == "INVALID_FILTER"


def test_second_file_write_failure_removes_artifact(monkeypatch, tmp_path, capsys):
    _install_rows(monkeypatch, [_record()])
    actual_write = cli._write_exclusive
    receipt = tmp_path / "screen.json"

    def fail_receipt(path, content, created):
        if path == receipt:
            raise OSError("disk full")
        actual_write(path, content, created)

    monkeypatch.setattr(cli, "_write_exclusive", fail_receipt)
    code, output, receipt_path, captured = _invoke(tmp_path, capsys)
    error = json.loads(captured.err)
    assert code == 2
    assert error["code"] == "OUTPUT_WRITE_FAILED"
    assert not output.exists()
    assert not receipt_path.exists()


def test_database_unavailable_is_redacted_and_machine_readable(monkeypatch, tmp_path, capsys):
    def unavailable(**_kwargs):
        raise psycopg.OperationalError("postgresql://secret-user:secret-password@bad-host/db")

    monkeypatch.setattr(cli.api, "assets", unavailable)
    output, receipt = tmp_path / "out.csv", tmp_path / "receipt.json"
    code = cli.main([
        "assets", "screen", "--bbox=-108.5,52,-107.5,53", "--output", str(output), "--receipt", str(receipt),
    ])
    captured = capsys.readouterr()
    error = json.loads(captured.err)
    assert code == 2
    assert error["code"] == "DATABASE_UNAVAILABLE"
    assert "secret-password" not in captured.err
    assert error["next_action"]


def test_export_key_mismatch_fails_closed(monkeypatch, tmp_path, capsys):
    row = _record(source_key="screened-key")
    _install_rows(monkeypatch, [row])
    monkeypatch.setattr(cli.api, "export_assets", lambda **kwargs: _csv_response([_record(source_key="other-key")]))

    code, output, receipt, captured = _invoke(tmp_path, capsys)
    error = json.loads(captured.err)
    assert code == 2
    assert error["code"] == "RESULT_CHANGED"
    assert not output.exists()
    assert not receipt.exists()


def test_export_byte_cap_is_enforced(monkeypatch, tmp_path, capsys):
    row = _record()
    _install_rows(monkeypatch, [row])
    monkeypatch.setattr(
        cli.api,
        "export_assets",
        lambda **kwargs: _csv_response([row], extra_bytes=cli.MAX_ARTIFACT_BYTES + 1),
    )
    code, output, receipt, captured = _invoke(tmp_path, capsys)
    error = json.loads(captured.err)
    assert code == 2
    assert error["code"] == "EXPORT_TOO_LARGE"
    assert not output.exists()
    assert not receipt.exists()
