import json,secrets
from fastapi.testclient import TestClient
from backend.fullstack import app

def register():
    c=TestClient(app);r=c.post('/api/register',json={'name':'Cache QA','email':secrets.token_hex(8)+'@example.test','password':'Cache-QA-Password123','workspace':'Cache QA'});assert r.status_code==200;return c

def upload(c):
    x={'event_uid':secrets.token_hex(8),'occurred_at':'2026-12-02T12:00:00Z','http_method':'GET','route_template':'/catalog/','status_code':200,'duration_ms':12,'session_ref':'cache-qa','schema_version':'1.0'}
    r=c.post('/api/ingest',files={'file':('qa.jsonl',json.dumps(x)+'\n','application/x-ndjson')});assert r.status_code==200;assert r.json()['accepted']==1;return r.json()['batch']

def test_aggregate_cache_revision_and_tenancy():
    a=register();b=register()
    for n in (1,2):
        bid=upload(a)
        for _ in range(2):
            assert a.get('/api/dashboard').json()['metrics']['importedEvents']==n
            assert a.get('/api/data-quality').json()['event_count']==n
            assert a.get('/api/traffic/windows').json()['total_events']==n
            assert b.get('/api/dashboard').json()['metrics']['importedEvents']==0
            assert b.get('/api/data-quality').json()['event_count']==0
            assert b.get('/api/traffic/windows',params={'batch_id':bid}).status_code==404
            assert b.get('/api/data-quality',params={'batch_id':bid}).status_code==404
