"""Isolated SQLite API contract smoke. Does NOT certify PostgreSQL worker execution."""
import os
from fastapi.testclient import TestClient
from backend.fullstack import app

def test_v11_requires_acceptance_and_authentication(monkeypatch):
    monkeypatch.setattr('backend.v11_registry.accepted_artifact', lambda root: None)
    with TestClient(app) as c:
        assert c.get('/api/research/v11').status_code==401
        assert c.get('/api/analysis-jobs').status_code==401
        r=c.post('/api/login',json={'email':'demo@logscope.local','password':os.environ['LOGSCOPE_DEMO_PASSWORD']})
        assert r.status_code==200
        r=c.get('/api/research/v11');assert r.status_code==200 and not r.json()['available']
        r=c.get('/api/analysis-jobs');assert r.status_code==200 and not r.json()['enabled']
        r=c.post('/api/ingested/analyze-trained?model_variant=v11_live')
        assert r.status_code==503
