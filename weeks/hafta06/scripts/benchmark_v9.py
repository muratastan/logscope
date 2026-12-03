"""Real loopback HTTP benchmark, isolated temporary SQLite, offline fixture.
Never targets a remote server. Default is 600 seconds with 20 clients.
Short pilot via --rounds. API observation delay is NOT browser-render latency.
"""
from __future__ import annotations
import argparse,asyncio,json,os,platform,secrets,socket,subprocess,sys,tempfile,time
from pathlib import Path
import httpx,numpy as np
ROOT=Path(__file__).resolve().parents[1]
ENDPOINTS=('/api/dashboard','/api/alarms','/api/traffic/windows','/api/data-quality','/api/health')

def percentile(values,p):return float(np.percentile(values,p)) if values else None
async def measure(base,cookies,seconds,rounds):
    out=[];start=time.monotonic()
    async def worker(index):
        async with httpx.AsyncClient(base_url=base,cookies=cookies,timeout=90,trust_env=False) as c:
            k=0
            while (k<rounds if rounds else time.monotonic()-start<seconds):
                path=ENDPOINTS[(index+k)%len(ENDPOINTS)];t=time.perf_counter();status=0
                try:r=await c.get(path);status=r.status_code
                except httpx.HTTPError:pass
                out.append({'client':index,'endpoint':path,'status':status,'ms':(time.perf_counter()-t)*1000});k+=1
                if not rounds:await asyncio.sleep(.5)
    await asyncio.gather(*(worker(i) for i in range(20)))
    return out,time.monotonic()-start

def run(args):
    data=ROOT/'datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'
    with tempfile.TemporaryDirectory(prefix='logscope_v9_') as tmp:
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        base=f'http://127.0.0.1:{port}';env=os.environ.copy();env.update({'LOGSCOPE_DATABASE_URL':'sqlite:///'+str(Path(tmp)/'test.sqlite3'),'LOGSCOPE_DEMO_MODE':'0','LOGSCOPE_DEMO_PASSWORD':secrets.token_hex(24),'LOGSCOPE_HTTPS':'0','OPENBLAS_NUM_THREADS':'1','OMP_NUM_THREADS':'1'})
        with open(Path(tmp)/'server.log','w') as log:
            server=subprocess.Popen([sys.executable,'-m','uvicorn','backend.fullstack:app','--host','127.0.0.1','--port',str(port),'--log-level','warning'],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
            try:
                with httpx.Client(base_url=base,timeout=180,trust_env=False) as c:
                    for _ in range(100):
                        if server.poll() is not None:raise RuntimeError('server failed: '+(Path(tmp)/'server.log').read_text()[-1000:])
                        try:
                            if c.get('/api/health',timeout=1).status_code==200:break
                        except httpx.HTTPError:pass
                        time.sleep(.2)
                    else:raise RuntimeError('server not ready')
                    r=c.post('/api/register',json={'name':'QA local','email':'qa@example.test','password':secrets.token_hex(16),'workspace':'QA isolated'});r.raise_for_status();cookies=dict(c.cookies)
                    t=time.perf_counter()
                    with data.open('rb') as f:r=c.post('/api/ingest',files={'file':(data.name,f,'application/x-ndjson')})
                    r.raise_for_status();upload=r.json();upload_ms=(time.perf_counter()-t)*1000
                    assert upload['accepted']==146435,upload
                    cold={}
                    for endpoint in ENDPOINTS:
                        t=time.perf_counter();r=c.get(endpoint);r.raise_for_status();cold[endpoint]=(time.perf_counter()-t)*1000
                    print('warmup complete',upload['accepted'],cold,flush=True)
                    rows,elapsed=asyncio.run(measure(base,cookies,args.seconds,args.rounds))
                    ok=[r['ms'] for r in rows if r['status']==200]
                    per={}
                    for endpoint in ENDPOINTS:
                        rr=[r for r in rows if r['endpoint']==endpoint];v=[r['ms'] for r in rr if r['status']==200];per[endpoint]={'requests':len(rr),'errors':len(rr)-len(v),'p50_ms':percentile(v,50),'p95_ms':percentile(v,95),'max_ms':max(v,default=None)}
                    # API-level observation of newly committed batch, separate from browser render.
                    # Perform 5 controlled inserts, poll immediately at most every 5 seconds.
                    delays=[]
                    for i in range(5):
                        event={'event_uid':'qa-'+secrets.token_hex(8),'occurred_at':'2026-12-02T12:00:00Z','http_method':'GET','route_template':'/catalog/','status_code':200,'duration_ms':20,'session_ref':'qa-local','schema_version':'1.0'}
                        r=c.post('/api/ingest',files={'file':('qa.jsonl',json.dumps(event)+'\n','application/x-ndjson')});r.raise_for_status();assert r.json()['accepted']==1;committed=time.perf_counter()
                        for _ in range(4):
                            res=c.get('/api/dashboard');res.raise_for_status()
                            if res.json()['metrics']['importedEvents']==upload['accepted']+i+1:delays.append((time.perf_counter()-committed)*1000);break
                            time.sleep(5)
                        else:raise RuntimeError('dashboard did not show committed data')
                    result={'scope':'Real loopback HTTP FastAPI/Uvicorn + temporary SQLite, 20 virtual clients in one QA workspace with shared authenticated session; offline simulation fixture; read endpoints only, prewarmed; not PostgreSQL/React/Locust or production','python':sys.version.split()[0],'platform':platform.platform(),'fixture_events':upload['accepted'],'upload_ms':upload_ms,'concurrency':20,'seconds':elapsed,'mode':'short fixed-round pilot' if args.rounds else 'timed benchmark','requests':len(rows),'errors':len(rows)-len(ok),'p95_ms':percentile(ok,95),'per_endpoint':per,'cold_first_request_ms':cold,'api_read_target_pass':len(ok)==len(rows) and all(v['p95_ms'] is not None and v['p95_ms']<800 for v in per.values()),'full_10min_1000_target_evaluated':not args.rounds and elapsed>=600 and len(rows)>=1000,'api_observation_ms':delays,'api_observation_p95_ms':percentile(delays,95),'browser_render_latency_verified':False,'postgres_verified':False,'locust_verified':False}
                    args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(result,indent=2),encoding='utf-8');import csv
                    with args.out.with_suffix('.requests.csv').open('w',newline='',encoding='utf-8') as f:w=csv.DictWriter(f,fieldnames=['client','endpoint','status','ms']);w.writeheader();w.writerows(rows)
                    print(json.dumps(result,indent=2),flush=True)
            finally:
                server.terminate()
                try:server.wait(timeout=10)
                except subprocess.TimeoutExpired:server.kill();server.wait()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--seconds',type=int,default=600);p.add_argument('--rounds',type=int,default=0);p.add_argument('--out',type=Path,default=ROOT/'reports/hafta06_v9/api_benchmark.json');a=p.parse_args();assert a.seconds>0 and a.rounds>=0;run(a)
