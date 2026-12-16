"""Resumable real HTTP Locust matrix against localhost Django only.

Eight named classes x five independent seeds. Each trial captures a distinct
JSONL segment, while scenario labels live in a separate CSV manifest.

Recommended >=34 minutes per case for >=1200 unambiguous one-minute windows;
this is a LONG controlled 40-run workload and must only target loopback.
Run it over multiple sessions with --resume, after starting Django.
"""
from __future__ import annotations
import argparse
import csv
import json
import hashlib
import uuid
import os
import random
from pathlib import Path
import subprocess
import sys
import time
from urllib.parse import urlparse
from urllib.request import urlopen
from urllib.error import HTTPError
from collections import Counter
from backend.event_contract import valid_event

SCENARIOS={
    'normal_steady':'NormalSteady',
    'normal_hourly_rise':'NormalHourlyRise',
    'normal_campaign':'NormalCampaign',
    'normal_route_mix':'NormalRouteMix',
    'anomaly_5xx':'Anomaly5xx',
    'anomaly_latency':'AnomalyLatency',
    'anomaly_login_fail':'AnomalyLoginFail',
    'anomaly_rare_route':'AnomalyRareRoute',
}


def loopback(host):
    p=urlparse(host)
    if p.hostname not in ('localhost','127.0.0.1','::1') or p.scheme!='http':
        raise ValueError('Load tests are permitted only against localhost HTTP Django')
    return p


def write_manifest(out,records):
    if not records:
        return
    fieldnames=list(dict.fromkeys(k for rec in records for k in rec))
    manifest=out/'locust_runs_manifest.csv'
    temp=out/'locust_runs_manifest.csv.tmp'
    with temp.open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=fieldnames);w.writeheader();w.writerows(records)
    temp.replace(manifest)
    (out/'locust_runs_manifest.json').write_text(json.dumps(records,ensure_ascii=False,indent=2),encoding='utf-8')


def validate_case(path,code,strict_schema=False):
    """Reject weak/inactive anomaly scenarios; check actual Django HTTP codes."""
    statuses=Counter();routes=Counter();durations=[]
    for line in Path(path).open(encoding='utf-8'):
        if not line.strip():continue
        try:event=json.loads(line)
        except json.JSONDecodeError as exc:raise ValueError(f'Invalid capture JSON: {path}') from exc
        if strict_schema:
            item=valid_event(event)
            if item is None:
                raise ValueError(f'Invalid or privacy-unsafe Locust HTTP record in {path}')
            try:
                if not item.get('session_ref'):
                    raise ValueError('Missing synthetic Locust session header in capture')
                uuid.UUID(item['session_ref'])
            except (ValueError,TypeError) as exc:
                raise ValueError('Non-Locust session UUID detected in captured traffic') from exc
        status=event.get('status_code')
        if not isinstance(status,int):raise ValueError('Missing HTTP status')
        statuses[status]+=1;routes[event.get('route_template')]+=1
        durations.append(float(event.get('duration_ms',0)))
    total=sum(statuses.values())
    if not total:raise RuntimeError(f'No events recorded in {path}')
    if code=='anomaly_5xx' and statuses[503]/total<.10:
        raise RuntimeError(f'{code}: fewer than 10% expected simulated 503 statuses')
    if code=='anomaly_login_fail' and statuses[401]/total<.10:
        raise RuntimeError(f'{code}: fewer than 10% simulated 401 login failures')
    if code=='anomaly_latency' and sorted(durations)[int(.95*(len(durations)-1))]<300:
        raise RuntimeError(f'{code}: p95 latency did not exceed 300ms')
    if code=='anomaly_rare_route' and routes['/admin/export/']/total<.10:
        raise RuntimeError(f'{code}: no meaningful rare route visits')
    if code.startswith('normal_') and sum(v for key,v in statuses.items() if key>=500)/total>.05:
        raise RuntimeError(f'{code}: normal baseline unexpectedly generated high 5xx rate')
    return {'events':total,'statuses':dict(statuses),'routes':dict(routes)}


