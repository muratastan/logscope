"""F2 route contract and both ingestion paths, using isolated test DB."""
import json
import secrets
import pytest
from backend.event_contract import ALLOWED_ROUTE_TEMPLATES, valid_event
from LogScope_F2_Rota_Koruma import api_probe, APPROVED, BAD_ROUTES, event

def test_policy_matches_controlled_source():
    assert ALLOWED_ROUTE_TEMPLATES == frozenset(APPROVED)

@pytest.mark.parametrize("route", APPROVED)
def test_approved_templates(route):
    assert valid_event(event("qa-valid", route))["route"] == route

@pytest.mark.parametrize("route", BAD_ROUTES)
def test_unapproved_routes_rejected(route):
    assert valid_event(event("qa-invalid", route)) is None

def test_both_upload_paths_no_raw_route_persisted():
    from fastapi.testclient import TestClient
    from sqlalchemy import select
    from backend import fullstack as f
    with TestClient(f.app) as client:
        report = api_probe(client, expected_storage="sqlite")
    assert report["passed"]
    with f.engine.connect() as conn:
        stored = list(conn.execute(select(f.events.c.route).where(
            f.events.c.batch_id.in_(report["qa_batch_ids"]))).scalars())
    assert len(stored) == 4
    assert set(stored) == {"/catalog/", "/items/{id}/"}
