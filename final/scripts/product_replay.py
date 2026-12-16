"""Replay recorded privacy-safe fixture minutes at real wall-clock cadence.
Measure window CLOSE -> exact visible UTC window in React DOM, including upload.
No claim that rebased fixture timestamps represent newly observed real HTTP.
"""
import argparse,json,time,secrets
from collections import defaultdict
from datetime import datetime,timezone,timedelta
from pathlib import Path
import numpy as np
from scripts.week9_validate import client,register,upload,COOKIE
from backend.event_contract import valid_event
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/urun_testleri/replay'

def fixture_minutes(path,n):
    groups=defaultdict(list)
    with Path(path).open(encoding='utf-8-sig') as f:
        for line in f:
            try:r=json.loads(line)
            except ValueError:raise ValueError('Invalid fixture JSON')
            if not valid_event(r):raise ValueError('Fixture schema failure')
            dt=datetime.fromisoformat(r['occurred_at'].replace('Z','+00:00')).astimezone(timezone.utc)
            minute=dt.replace(second=0,microsecond=0)
            groups[minute].append((r,dt-minute))
            if len(groups)>n:break
    result=sorted(groups.items())[:n]
    if len(result)!=n:raise ValueError('Fixture has too few distinct recorded minutes')
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--fixture',default=str(ROOT/'datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'))
    p.add_argument('--minutes',type=int,default=20,choices=[2,20]);a=p.parse_args()
    from playwright.sync_api import sync_playwright,expect
    groups=fixture_minutes(a.fixture,a.minutes)
    OUT.mkdir(parents=True,exist_ok=True);dest=OUT/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+secrets.token_hex(3)+'.json')
    result={'status':'RUN_STARTED','passed':False,'required_minutes':20,'configured_minutes':a.minutes,'scope':'Wall-clock paced replay of recorded offline fixture minutes, UTC rebased; not new HTTP observations','samples':[]}
    def save():dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    save()
    base='http://127.0.0.1:8000'
    try:
        with client(base) as c:
            tag=register(c);jobs=c.get('/api/analysis-jobs');jobs.raise_for_status()
            if jobs.json()['enabled']:raise RuntimeError('Disable automatic worker for this isolated traffic visibility test')
            errors=[]
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True);ctx=browser.new_context()
                ctx.add_cookies([{'name':COOKIE,'value':c.cookies.get(COOKIE),'url':base,'httpOnly':True,'sameSite':'Lax'}])
                page=ctx.new_page();page.on('pageerror',lambda e:errors.append(type(e).__name__))
                page.goto(base+'/#/app/overview');page.locator('.connected-app').wait_for(timeout=30000)
                start=datetime.now(timezone.utc).replace(second=0,microsecond=0)+timedelta(minutes=1)
                print('Replay first UTC window:',start.isoformat(),flush=True)
                for i,(_,items) in enumerate(groups):
                    minute=start+timedelta(minutes=i);end=minute+timedelta(minutes=1)
                    target=end.timestamp();delay=target-time.time()
                    if delay>0:time.sleep(delay)
                    stamp=minute.isoformat(timespec='milliseconds').replace('+00:00','Z')
                    rows=[{**r,'event_uid':f'replay-{tag}-{i}-{j}',
                           'occurred_at':(minute+offset).isoformat().replace('+00:00','Z'),
                           'session_ref':('replay-'+tag+'-'+str(i)+'-'+str(j%8))} for j,(r,offset) in enumerate(items)]
                    sample={'minute_utc':stamp,'window_close_utc':end.isoformat(),'expected_requests':len(rows),'visible':False,'seconds':None}
                    try:
                        receipt=upload(c,rows)
                        if receipt['accepted']!=len(rows) or receipt['rejected']!=0:raise RuntimeError('Replay count mismatch')
                        node=page.locator('#live-window-status[data-minute-utc="'+stamp+'"]')
                        expect(node).to_have_attribute('data-requests',str(len(rows)),timeout=30000)
                        sample['visible']=True;sample['seconds']=round(time.time()-target,4)
                    except Exception as exc:sample['error_type']=type(exc).__name__
                    result['samples'].append(sample);save();print(json.dumps(sample),flush=True)
                browser.close()
            lat=[x['seconds'] for x in result['samples'] if x['visible']]
            result.update(status='COMPLETE',javascript_errors=errors,visible_windows=len(lat),p95_seconds=float(np.percentile(lat,95)) if lat else None)
            result['passed']=a.minutes==20 and len(lat)==20 and not errors and result['p95_seconds']<=15 and min(lat)>=0
    except KeyboardInterrupt:result['status']='INTERRUPTED'
    except Exception as exc:result.update(status='BLOCKED_OR_FAILED',error_type=type(exc).__name__)
    save();print(json.dumps(result,indent=2,ensure_ascii=False));print('Evidence:',dest)
    return 0 if result['passed'] or (a.minutes==2 and result['status']=='COMPLETE') else 2
if __name__=='__main__':raise SystemExit(main())
