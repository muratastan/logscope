"""Measure actual BUILT React DOM update after a local API commit.
Needs npm build, playwright and Chromium. Refuses standalone HTML fallback.
Uses a fresh temp SQLite DB. No personal or production data.
"""
import argparse,json,os,secrets,socket,subprocess,sys,tempfile,time
from pathlib import Path
import numpy as np,httpx
ROOT=Path(__file__).resolve().parents[1]
def run(args):
    if not (ROOT/'frontend/dist/index.html').is_file():raise SystemExit('React build required: cd frontend; npm install; npm run build')
    from playwright.sync_api import sync_playwright,expect
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
        base=f'http://127.0.0.1:{port}';env=os.environ.copy();env.update({'LOGSCOPE_DATABASE_URL':'sqlite:///'+str(Path(tmp)/'panel.sqlite3'),'LOGSCOPE_DEMO_MODE':'0','LOGSCOPE_DEMO_PASSWORD':secrets.token_hex(24),'LOGSCOPE_ALLOWED_ORIGINS':base,'LOGSCOPE_HTTPS':'0'});server=subprocess.Popen([sys.executable,'-m','uvicorn','backend.fullstack:app','--host','127.0.0.1','--port',str(port),'--log-level','warning'],cwd=ROOT,env=env)
        try:
            for _ in range(100):
                if server.poll() is not None:raise RuntimeError('server exited')
                try:
                    if httpx.get(base+'/api/health',timeout=1,trust_env=False).status_code==200:break
                except httpx.HTTPError:pass
                time.sleep(.2)
            else:raise RuntimeError('server not ready')
            errors=[];lat=[]
            with sync_playwright() as p:
                kw={'headless':True};
                if args.chromium:kw['executable_path']=args.chromium
                browser=p.chromium.launch(**kw);ctx=browser.new_context();page=ctx.new_page();page.on('pageerror',lambda err:errors.append(str(err)))
                r=ctx.request.post(base+'/api/register',data={'name':'Panel QA','email':'panel@example.test','password':secrets.token_hex(16),'workspace':'Panel QA'});assert r.ok
                initial=0
                if args.full_fixture:
                    f=ROOT/'datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'
                    r=ctx.request.post(base+'/api/ingest',multipart={'file':{'name':f.name,'mimeType':'application/x-ndjson','buffer':f.read_bytes()}},timeout=180000)
                    assert r.ok;initial=r.json()['accepted'];assert initial==146435
                def formatted(n):return f'{n:,}'.replace(',','.')
                page.goto(base+'/#/app/overview');page.locator('.connected-app').wait_for(timeout=20000);kpi=page.locator('.kpi').filter(has_text='HTTP istek toplamı').locator('strong');expect(kpi).to_have_text(formatted(initial),timeout=20000)
                for i in range(args.samples):
                    e={'event_uid':'panel-'+secrets.token_hex(8),'occurred_at':'2026-12-02T12:00:00Z','http_method':'GET','route_template':'/catalog/','status_code':200,'duration_ms':20,'session_ref':'panel-qa','schema_version':'1.0'}
                    r=ctx.request.post(base+'/api/ingest',multipart={'file':{'name':'qa.jsonl','mimeType':'application/x-ndjson','buffer':(json.dumps(e)+'\n').encode()}});assert r.ok and r.json()['accepted']==1;stamp=time.perf_counter();expect(kpi).to_have_text(formatted(initial+i+1),timeout=20000);lat.append(time.perf_counter()-stamp)
                browser.close()
            out={'scope':'Actual local React DOM update, temporary SQLite; isolated synthetic probe; not 20 concurrent browser users','initial_fixture_events':initial,'samples':len(lat),'seconds':lat,'p95_seconds':float(np.percentile(lat,95)),'javascript_errors':errors,'passed':not errors and np.percentile(lat,95)<=15}
            args.out.parent.mkdir(parents=True,exist_ok=True);args.out.write_text(json.dumps(out,indent=2));print(json.dumps(out,indent=2))
        finally:
            server.terminate()
            try:server.wait(timeout=10)
            except subprocess.TimeoutExpired:server.kill();server.wait()
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--samples',type=int,default=10);p.add_argument('--chromium');p.add_argument('--full-fixture',action='store_true');p.add_argument('--out',type=Path,default=ROOT/'reports/hafta06_v9/panel_browser.json');a=p.parse_args();assert a.samples>0;run(a)
