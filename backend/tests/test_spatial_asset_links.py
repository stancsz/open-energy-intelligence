from __future__ import annotations

from contextlib import nullcontext
import json
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from backend.app import main


def test_candidate_search_uses_exact_source_license_and_preserves_ambiguity(monkeypatch):
    incident_id, first_id, second_id = str(uuid4()), str(uuid4()), str(uuid4())
    incident = {
        "id": incident_id, "record_type": "reported_incident", "source_key": "INC-1|Legacy",
        "attributes": {"SOURCELICENCENUMBER": "PL-9"}, "source_url": "https://example.invalid/incidents",
        "sha256": "a" * 64, "rights_state": "documented", "terms_label": "terms",
    }
    candidates = [
        {"id": first_id, "source_key": "PL-9|SEG-A|1", "geometry_type": "LINESTRING", "attributes": {"LICENCENUMBER": "PL-9"}},
        {"id": second_id, "source_key": "PL-9|SEG-B|2", "geometry_type": "LINESTRING", "attributes": {"LICENCENUMBER": "PL-9"}},
    ]

    class Connection:
        def execute(self, query, params):
            if "btrim(a.attributes->>'LICENCENUMBER')" in query:
                assert params == ["PL-9"]
                return _Many(candidates)
            if "FROM assets a JOIN datasets d" in query:
                assert params == [UUID(incident_id)]
                return _One(incident)
            if "FROM spatial_asset_links" in query:
                return _Many([{"link_id": "link-1", "to_asset_id": first_id, "state": "proposed",
                               "reviewer": None, "review_note": "", "evidence_note": "exact field equality", "reviewed_at": None}])
            raise AssertionError(query)

    monkeypatch.setattr(main, "db_connection", lambda: nullcontext(Connection()))
    result = main.spatial_asset_link_candidates(UUID(incident_id))

    assert result["candidate_count"] == 2
    assert result["ambiguous"] is True
    assert result["automatic_link_created"] is False
    assert result["from_field"] == "SOURCELICENCENUMBER"
    assert result["to_field"] == "LICENCENUMBER"
    assert result["items"][0]["link"]["state"] == "proposed"
    assert {item["source_key"] for item in result["items"]} == {"PL-9|SEG-A|1", "PL-9|SEG-B|2"}


class _One:
    def __init__(self, row):
        self.row = row

    def fetchone(self):
        return self.row


class _Many:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


@pytest.mark.parametrize("pipeline_license,expected_status", [("PL-9", "proposed"), ("PL-8", 422)])
def test_proposal_requires_incident_source_license_exactly_match_pipeline(monkeypatch, pipeline_license, expected_status):
    incident_id, pipeline_id = uuid4(), uuid4()
    rows = [
        {"id": str(incident_id), "record_type": "reported_incident", "source_key": "INC-1|Legacy",
         "attributes": {"SOURCELICENCENUMBER": "PL-9"}},
        {"id": str(pipeline_id), "record_type": "pipeline", "source_key": "PL-9|SEG-1|1",
         "attributes": {"LICENCENUMBER": pipeline_license}},
    ]
    inserts = []

    class Connection:
        def execute(self, query, params):
            if query.startswith("SELECT"):
                return _Many(rows)
            inserts.append((query, params))
            return _One(None)

    monkeypatch.setattr(main, "db_connection", lambda: nullcontext(Connection()))
    request = main.SpatialAssetLinkRequest(from_asset_id=incident_id, to_asset_id=pipeline_id)
    if expected_status == 422:
        with pytest.raises(HTTPException) as exc:
            main.propose_spatial_asset_link(request)
        assert exc.value.status_code == 422
        assert "proximity is not accepted" in exc.value.detail
        assert inserts == []
        return

    result = main.propose_spatial_asset_link(request)
    assert result["state"] == "proposed"
    assert result["match_value"] == "PL-9"
    assert "does not establish incident causation" in result["evidence_note"]
    assert len(inserts) == 1
    assert "'proposed'" in inserts[0][0]


