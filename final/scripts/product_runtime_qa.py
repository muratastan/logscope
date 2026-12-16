"""Real loopback PostgreSQL resumable import and concurrent retry QA.
Creates isolated QA workspace, never changes existing user workspace.
"""
import hashlib,json,secrets
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from pathlib import Path
import httpx
from scripts.week9_validate import client,register,event,COOKIE
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/urun_testleri/runtime'
BASE='http://127.0.0.1:8000'
def post_part(c,u,i,raw):
    r=c.post(f'/api/resumable/{u}/chunks/{i}',files={'file':('part.jsonl',raw,'application/x-ndjson')},headers={'X-Chunk-SHA256':hashlib.sha256(raw).hexdigest()});return r

def start(c,parts):
    raw=b''.join(parts);r=c.post('/api/resumable/start',json={'filename':'qa-resume.jsonl','source_sha256_claim':hashlib.sha256(raw).hexdigest(),'total_chunks':len(parts),'total_bytes':len(raw),'total_lines':sum(x.count(b'\n') for x in parts)});r.raise_for_status();return r.json()

def main():
    OUT.mkdir(parents=True,exist_ok=True);target=OUT/'qa.json';d={'passed':False,'status':'STARTED','storage':'postgresql'};target.write_text(json.dumps(d))
    try:
        with client(BASE) as c:
            tag=register(c);jobs=c.get('/api/analysis-jobs');jobs.raise_for_status()
            if jobs.json()['enabled']:raise RuntimeError('Disable automatic worker for isolated concurrency test')
            day=datetime.now(timezone.utc).replace(hour=12,minute=0,second=0,microsecond=0)-timedelta(days=2)
            row=event('resume-'+tag+'-1',day);second=event('resume-'+tag+'-2',day+timedelta(days=1),route_template='/search/')
            enc=lambda x:(json.dumps(x)+'\n').encode()
            parts=[enc(row)+b'not-json\n'+enc({**row,'event_uid':'private-'+tag,'raw_ip':'192.0.2.1'}),enc(row)+enc(second)]
            u=start(c,parts);uid=u['upload_id'];bid=u['batch_id'];token=c.cookies.get(COOKIE)
            def retry(_):
                with httpx.Client(base_url=BASE,cookies={COOKIE:token},trust_env=False,timeout=60) as x:
                    r=post_part(x,uid,0,parts[0]);r.raise_for_status();return r.json()['accepted']
            with ThreadPoolExecutor(max_workers=4) as pool:assert list(pool.map(retry,range(4)))==[1]*4
            assert start(c,parts)['received_chunks']==[0]
            assert c.post(f'/api/resumable/{uid}/finalize').status_code==409
            assert c.post('/api/ingested/analyze').status_code==409
            with client(BASE) as other:
                register(other);assert other.get(f'/api/resumable/{uid}').status_code==404
            r=post_part(c,uid,1,parts[1]);r.raise_for_status();assert r.json()['accepted']==2 and r.json()['rejected']==3
            r=c.post(f'/api/resumable/{uid}/finalize');r.raise_for_status();assert r.json()['status']=='complete'
            r=c.post(f'/api/resumable/{uid}/finalize');r.raise_for_status();assert r.json()['accepted']==2
            t=c.get('/api/traffic/windows',params={'batch_id':bid,'route':'/search/','date_from':(day+timedelta(days=1)).date().isoformat(),'date_to':(day+timedelta(days=1)).date().isoformat()});t.raise_for_status();assert t.json()['total_events']==1 and t.json()['points'][0]['requests']==1
            q=c.get('/api/dashboard');q.raise_for_status();assert q.json()['metrics']['importedEvents']==2
            d.update(passed=True,status='PASS',accepted=2,rejected=3,concurrent_retries=4,duplicate_receipt=True,incomplete_finalize_blocked=True,private_rejected=True,workspace_isolation=True,date_and_route_filter=True)
    except Exception as e:d.update(status='FAILED_OR_BLOCKED',error_type=type(e).__name__)
    target.write_text(json.dumps(d,indent=2),encoding='utf-8');print(json.dumps(d,indent=2));return 0 if d['passed'] else 2
if __name__=='__main__':raise SystemExit(main())
