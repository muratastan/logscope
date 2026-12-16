"""Actual PostgreSQL/HTTP, Locust, browser, privacy and MVP checks.
Creates QA workspaces only; never deletes or resets an existing workspace.
"""
from __future__ import annotations
import argparse,csv,json,os,secrets,subprocess,sys,time
from datetime import datetime,timezone,timedelta
from pathlib import Path
from urllib.parse import urlparse
import httpx,numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/hafta07_10'
COOKIE='logscope_mvp_session'

def write(name,value):
    OUT.mkdir(parents=True,exist_ok=True)
    p=OUT/name;t=p.with_suffix('.tmp')
    t.write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf-8');t.replace(p)
    print(json.dumps(value,indent=2,ensure_ascii=False),flush=True)

def _checked_client(base):
    c=httpx.Client(base_url=base,timeout=180,trust_env=False)
    try:
        r=c.get('/api/health');r.raise_for_status()
        if r.json().get('storage')!='postgresql':
            raise RuntimeError('This gate requires the PostgreSQL instance')
        return c
    except Exception:
        c.close();raise


from contextlib import contextmanager, closing

@contextmanager
def client(base):
    with closing(_checked_client(base)) as c:
        yield c

def register(c):
    tag=secrets.token_hex(8)
    r=c.post('/api/register',json={'name':'Local QA','email':f'qa-{tag}@example.test',
                'password':secrets.token_hex(24),'workspace':'QA isolated '+tag})
    r.raise_for_status()
    if not c.cookies.get(COOKIE):raise RuntimeError('QA session missing')
    return tag

def event(uid,stamp,**kw):
    return dict(event_uid=uid,occurred_at=stamp.isoformat().replace('+00:00','Z'),
         http_method='GET',route_template='/catalog/',status_code=200,
         duration_ms=25,session_ref='qa-session',schema_version='1.0')|kw

def upload(c,rows):
    raw=''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows).encode()
    r=c.post('/api/ingest',files={'file':('qa.jsonl',raw,'application/x-ndjson')})
    r.raise_for_status();return r.json()

def fixture(c,path):
    path=Path(path)
    with path.open('rb') as f:
        r=c.post('/api/ingest',files={'file':(path.name,f,'application/x-ndjson')})
    r.raise_for_status();d=r.json()
    if d['accepted']<=0 or d['rejected']!=0:raise RuntimeError('QA fixture rejected')
    return int(d['accepted'])

def mvp(base,variant):
    with client(base) as c:
        tag=register(c)
        stamp=datetime.now(timezone.utc).replace(second=0,microsecond=0)-timedelta(minutes=5)
        rows=[event(f'qa-{tag}-{i}-{j}',stamp+timedelta(minutes=i,seconds=j),
                   route_template='/testing/error/' if i==2 else '/catalog/',
                   status_code=503 if i==2 else 200,duration_ms=800 if i==2 else 20)
              for i in range(4) for j in range(30)]
        u=upload(c,rows);assert u['accepted']==120 and u['rejected']==0
        endpoint=f"/api/ingested/analyze-trained?batch_id={u['batch']}&model_variant={variant}"
        r=c.post(endpoint);r.raise_for_status();first=r.json()
        r=c.post(endpoint);r.raise_for_status();second=r.json()
        l=c.get('/api/ingested/latest-trained');l.raise_for_status()
        result=first['result'];alarms=result['alarms']
        assert result['data']['events']==120 and result['data']['minutes']==4
        assert second['new_alarms']==0
        assert l.json()['ready'] and not l.json()['stale']
        persisted=c.get('/api/alarms');persisted.raise_for_status()
        details=[any(a['input_sha256'] in str(r.get('evidence','')) for r in persisted.json()['alarms'])
                 and bool(a.get('reason')) for a in alarms]
        csv_ok=c.get('/api/export/trained.csv').status_code==200
        passed=bool(alarms) and all(details) and csv_ok
        write('week7_mvp.json',{'passed':passed,'scope':'PostgreSQL API, synthetic surprise probe; not model accuracy',
              'model_variant':variant,'model_origin':result['model_origin'],'events':120,'minutes':4,
              'alarms':len(alarms),'persisted_and_explained':bool(alarms) and all(details),'idempotent':True,
              'csv_export':csv_ok,'note':'No actual attacks asserted; existing workspace not modified.'})
        return passed

def load(base,fixture_path,seconds):
    with client(base) as c:
        register(c);n=fixture(c,fixture_path)
        env=os.environ.copy();env['LOGSCOPE_QA_COOKIE']=c.cookies.get(COOKIE)
        prefix=OUT/'week9_api'
        for suffix in ('_stats.csv','_stats_history.csv','_failures.csv','_exceptions.csv'):
            prefix.with_name(prefix.name+suffix).unlink(missing_ok=True)
        cmd=[sys.executable,'-m','locust','-f',str(ROOT/'scripts/week9_locustfile.py'),
             '--host',base,'--headless','-u','20','-r','5','-t',f'{seconds}s',
             '--stop-timeout','5','--csv',str(prefix),'--csv-full-history','--only-summary']
        t=time.monotonic()
        proc=subprocess.run(cmd,cwd=ROOT,env=env,check=False,timeout=seconds+180)
        elapsed=time.monotonic()-t
        with prefix.with_name(prefix.name+'_stats.csv').open(encoding='utf-8-sig',newline='') as f:
            agg=next(r for r in csv.DictReader(f) if r['Name']=='Aggregated')
        with prefix.with_name(prefix.name+'_stats_history.csv').open(encoding='utf-8-sig',newline='') as f:
            history=list(csv.DictReader(f))
        counts={float(r['Timestamp']):int(r['User Count']) for r in history}
        longest=0;start=None;previous=None
        for at,count in sorted(counts.items()):
            if count!=20 or (previous is not None and at-previous>5):start=None
            if count==20:
                if start is None:start=at
                longest=max(longest,at-start)
            previous=at
        requests=int(agg['Request Count']);failures=int(agg['Failure Count']);p95=float(agg['95%'])
        passed=proc.returncode==0 and n>=120000 and longest>=600 and requests>0 and failures==0 and p95<800
        write('week9_api.json',{'passed':passed,'storage':'postgresql','tool':'Locust',
              'fixture_events':n,'fixture_type':'performance fixture; not model validation',
              'configured_users':20,'observed_20_users_span_seconds':longest,
              'wall_elapsed_seconds':elapsed,'request_count':requests,'failure_count':failures,
              'p95_ms':p95,'returncode':proc.returncode,
              'note':'Local development instance; retained original CSV evidence.'})
        return passed

