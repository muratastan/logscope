"""Measured localhost-only load, stress, spike and soak runs; no synthetic results.
One QA workspace per run, no existing user data modification or deletion.
"""
from __future__ import annotations
import argparse,csv,json,os,platform,secrets,subprocess,sys,time,threading
from pathlib import Path
from datetime import datetime,timezone
from urllib.parse import urlparse
import numpy as np
from scripts.week9_validate import client,register,fixture,COOKIE
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/urun_testleri/performance'

def profiles(kind,quick=False,max_users=80,soak_minutes=60):
    def s(name,users,seconds,rate=5):return dict(name=name,users=users,seconds=seconds,spawn_rate=rate)
    p={
      'smoke':[s('smoke',1,30,1)],
      'load':[s('warmup',20,15),s('steady20',20,615)],
      'stress':[s('ramp'+str(n),n,15,10) for n in []],
      'spike':[s('baseline5',5,90),s('spike',min(50,max_users),60,50),s('recover5',5,120,50)],
      'soak':[s('warmup',20,15),s('soak20',20,60*soak_minutes)]}
    levels=[n for n in (20,40,60,80) if n<=max_users]
    if max_users not in levels:levels.append(max_users)
    p['stress']=[]
    for n in levels:p['stress'] += [s('ramp'+str(n),n,15,10),s('steady'+str(n),n,120,10)]
    p['stress'].append(s('recover5',5,120,50))
    plan=p[kind]
    if quick:
        plan=[{**v,'seconds':min(v['seconds'],12)} for v in plan]
    return plan

def read_csv(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))

def longest_span(samples,target):
    best=0.;start=None;prev=None
    for r in sorted(samples,key=lambda x:float(x['elapsed_s'])):
        t=float(r['elapsed_s'])
        if int(r['active_users'])!=target or (prev is not None and t-prev>5):start=None
        if int(r['active_users'])==target:
            if start is None:start=t
            best=max(best,t-start)
        prev=t
    return best

def stage_metrics(rows,user_samples,plan):
    output=[]
    for s in plan:
        name=s['name'];selected=[r for r in rows if r['stage']==name and int(r['active_users'])==s['users']]
        samples=[r for r in user_samples if r['stage']==name]
        span=longest_span(samples,s['users']);n=len(selected)
        lat=[float(r['latency_ms']) for r in selected]
        fails=sum(int(r['failed']) for r in selected)
        # Use elapsed configured/observed full-user interval rather than summing latency.
        metric={'stage':name,'target_users':s['users'],'configured_seconds':s['seconds'],
            'observed_full_users_span_s':round(span,3),'requests':n,'failures':fails,
            'error_rate_pct':round(100*fails/n,4) if n else None,
            'throughput_rps_approx':round(n/span,3) if span>0 else None}
        metric.update({f'p{p}_ms':round(float(np.percentile(lat,p)),3) if lat else None for p in (50,95,99)})
        output.append(metric)
    return output

def monitor(stop,path):
    # Host CPU/RAM, plus Docker service counters when present. Not process-specific CPU.
    try:import psutil
    except ImportError:psutil=None
    try:
        r=subprocess.run(['docker','compose','-f','docker-compose.hafta8.yml','ps','-q','api','postgres','worker'],cwd=ROOT,capture_output=True,text=True,timeout=10)
        ids=r.stdout.split() if r.returncode==0 else []
    except (OSError,subprocess.TimeoutExpired):ids=[]
    with path.open('w',encoding='utf-8') as f:
        if psutil:psutil.cpu_percent(interval=None)
        while not stop.is_set():
            row={'utc':datetime.now(timezone.utc).isoformat(),'host_cpu_pct':psutil.cpu_percent(interval=None) if psutil else None,
                 'host_ram_pct':psutil.virtual_memory().percent if psutil else None,'docker_services':[]}
            if ids:
                try:
                    p=subprocess.run(['docker','stats','--no-stream','--format','{{json .}}',*ids],capture_output=True,text=True,timeout=12)
                    if p.returncode==0:
                        for line in p.stdout.splitlines():
                            d=json.loads(line);row['docker_services'].append({k:d.get(k) for k in ('Name','CPUPerc','MemUsage','MemPerc','PIDs')})
                except (OSError,ValueError,subprocess.TimeoutExpired):pass
            f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush()
            stop.wait(10)

