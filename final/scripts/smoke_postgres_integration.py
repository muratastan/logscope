"""Genuine Postgres API + canonical import smoke (requires local PG).

Unlike the SQLite tests, this opens a real psycopg connection and verifies
27-table canonical research joins and FastAPI operational adapter. Uses a
small OFFLINE synthetic fixture; not evidence of a live Locust run.
"""
from __future__ import annotations
import json
import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi.testclient import TestClient
from scripts.local_env import load_local_env,ensure_database_env
from scripts.week3_generate_dataset import make_offline_events


def main():
    load_local_env();ensure_database_env()
    url=os.getenv('LOGSCOPE_DATABASE_URL','')
    if not url.startswith('postgresql'):
        raise SystemExit('PostgreSQL URL required. Set LOGSCOPE_USE_POSTGRES=1 and .env DB password')
    try:
        import psycopg
    except ImportError as exc:
        raise SystemExit('Missing psycopg; run Windows setup') from exc
    from backend.research_pg import import_postgres,preview_import
    from backend.fullstack import app,engine
    if engine.dialect.name!='postgresql':
        raise RuntimeError('Operational FastAPI adapter did not initialize PostgreSQL')
    c=TestClient(app)
    health=c.get('/api/health');assert health.status_code==200 and health.json()['storage']=='postgresql'
    p=os.environ.get('LOGSCOPE_DEMO_PASSWORD','Demo2026!')
    login=c.post('/api/login',json={'email':'demo@logscope.local','password':p})
    assert login.status_code==200,login.text
    assert c.get('/api/session').status_code==200
    assert c.get('/api/traffic/windows').status_code==200
    assert c.get('/api/research/week6').status_code==200
    # CI can run this repeatedly: temporary *content* file but distinct name.
    # The CI DB is ephemeral and this is a controlled local smoke, not real HTTP.
    with TemporaryDirectory() as directory:
        fixture_seed=secrets.randbelow(1_000_000_000)+1
        case=make_offline_events(120,35,seed=fixture_seed,out_dir=directory)
        summary,_,_,_=preview_import(case['data_file'],case['labels_file'])
        assert summary['events']==case['total_requests']
        pg_url=url.replace('postgresql+psycopg://','postgresql://')
        with psycopg.connect(pg_url) as conn:
            imported=import_postgres(conn,case['data_file'],case['labels_file'])
            assert imported['accepted']==case['total_requests'],imported
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_schema='logscope' AND table_type='BASE TABLE'")
                assert cur.fetchone()[0]>=27
                cur.execute('''SELECT COUNT(*) FROM logscope.http_events e
                   JOIN logscope.synthetic_sessions s ON s.id=e.synthetic_session_id
                   WHERE e.scenario_run_id<>s.scenario_run_id''')
                assert cur.fetchone()[0]==0, 'Session/run cross-contamination'
                cur.execute('''SELECT COUNT(*) FROM logscope.traffic_windows w
                   JOIN logscope.scenario_runs r ON w.scenario_run_id=r.id
                   WHERE w.dataset_split IN ('train','validation','test')''')
                assert cur.fetchone()[0]>=120
            try:
                import_postgres(conn,case['data_file'],case['labels_file'])
            except ValueError as exc:
                assert 'already imported' in str(exc)
            else:
                raise AssertionError('Canonical PostgreSQL import must reject replay')
    result={'postgresql_migrations':'queried>=27 tables','api':'health + login + session + traffic + week6 report',
            'fixture_seed':fixture_seed,'canonical_http_events_imported':imported['accepted'],'canonical_windows':imported['windows'],
            'canonical_join':'session/run relationships correct','idempotency':'duplicate dataset rejected',
            'source':'OFFLINE synthetic fixture, NOT genuine HTTP / Locust load'}
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return result


if __name__=='__main__':main()