def test_spatial_link_review_requires_and_persists_reviewer_reason(monkeypatch):
    link_id = uuid4()
    calls = []

    class Transaction:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

    class Connection:
        def transaction(self):
            return Transaction()

        def execute(self, query, params):
            calls.append((query, params))
            return _One({"id": str(link_id)})

    monkeypatch.setattr(main, "db_connection", lambda: nullcontext(Connection()))
    request = main.SpatialAssetLinkReviewRequest(decision="confirmed", reviewer="Reviewer A", note="Matched permit source notice.")

    result = main.review_spatial_asset_link(link_id, request)

    assert result == {"id": str(link_id), "state": "confirmed", "reviewer": "Reviewer A", "note": "Matched permit source notice."}
    assert len(calls) == 3
    assert "reviewed_at = now()" in calls[1][0]
    assert "spatial_asset_link_reviews" in calls[2][0]


def test_case_export_carries_spatial_link_state_and_review_evidence(monkeypatch):
    incident_id, pipeline_id, link_id = str(uuid4()), str(uuid4()), str(uuid4())
    rows = [
        {"id": incident_id, "dataset_id": "dataset-inc", "source_key": "INC-7|Current",
         "record_type": "reported_incident", "name": "Incident", "operator": None, "county": None, "status": None,
         "latitude": 52.4, "longitude": -108.2, "geometry_type": "POINT",
         "geometry": {"type": "Point", "coordinates": [-108.2, 52.4]}, "location_datum": "EPSG:4326",
         "location_reliability": None, "location_granularity": "reported point", "attributes": {},
         "dataset_name": "Incidents", "source_url": "https://example.invalid/incidents", "data_as_of": None,
         "rights_state": "documented", "terms_label": "terms", "sha256": "a" * 64,
         "dataset_retrieved_at": "2026-11-30T00:00:00+00:00"},
        {"id": pipeline_id, "dataset_id": "dataset-pipe", "source_key": "PL-9|SEG-1|1",
         "record_type": "pipeline", "name": "Pipeline", "operator": None, "county": None, "status": None,
         "latitude": None, "longitude": None, "geometry_type": "LINESTRING",
         "geometry": {"type": "LineString", "coordinates": [[-108.2, 52.4], [-108.1, 52.5]]}, "location_datum": "EPSG:4326",
         "location_reliability": None, "location_granularity": "best-fit map line", "attributes": {},
         "dataset_name": "Pipelines", "source_url": "https://example.invalid/pipelines", "data_as_of": None,
         "rights_state": "documented", "terms_label": "terms", "sha256": "b" * 64,
         "dataset_retrieved_at": "2026-11-30T00:00:00+00:00"},
    ]
    link = {
        "id": link_id, "link_type": "incident_source_license_to_pipeline_license", "match_value": "PL-9",
        "from_field": "SOURCELICENCENUMBER", "to_field": "LICENCENUMBER", "method": "exact source-field equality",
        "evidence_note": "exact source fields", "state": "confirmed", "reviewer": "Reviewer A",
        "review_note": "Matched permit source notice.", "created_at": "2026-11-30T00:00:00+00:00",
        "reviewed_at": "2026-11-30T00:01:00+00:00", "from_asset_id": incident_id,
        "from_source_key": "INC-7|Current", "from_dataset_name": "Incidents", "from_source_url": "https://example.invalid/incidents",
        "from_sha256": "a" * 64, "to_asset_id": pipeline_id, "to_source_key": "PL-9|SEG-1|1",
        "to_dataset_name": "Pipelines", "to_source_url": "https://example.invalid/pipelines", "to_sha256": "b" * 64,
    }

    class Connection:
        def execute(self, query, params):
            if "FROM spatial_asset_links l" in query:
                return _Rows([link])
            if "FROM spatial_asset_link_reviews" in query:
                assert params == [[UUID(link_id)]]
                return _Rows([{"link_id": link_id, "decision": "confirmed", "reviewer": "Reviewer A",
                               "note": "Matched permit source notice.", "created_at": "2026-11-30T00:01:00+00:00"}])
            return _Rows(rows)

    monkeypatch.setattr(main, "db_connection", lambda: nullcontext(Connection()))
    response = main.export_case_bundle(bbox="-108.5,52,-107.5,53", source_keys=[])
    case = json.loads(response.body)["openenergy_case"]

    assert case["relationships"]["count"] == 1
    assert case["relationships"]["state_counts"] == {"confirmed": 1}
    assert case["relationships"]["items"][0]["match_value"] == "PL-9"
    assert case["relationships"]["items"][0]["reviews"][0]["note"] == "Matched permit source notice."


class _Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows
