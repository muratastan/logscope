"""Isolated worker queue and V11 API acceptance tests.

SQLite tests verify state transitions and authorization, not PostgreSQL locking.
The real PostgreSQL worker smoke is separate. Never use the product database.
"""
import hashlib
import json
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import joblib
import numpy
import pytest
import sklearn
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, insert, select

from backend import fullstack as f
from scripts import analysis_worker as worker


def utc_offset(minutes):
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


@pytest.fixture
def isolated_queue(monkeypatch):
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    try:
        f.metadata.create_all(engine)
        monkeypatch.setattr(f, "engine", engine)
        with engine.begin() as c:
            c.execute(insert(f.users).values(
                id=101, email="worker-qa@example.invalid",
                password_hash="not-used-in-this-test",
                display_name="Worker QA", role="analyst", created_at=f.now()))
            for wid in (201, 202):
                c.execute(insert(f.workspaces).values(
                    id=wid, name="Isolated QA", owner_user_id=101,
                    created_at=f.now()))
        yield engine
    finally:
        engine.dispose()


def add_membership(engine, role="analyst", workspace=201):
    with engine.begin() as c:
        c.execute(insert(f.memberships).values(
            user_id=101, workspace_id=workspace, role=role))


def enqueue(engine, jid=1, status="pending", attempts=0, lease=None,
            workspace=201):
    with engine.begin() as c:
        c.execute(insert(f.batches).values(
            id=jid, workspace_id=workspace, filename="qa.jsonl",
            accepted=60, rejected=0, created_at=f.now()))
        c.execute(insert(f.analysis_jobs).values(
            id=jid, workspace_id=workspace, user_id=101, batch_id=jid,
            model_variant="v11_live", status=status, attempts=attempts,
            created_at=f.now(), updated_at=f.now(), lease_until=lease))


def stored(engine, jid=1):
    with engine.connect() as c:
        return dict(c.execute(select(f.analysis_jobs).where(
            f.analysis_jobs.c.id == jid)).mappings().one())


def test_claim_order_retry_expiry_and_empty_queue(isolated_queue):
    db = isolated_queue
    enqueue(db, 1, "running", 3, utc_offset(-60))
    enqueue(db, 2, "running", 1, utc_offset(60))
    enqueue(db, 3, "running", 1, utc_offset(-60))
    enqueue(db, 4)
    enqueue(db, 5, "done", 1)
    first = worker.claim()
    assert first["id"] == 3 and first["attempts"] == 2
    assert stored(db, 1)["status"] == "failed"
    assert stored(db, 1)["error_code"] == "LEASE_EXHAUSTED"
    assert stored(db, 2)["attempts"] == 1
    assert stored(db, 3)["status"] == "running"
    assert stored(db, 3)["lease_until"] == first["lease_until"]
    assert datetime.fromisoformat(first["lease_until"]) > datetime.now(timezone.utc)
    second = worker.claim()
    assert second["id"] == 4 and second["attempts"] == 1
    assert stored(db, 4)["status"] == "running"
    assert stored(db, 5)["status"] == "done"
    assert worker.claim() is None


def test_finish_respects_lease_and_terminal_status(isolated_queue):
    db = isolated_queue
    expired = utc_offset(-60)
    enqueue(db, status="running", attempts=1, lease=expired)
    active = worker.claim()
    worker.finish({"id": 1, "lease_until": expired}, "done", analysis_id=777)
    assert stored(db)["status"] == "running"
    assert stored(db)["analysis_id"] is None
    worker.finish(active, "done", analysis_id=42)
    row = stored(db)
    assert row["status"] == "done" and row["analysis_id"] == 42
    assert row["lease_until"] is None and row["error_code"] is None
    worker.finish(active, "failed", error_code="STALE")
    assert stored(db)["status"] == "done"
    assert stored(db)["analysis_id"] == 42


@pytest.mark.parametrize("role", ["owner", "admin", "analyst"])
def test_execute_authorized_v11(isolated_queue, monkeypatch, role):
    db = isolated_queue
    add_membership(db, role)
    enqueue(db)
    score = Mock(return_value={"analysis_id": 123})
    monkeypatch.setattr(f, "trained_ingested_analysis", score)
    worker.execute(worker.claim())
    score.assert_called_once_with(
        batch_id=1, model_variant="v11_live",
        user={"id": 101, "email": "worker-qa@example.invalid",
              "display_name": "Worker QA", "role": "analyst",
              "workspace_id": 201, "workspace_role": role})
    row = stored(db)
    assert row["status"] == "done" and row["analysis_id"] == 123
    assert row["lease_until"] is None


@pytest.mark.parametrize("membership", ["absent", "reviewer", "other_workspace"])
def test_execute_denies_unauthorized_actor(isolated_queue, monkeypatch, membership):
    db = isolated_queue
    if membership == "reviewer":
        add_membership(db, "reviewer")
    elif membership == "other_workspace":
        add_membership(db, "owner", workspace=202)
    enqueue(db)
    score = Mock()
    monkeypatch.setattr(f, "trained_ingested_analysis", score)
    worker.execute(worker.claim())
    score.assert_not_called()
    row = stored(db)
    assert row["status"] == "failed"
    assert row["error_code"] == "ACTOR_NO_LONGER_AUTHORIZED"
    assert row["analysis_id"] is None


@pytest.mark.parametrize("previous_attempts,expected", [(0, "pending"), (1, "pending"), (2, "failed")])
def test_execute_retries_and_exhausts(isolated_queue, monkeypatch, previous_attempts, expected):
    db = isolated_queue
    add_membership(db)
    enqueue(db, attempts=previous_attempts)
    score = Mock(side_effect=RuntimeError("isolated QA failure"))
    monkeypatch.setattr(f, "trained_ingested_analysis", score)
    worker.execute(worker.claim())
    score.assert_called_once()
    row = stored(db)
    assert row["status"] == expected
    assert row["attempts"] == previous_attempts + 1
    assert row["error_code"] == "RuntimeError"
    assert row["lease_until"] is None


@pytest.mark.parametrize("dialect,enabled", [("sqlite", "1"), ("postgresql", "0")])
def test_main_requires_postgres_and_opt_in(monkeypatch, dialect, enabled):
    monkeypatch.setattr(f, "engine", SimpleNamespace(dialect=SimpleNamespace(name=dialect)))
    monkeypatch.setenv("LOGSCOPE_AUTO_ANALYZE", enabled)
    claim = Mock()
    monkeypatch.setattr(worker, "claim", claim)
    with pytest.raises(SystemExit, match="Worker requires PostgreSQL"):
        worker.main()
    claim.assert_not_called()


def test_main_loop_idle_work_and_error(monkeypatch, capsys):
    monkeypatch.setattr(f, "engine", SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    monkeypatch.setenv("LOGSCOPE_AUTO_ANALYZE", "1")
    job = {"id": 1}
    claim = Mock(side_effect=[None, job, RuntimeError("QA")])
    execute = Mock()
    sleep = Mock(side_effect=[None, None, KeyboardInterrupt()])
    monkeypatch.setattr(worker, "claim", claim)
    monkeypatch.setattr(worker, "execute", execute)
    # Replace the module reference, not the global time.sleep function.
    monkeypatch.setattr(worker, "time", SimpleNamespace(sleep=sleep))
    with pytest.raises(KeyboardInterrupt):
        worker.main()
    assert claim.call_count == 3 and sleep.call_count == 3
    execute.assert_called_once_with(job)
    assert "Worker loop error: RuntimeError" in capsys.readouterr().out


def test_v11_api_accepted_and_tampered(monkeypatch, tmp_path):
    # Real registry against a private fixture, not the trained product artifact.
    artifact = tmp_path / "models/hafta7_v11/research_week6.joblib"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"QA registry sentinel; never deserialized")
    report = tmp_path / "reports/hafta07_10/v11/acceptance.json"
    report.parent.mkdir(parents=True)
    payload = {
        "status": "PASS_CONTROLLED_HTTP",
        "data_gate": {"passed": True, "events_verified_in_jsonl": 120000,
                      "usable_windows": 1200, "seeds": list(range(5)),
                      "scenarios": list(range(8))},
        "test_metrics": {"tp": 80, "fp": 1, "fn": 20, "tn": 99},
        "v10_comparison": {"status": "COMPLETE"},
        "runtime": {"scikit_learn": sklearn.__version__,
                    "numpy": numpy.__version__, "joblib": joblib.__version__},
        "artifact_sha256": hashlib.sha256(artifact.read_bytes()).hexdigest(),
    }
    report.write_text(json.dumps(payload), encoding="utf-8")
    monkeypatch.setattr(f, "ROOT", tmp_path)
    with TestClient(f.app) as c:
        assert c.get("/api/research/v11").status_code == 401
        login = c.post("/api/login", json={
            "email": "demo@logscope.local", "password": os.environ["LOGSCOPE_DEMO_PASSWORD"]})
        assert login.status_code == 200
        result = c.get("/api/research/v11")
        assert result.status_code == 200
        assert result.json()["available"] is True
        assert result.json()["status"] == "PASS_CONTROLLED_HTTP"
        assert result.json()["test_metrics"] == payload["test_metrics"]
        artifact.write_bytes(b"changed")
        rejected = c.get("/api/research/v11")
        assert rejected.status_code == 200
        assert rejected.json()["available"] is False
