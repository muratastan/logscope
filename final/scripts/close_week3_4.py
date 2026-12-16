"""Week 3/4 local verification runner. No Week 7+ acceptance is inferred.
No network targets besides local demo services. All reports are explicit about
whether actual PostgreSQL/Locust was run. Run from project root with -m.
"""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlparse
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[1]
REPORTS=ROOT/'reports'/'hafta3_4_kapanis'


def save(name,result):
    REPORTS.mkdir(parents=True,exist_ok=True)
    target=REPORTS/name
    result={**result,'checked_at_utc':datetime.now(timezone.utc).isoformat()}
    tmp=target.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    tmp.replace(target)
    print(json.dumps(result,ensure_ascii=False,indent=2,default=str),flush=True)
    return result


def missing_modules(names):
    return [name for name in names if importlib.util.find_spec(name) is None]


def ensure_local_env():
    path=ROOT/'.env'
    if not path.exists():
        text=(ROOT/'.env.example').read_text(encoding='utf-8')
        for name in ('change_this_local_database_password','change_this_local_demo_password','change_this_django_local_secret_key'):
            text=text.replace(name,secrets.token_hex(24))
        text=text.replace('LOGSCOPE_USE_POSTGRES=0','LOGSCOPE_USE_POSTGRES=1')
        with path.open('x',encoding='utf-8') as f:
            f.write(text)
        try:path.chmod(0o600)
        except OSError:pass
        print('Local .env created with random credentials; keep private.',flush=True)
    from scripts.local_env import load_local_env
    load_local_env()


def postgres(start=False):
    missing=missing_modules(['psycopg','fastapi','sqlalchemy','httpx','sklearn'])
    if missing:
        return save('week4_postgres.json',{'status':'BLOCKED','passed':False,'missing_modules':missing,'action':'Install requirements-dev.txt'})
    ensure_local_env()
    # Do not change a user's existing .env; override only this process.
    os.environ['LOGSCOPE_USE_POSTGRES']='1'
    from scripts.local_env import ensure_database_env
    ensure_database_env()
    url=os.environ.get('LOGSCOPE_DATABASE_URL','')
    parsed=urlparse(url)
    if parsed.scheme not in ('postgresql','postgresql+psycopg') or parsed.hostname not in ('localhost','127.0.0.1','::1'):
        raise ValueError('Use a LOCAL DEVELOPMENT PostgreSQL database only')
    if not os.getenv('LOGSCOPE_DEMO_PASSWORD') or os.getenv('LOGSCOPE_DEMO_PASSWORD','').startswith('change_this_'):
        raise ValueError('Set a local LOGSCOPE_DEMO_PASSWORD in .env')
    if start:
        if shutil.which('docker') is None:
            return save('week4_postgres.json',{'status':'BLOCKED','passed':False,'reason':'Docker CLI missing; start local PostgreSQL manually or install Docker Desktop'})
        subprocess.run(['docker','compose','up','-d','postgres'],cwd=ROOT,check=True)
    import psycopg
    from scripts.apply_postgres_migrations import apply
    pg_url=url.replace('postgresql+psycopg://','postgresql://',1)
    connection=None
    for attempt in range(20 if start else 1):
        try:
            connection=psycopg.connect(pg_url,connect_timeout=3)
            break
        except psycopg.OperationalError:
            if start and attempt<19:time.sleep(3)
    if connection is None:
        return save('week4_postgres.json',{'status':'BLOCKED','passed':False,'reason':'Local PostgreSQL connection failed; verify service and .env credentials'})
    with connection as conn:
        applied=apply(conn)
        reapplied=apply(conn)
        if any(status!='already-applied' for _,status in reapplied):
            raise RuntimeError('Migration idempotence check failed')
    from scripts.smoke_postgres_integration import main as smoke
    result=smoke()
    return save('week4_postgres.json',{'status':'PASS_LOCAL_POSTGRES_SMOKE','passed':True,'migrations':applied,'second_migration_pass':reapplied,'smoke':result,'scope':'Local database smoke with offline fixture; not production load testing'})


def verify_locust(out):
    from scripts.verify_live_runs import verify
    from scripts.prepare_locust_dataset import transform
    from scripts.verify_week3_acceptance import check
    out=Path(out).resolve()
    manifest=out/'locust_runs_manifest.csv'
    integrity=verify(manifest)
    if not integrity['passed']:
        return save('week3_locust.json',{'status':'INCOMPLETE_OR_INVALID','passed':False,'integrity':integrity})
    prepared=transform(manifest,out/'prepared')
    acceptance=check(prepared['manifest'],events_path=prepared['jsonl'])
    return save('week3_locust.json',{'status':'PASS_CAPTURE_ACCEPTANCE' if acceptance['passed'] else 'TARGET_NOT_MET','passed':acceptance['passed'],'integrity':integrity,'prepared':prepared,'acceptance':acceptance,'scope':'Declared localhost HTTP capture evidence; inspect retained Django/Locust logs. Not a Week 9 load test.'})