def matrix(host='http://127.0.0.1:8001', minutes_per_case=34, users=20,
           seeds=(11,23,42,71,97),out_dir='reports/hafta3/live_locust',resume=True,require_full_matrix=True):
    loopback(host)
    if minutes_per_case<1 or users<1 or not seeds or len(set(seeds))!=len(seeds) or (require_full_matrix and len(seeds)<5):
        raise ValueError('Positive time/users and unique seeds (at least five for full matrix) required')
    out=Path(out_dir).resolve();out.mkdir(parents=True,exist_ok=True)
    logpath=Path(os.getenv('LOGSCOPE_JSONL_PATH','django_demo/generated_access.jsonl')).resolve()
    if not logpath.is_file():
        raise RuntimeError(f'Django JSONL is not present: {logpath}. Start Django and generate a sample request.')
    try:
        with urlopen(host+'/catalog/',timeout=4) as reply:assert reply.status==200
        with urlopen(host+'/testing/slow/',timeout=4) as reply:assert reply.status==200
        try:
            urlopen(host+'/testing/error/',timeout=4)
            raise RuntimeError('503 simulation endpoint did not return 503')
        except HTTPError as error:
            if error.code!=503:raise
        try:
            urlopen(host+'/auth/login/?simulate_failure=1',timeout=4)
            raise RuntimeError('401 simulation endpoint did not return 401')
        except HTTPError as error:
            if error.code!=401:raise
    except Exception as exc:
        raise RuntimeError('Local Django inactive or anomaly endpoints disabled; enable ONLY in local test environment') from exc
    path=out/'locust_runs_manifest.csv'
    records=list(csv.DictReader(path.open(encoding='utf-8-sig',newline=''))) if resume and path.is_file() else []
    existing={(int(r['seed']),r['scenario']):r for r in records}
    for seed in seeds:
        # Shuffle the order of conditions deterministically within each seed.
        # Otherwise all NORMAL runs precede all ANOMALY runs, correlating
        # labels with wall-clock schedule and biasing any future hour features.
        conditions=list(SCENARIOS.items())
        random.Random(seed).shuffle(conditions)
        for code,cls in conditions:
            key=(seed,code)
            old=existing.get(key)
            if old:
                capture=Path(old['log_file'])
                if not capture.is_absolute():
                    capture=out/capture
                if int(old['test_duration_minutes'])!=minutes_per_case or int(old['users'])!=users:
                    raise ValueError(f'Resume mismatch for {key}; use a fresh --out folder when changing users/time')
                if not capture.is_file() or capture.stat().st_size==0:
                    raise RuntimeError(f'Invalid existing Locust capture: {capture}')
                validate_case(capture,code,strict_schema=True)
                if old.get('capture_sha256') and hashlib.sha256(capture.read_bytes()).hexdigest()!=old['capture_sha256']:
                    raise ValueError(f'Capture changed after manifest was saved: {capture}')
                print(f'Skipping completed scenario: {seed} {code}',flush=True)
                continue
            before=logpath.stat().st_size
            prefix=out/f'locust_seed{seed}_{code}'
            command=[sys.executable,'-m','locust','-f','django_demo/loadtest/locustfile.py',
                     cls,'--host',host,'--headless','-u',str(users),'-r','5',
                     '-t',f'{minutes_per_case}m','--stop-timeout','3','--csv',str(prefix),'--only-summary']
            env=os.environ.copy();env['LOGSCOPE_TEST_SEED']=str(seed)
            env['LOGSCOPE_CASE_SECONDS']=str(minutes_per_case*60)
            print('Controlled local HTTP scenario:',seed,code,flush=True)
            started=time.time()
            subprocess.run(command,check=True,env=env,timeout=60*minutes_per_case+120)
            end=logpath.stat().st_size
            capture=prefix.with_suffix('.jsonl')
            with logpath.open('rb') as f, capture.open('wb') as output:
                f.seek(before)
                remaining=end-before
                while remaining:
                    block=f.read(min(1024*1024,remaining))
                    if not block:raise RuntimeError('Django JSONL truncated during capture')
                    output.write(block);remaining-=len(block)
            case_audit=validate_case(capture,code,strict_schema=True)
            count=case_audit['events']
            # Hash every captured segment and retain a relocatable relative name.
            # A digest detects changes but cannot by itself prove HTTP provenance.
            digest=hashlib.sha256(capture.read_bytes()).hexdigest()
            records.append({'seed':seed,'scenario':code,
                            'label':'anomaly' if code.startswith('anomaly_') else 'normal',
                            'start_unix':started,'finish_unix':time.time(),
                            'request_rows':count,'log_file':capture.name,'capture_sha256':digest,
                            'test_duration_minutes':minutes_per_case,'users':users})
            write_manifest(out,records)  # recover completed trials after interruptions
    total=sum(int(row['request_rows']) for row in records)
    print(f'Captured {total} HTTP events across {len(records)} local Locust cases',flush=True)
    return records


if __name__=='__main__':
    p=argparse.ArgumentParser(description='Local-only resumable 8 x 5 Locust research matrix')
    p.add_argument('--host',default='http://127.0.0.1:8001')
    p.add_argument('--minutes-per-case',type=int,default=34)
    p.add_argument('--users',type=int,default=20)
    p.add_argument('--seed-list',default='11,23,42,71,97')
    p.add_argument('--out',default='reports/hafta3/live_locust')
    p.add_argument('--no-resume',action='store_true',help='Run fresh trials; use a new output folder to avoid accidental overwrite')
    a=p.parse_args()
    matrix(a.host,a.minutes_per_case,a.users,tuple(int(v) for v in a.seed_list.split(',')),a.out,not a.no_resume)
