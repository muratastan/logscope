"""Synthetic QA tests for durable chunk semantics; isolated SQLite unless explicitly changed.
PostgreSQL acceptance must still be run with real service.
"""
import hashlib,json,secrets
from concurrent.futures import ThreadPoolExecutor
from fastapi.testclient import TestClient
from backend import fullstack as f
from sqlalchemy import select,func


def new_client():
    c=TestClient(f.app);tag=secrets.token_hex(6)
    r=c.post('/api/register',json={'name':'Product QA','email':f'pqa-{tag}@example.test','password':secrets.token_hex(12),'workspace':'QA '+tag})
    assert r.status_code==200
    return c,tag

def line(tag,n,day='2026-12-03',**kw):
    e={'event_uid':f'pqa-{tag}-{n}','occurred_at':day+'T12:00:00Z','http_method':'GET','route_template':'/catalog/','status_code':200,'duration_ms':25,'session_ref':'qa-session','schema_version':'1.0'}
    return (json.dumps(e|kw)+'\n').encode()

def begin(c,parts):
    raw=b''.join(parts)
    r=c.post('/api/resumable/start',json={'filename':'qa.jsonl','source_sha256_claim':hashlib.sha256(raw).hexdigest(),'total_chunks':len(parts),'total_bytes':len(raw),'total_lines':sum(x.count(b'\n') for x in parts)})
    assert r.status_code==200,r.text;return r.json()

def send(c,uid,index,raw,digest=None):
    return c.post(f'/api/resumable/{uid}/chunks/{index}',files={'file':('part.jsonl',raw,'application/x-ndjson')},headers={'X-Chunk-SHA256':digest or hashlib.sha256(raw).hexdigest()})

def test_resume_receipts_cross_workspace_and_completed_date_filter():
    with new_client()[0] as c:
        tag=secrets.token_hex(6)
        first=line(tag,1)+line(tag,2,raw_ip='192.0.2.1')+b'not-json\n'
        second=line(tag,1)+line(tag,3,'2026-12-04')
        a=begin(c,[first,second]);uid=a['upload_id'];bid=a['batch_id']
        assert send(c,uid,0,first).json()['accepted']==1
        # Simulate commit followed by lost client response; a repeated start and chunk must be idempotent.
        assert begin(c,[first,second])['received_chunks']==[0]
        assert send(c,uid,0,first).json()['accepted']==1
        assert send(c,uid,0,line(tag,8)).status_code==409
        assert c.post(f'/api/resumable/{uid}/finalize').status_code==409
        assert c.post('/api/ingested/analyze').status_code==409
        with new_client()[0] as other:
            assert other.get('/api/resumable/'+uid).status_code==404
            assert send(other,uid,1,second).status_code==404
        assert send(c,uid,1,second,digest='0'*64).status_code==422
        result=send(c,uid,1,second).json();assert result['accepted']==2 and result['rejected']==3
        done=c.post(f'/api/resumable/{uid}/finalize').json();assert done['status']=='complete' and done['accepted']==2
        assert c.post(f'/api/resumable/{uid}/finalize').json()['batch_id']==bid
        assert begin(c,[first,second])['status']=='complete'
        with f.engine.connect() as conn:
            rows=list(conn.execute(select(f.events).where(f.events.c.batch_id==bid)).mappings())
            assert len(rows)==2 and all(len(r['uid'])==64 and len(r['session_ref'])==64 for r in rows)
        r=c.get(f'/api/traffic/windows?batch_id={bid}&date_from=2026-12-04&date_to=2026-12-04')
        assert r.status_code==200,r.text;assert r.json()['total_events']==1
        assert c.get('/api/traffic/windows?date_from=2026-12-04&date_to=2026-12-03').status_code==422
        assert c.get('/api/traffic/windows?date_from=bad-date').status_code==422
        assert c.get('/api/resumable/uploads').json()['uploads'][0]['status']=='complete'


def test_concurrent_same_chunk_is_idempotent():
    c,tag=new_client()
    try:
        raw=line(tag,0)+line(tag,1);u=begin(c,[raw]);uid=u['upload_id']
        cookie=c.cookies.get(f.COOKIE)
        def work(_):
            with TestClient(f.app) as other:
                other.cookies.set(f.COOKIE,cookie)
                r=send(other,uid,0,raw);assert r.status_code==200,r.text;return r.json()['accepted']
        with ThreadPoolExecutor(max_workers=4) as pool:assert list(pool.map(work,range(4)))==[2]*4
        done=c.post(f'/api/resumable/{uid}/finalize').json();assert done['accepted']==2 and done['rejected']==0
        with f.engine.connect() as conn:assert conn.execute(select(func.count()).select_from(f.events).where(f.events.c.batch_id==u['batch_id'])).scalar_one()==2
    finally:c.close()


def test_upload_limits_and_unauthenticated():
    with TestClient(f.app) as anon:assert anon.get('/api/resumable/uploads').status_code==401
    c,tag=new_client()
    try:
        raw=line(tag,1);uid=begin(c,[raw])['upload_id']
        assert send(c,uid,0,b'\xff\n').status_code==400
        assert send(c,uid,0,b'x'*(2*1024*1024+1)).status_code==413
        assert send(c,uid,3,raw).status_code==422
        assert c.post('/api/resumable/start',json={'filename':'bad.txt','source_sha256_claim':'0'*64,'total_chunks':1,'total_bytes':1,'total_lines':1}).status_code==400
        assert c.post('/api/resumable/start',json={'filename':'x.jsonl','source_sha256_claim':'0'*64,'total_chunks':1,'total_bytes':1,'total_lines':160001}).status_code==422
        assert c.post('/api/resumable/start',json={'filename':'x.jsonl','source_sha256_claim':'0'*64,'total_chunks':1,'total_bytes':50*1024*1024+1,'total_lines':1}).status_code==422
    finally:c.close()