def locust(pilot=False, minutes=34, users=2, port=8001, pilot_minutes=1):
    if pilot and pilot_minutes not in (1,2):
        raise ValueError("Use one or two minutes for pilot")
    missing=missing_modules(['django','locust','sklearn'])
    filename='week3_pilot.json' if pilot else 'week3_locust.json'
    if missing:
        return save(filename,{'status':'BLOCKED','passed':False,'missing_modules':missing,'action':'Install requirements-dev.txt'})
    # Reject other processes occupying this port. Only our isolated local demo is allowed.
    with socket.socket() as sock:
        try:sock.bind(('127.0.0.1',port))
        except OSError:return save(filename,{'status':'BLOCKED','passed':False,'reason':'Port occupied; stop existing Django server or change --port'})
    from scripts.run_locust_matrix import matrix
    from scripts.verify_live_runs import verify
    out=REPORTS/(('pilot' if pilot_minutes==1 and users==2 else f'pilot_{pilot_minutes}m_u{users}') if pilot else 'full_capture')
    out.mkdir(parents=True,exist_ok=True)
    django=ROOT/'django_demo'
    logpath=out/'django_access.jsonl'
    os.environ['LOGSCOPE_JSONL_PATH']=str(logpath)
    os.environ['LOGSCOPE_DJANGO_DB_PATH']=str(out/'django_local.sqlite3')
    os.environ['LOGSCOPE_ENABLE_ANOMALY_ENDPOINTS']='1'
    os.environ['LOGSCOPE_DJANGO_SECRET']=secrets.token_hex(32)
    subprocess.run([sys.executable,str(django/'manage.py'),'migrate','--noinput'],cwd=django,check=True)
    host=f'http://127.0.0.1:{port}'
    with (out/'django_server.log').open('ab') as server_log:
        server=subprocess.Popen([sys.executable,str(django/'manage.py'),'runserver',f'127.0.0.1:{port}','--noreload'],cwd=django,stdout=server_log,stderr=subprocess.STDOUT)
        try:
            for _ in range(60):
                if server.poll() is not None:raise RuntimeError('Django stopped; inspect django_server.log')
                try:
                    with urlopen(host+'/catalog/',timeout=2) as response:
                        if response.status==200 and logpath.is_file():break
                except OSError:pass
                time.sleep(1)
            else:raise RuntimeError('Local Django readiness failed')
            matrix(host,pilot_minutes if pilot else minutes,users,(11,) if pilot else (11,23,42,71,97),out,True,not pilot)
        finally:
            server.terminate()
            try:server.wait(timeout=10)
            except subprocess.TimeoutExpired:server.kill();server.wait()
    if pilot:
        result=verify(out/'locust_runs_manifest.csv',require_full_matrix=False)
        return save(filename,{'status':'PILOT_ONLY','passed':False,'pilot_integrity_passed':result['passed'],'integrity':result,'capture_dir':str(out),'scope':f'8 x {pilot_minutes} minutes, one seed. Never satisfies 120000 events/1200 windows/five seed target.'})
    return verify_locust(out)


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase',choices=['status','postgres','locust-pilot','locust-full','verify-locust'])
    p.add_argument('--start-postgres',action='store_true',help='Start only local Docker Compose postgres; no database deletion')
    p.add_argument('--minutes-per-case',type=int,default=34)
    p.add_argument('--pilot-minutes',type=int,choices=(1,2),default=1)
    p.add_argument('--users',type=int,default=2)
    p.add_argument('--port',type=int,default=8001)
    p.add_argument('--capture-dir',default=str(REPORTS/'full_capture'))
    a=p.parse_args(argv)
    os.chdir(ROOT)
    if a.phase=='status':
        print(json.dumps({'week3_missing':missing_modules(['django','locust','sklearn']),'week4_missing':missing_modules(['psycopg','fastapi','sqlalchemy','httpx','sklearn']),'docker_available':shutil.which('docker') is not None,'note':'Dependency status is NOT acceptance evidence.'},indent=2));return 0
    try:
        if a.phase=='postgres':result=postgres(a.start_postgres)
        elif a.phase=='verify-locust':result=verify_locust(a.capture_dir)
        else:
            if a.minutes_per_case<1 or a.users<1 or not 1024<=a.port<=65535:raise ValueError('Positive case duration/users and unprivileged local port required')
            result=locust(a.phase=='locust-pilot',a.minutes_per_case,a.users,a.port,a.pilot_minutes)
    except KeyboardInterrupt:
        print('Stopped. Completed case manifest retained. Re-run same configuration to resume.',file=sys.stderr);return 130
    except Exception as exc:
        # Connection errors can include passwords/URLs. Do not persist exception text.
        filename={'postgres':'week4_postgres.json','locust-pilot':'week3_pilot.json'}.get(a.phase,'week3_locust.json')
        result=save(filename,{'status':'FAILED_OR_BLOCKED','passed':False,'error_type':type(exc).__name__,'action':'Check local setup, server log and manifest. No acceptance claimed.'})
        print(f'{type(exc).__name__}: local verification failed; see setup guide.',file=sys.stderr)
    return 0 if result['passed'] or result.get('pilot_integrity_passed') else 2


if __name__=='__main__':raise SystemExit(main())