def recovery(c):
    results=[]
    for _ in range(5):
        t=time.perf_counter()
        try:r=c.get('/api/dashboard',timeout=10);status=r.status_code
        except Exception:status=0
        results.append({'status':status,'ms':round((time.perf_counter()-t)*1000,3)});time.sleep(1)
    return {'probes':results,'healthy':all(r['status']==200 for r in results),'p95_ms':float(np.percentile([r['ms'] for r in results],95))}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('profile',choices=['smoke','load','stress','spike','soak','all'])
    p.add_argument('--base',default='http://127.0.0.1:8000');p.add_argument('--fixture',default=str(ROOT/'datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'))
    p.add_argument('--max-users',type=int,default=80);p.add_argument('--soak-minutes',type=int,default=60);p.add_argument('--quick',action='store_true')
    a=p.parse_args();u=urlparse(a.base)
    if u.scheme!='http' or u.hostname not in ('localhost','127.0.0.1','::1') or u.username or u.path not in ('','/') or u.query or u.fragment:raise SystemExit('Only local authorized loopback API')
    if not 20<=a.max_users<=80 or not 10<=a.soak_minutes<=120:raise SystemExit('Max users 20..80; soak 10..120 minutes')
    run=OUT/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+secrets.token_hex(3));run.mkdir(parents=True)
    kinds=['smoke','load','stress','spike','soak'] if a.profile=='all' else [a.profile]
    summary={'status':'RUN_STARTED','scope':'PostgreSQL; same dedicated QA workspace, authenticated read-only virtual clients share QA session; fixture is not model evaluation','quick':a.quick,'profiles':[],'platform':platform.platform()}
    def save():
        (run/'suite.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    save()
    try:
        with client(a.base.rstrip('/')) as c:
            register(c)
            jobs=c.get('/api/analysis-jobs');jobs.raise_for_status()
            if jobs.json()['enabled']:raise RuntimeError('Disable automatic worker during isolated read performance benchmark')
            n=fixture(c,a.fixture);summary['fixture_events']=n
            if n<120000 and not a.quick:raise RuntimeError('Full volume test requires 120k+ fixture events')
            before=c.get('/api/dashboard');before.raise_for_status();assert before.json()['metrics']['importedEvents']==n
            for kind in kinds:
                folder=run/kind;folder.mkdir();plan=profiles(kind,a.quick,a.max_users,a.soak_minutes)
                (folder/'plan.json').write_text(json.dumps(plan,indent=2))
                env=os.environ.copy();env.update(LOGSCOPE_QA_COOKIE=c.cookies.get(COOKIE),LOGSCOPE_QA_PLAN=json.dumps(plan),LOGSCOPE_QA_OUT=str(folder))
                stop=threading.Event();thread=threading.Thread(target=monitor,args=(stop,folder/'resources.jsonl'),daemon=True);thread.start()
                command=[sys.executable,'-m','locust','-f',str(ROOT/'scripts/product_loadshape.py'),'--host',a.base.rstrip('/'),'--headless','--csv',str(folder/'locust'),'--csv-full-history','--only-summary']
                try:proc=subprocess.run(command,cwd=ROOT,env=env,timeout=sum(v['seconds'] for v in plan)+120,check=False)
                finally:stop.set();thread.join(timeout=20)
                rows=read_csv(folder/'requests.csv');samples=read_csv(folder/'users.csv');end=json.loads((folder/'run_end.json').read_text())
                stats=stage_metrics(rows,samples,plan);rec=recovery(c)
                after=c.get('/api/dashboard');after.raise_for_status();unchanged=after.json()['metrics']['importedEvents']==n
                gate=next((x for x in stats if x['stage']=='steady20'),None)
                passed=bool(kind=='load' and not a.quick and gate and n>=120000 and gate['observed_full_users_span_s']>=600 and gate['requests']>=1000 and gate['failures']==0 and gate['p95_ms'] is not None and gate['p95_ms']<800 and not end['safety_stop'] and proc.returncode==0 and unchanged)
                entry={'profile':kind,'stage_metrics':stats,'end':end,'exit_code':proc.returncode,'recovery':rec,'data_integrity_unchanged':unchanged,'formal_load_gate_passed':passed,
                       'status':('PASS_LOAD' if passed else 'QUICK_ONLY' if a.quick else 'MEASURED' if kind!='load' else 'LOAD_TARGET_NOT_MET')}
                summary['profiles'].append(entry);save()
                print(json.dumps(entry,ensure_ascii=False,indent=2),flush=True)
                if not rec['healthy'] or end['safety_stop']:
                    summary['status']='STOPPED_FOR_SAFETY';save();return 2
        summary['status']='COMPLETE';save();return 0 if (a.quick or 'load' not in kinds or any(r['formal_load_gate_passed'] for r in summary['profiles'])) else 2
    except KeyboardInterrupt:summary['status']='INTERRUPTED';save();return 130
    except Exception as e:
        summary.update(status='BLOCKED_OR_FAILED',error_type=type(e).__name__);save();print(type(e).__name__);return 2
    finally:print('Evidence directory:',run)
if __name__=='__main__':raise SystemExit(main())