def panel(base,fixture_path,samples):
    from playwright.sync_api import sync_playwright,expect
    with client(base) as c:
        tag=register(c);n=fixture(c,fixture_path);token=c.cookies.get(COOKIE)
        errors=[];durations=[]
        with sync_playwright() as p:
            b=p.chromium.launch(headless=True)
            context=b.new_context()
            context.add_cookies([{'name':COOKIE,'value':token,'url':base,'httpOnly':True,'sameSite':'Lax'}])
            page=context.new_page()
            page.on('pageerror',lambda e:errors.append(type(e).__name__))
            page.goto(base+'/#/app/overview')
            page.locator('.connected-app').wait_for(timeout=30000)
            kpi=page.locator('.kpi').filter(has_text='HTTP istek toplamı').locator('strong')
            fmt=lambda v:f'{v:,}'.replace(',','.')
            expect(kpi).to_have_text(fmt(n),timeout=30000)
            for i in range(samples):
                a=upload(c,[event(f'panel-{tag}-{i}',datetime.now(timezone.utc))])
                assert a['accepted']==1
                start=time.perf_counter()
                expect(kpi).to_have_text(fmt(n+i+1),timeout=30000)
                durations.append(time.perf_counter()-start)
            b.close()
        p95=float(np.percentile(durations,95))
        passed=samples>=10 and n>=120000 and p95<=15 and not errors
        write('week9_panel.json',{'passed':passed,'storage':'postgresql','fixture_events':n,
              'samples':samples,'seconds':durations,'p95_seconds':p95,'javascript_errors':errors,
              'scope':'Actual built React browser DOM after committed upload; sequential, separate from API load.'})
        return passed

def privacy(base):
    with client(base) as a,client(base) as b:
        tag=register(a);register(b)
        with client(base) as anon:unauth=anon.get('/api/alarms').status_code==401
        row=event('privacy-'+tag,datetime.now(timezone.utc))
        one=upload(a,[row]);dup=upload(a,[row]);other=upload(b,[row])
        invalid=upload(a,[{**row,'event_uid':'invalid-'+tag,'raw_ip':'192.0.2.1'}])
        cross=b.post(f"/api/ingested/analyze-trained?batch_id={one['batch']}")
        origin=a.post('/api/ingested/analyze',headers={'Origin':'https://untrusted.example'})
        checks={'unauthenticated_denied':unauth,'initial_accepted':one['accepted']==1,
                'duplicate_rejected':dup['accepted']==0 and dup['rejected']==1,
                'cross_workspace_same_source_uid':other['accepted']==1,
                'private_field_rejected':invalid['accepted']==0 and invalid['rejected']==1,
                'cross_workspace_batch_denied':cross.status_code==404,
                'foreign_origin_denied':origin.status_code==403}
        write('week9_privacy.json',{'passed':all(checks.values()),'checks':checks,
              'scope':'Selected runtime authentication, workspace isolation and privacy tests; not a full OWASP audit.'})
        return all(checks.values())

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=['mvp','load','panel','privacy'])
    p.add_argument('--base',default='http://127.0.0.1:8000')
    p.add_argument('--fixture',default=str(ROOT/'datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'))
    p.add_argument('--seconds',type=int,default=615)
    p.add_argument('--samples',type=int,default=10)
    p.add_argument('--variant',choices=['reference','pilot_threshold','v11_live'],default='reference')
    a=p.parse_args();u=urlparse(a.base)
    if u.scheme!='http' or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.path not in ('','/') or u.query or u.fragment:
        raise SystemExit('Loopback HTTP origin only')
    if a.seconds<1 or a.samples<1:raise SystemExit('Positive duration/sample count required')
    a.base=a.base.rstrip('/')
    OUT.mkdir(parents=True,exist_ok=True)
    names={'mvp':'week7_mvp.json','load':'week9_api.json','panel':'week9_panel.json','privacy':'week9_privacy.json'}
    write(names[a.phase],{'passed':False,'status':'RUN_STARTED_NOT_VERIFIED'})
    try:
        ok={'mvp':lambda:mvp(a.base,a.variant),'load':lambda:load(a.base,a.fixture,a.seconds),
            'panel':lambda:panel(a.base,a.fixture,a.samples),'privacy':lambda:privacy(a.base)}[a.phase]()
    except Exception as e:
        write(names[a.phase],{'passed':False,'status':'BLOCKED_OR_FAILED','error_type':type(e).__name__})
        return 2
    return 0 if ok else 2

if __name__=='__main__':raise SystemExit(main())
