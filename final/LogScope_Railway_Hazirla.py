#!/usr/bin/env python3
"""Read-only deployment context export from the verified local Docker API."""
import argparse
import hashlib
import io
import json
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

# Embedded deployment source files.
EXPORT = "# Runs inside the already-tested API container; read-only export.\nimport io\nimport json\nimport re\nimport subprocess\nimport sys\nimport zipfile\nfrom pathlib import Path\nfrom backend.v11_registry import accepted_artifact\n\nroot = Path('/app')\nmodel = accepted_artifact(root)\nif model is None:\n    raise SystemExit('V11 acceptance gate failed; nothing exported.')\nrequired = [\n    'backend/__init__.py','backend/analysis.py','backend/event_contract.py',\n    'backend/fullstack.py','backend/research_training.py','backend/research_pg.py',\n    'backend/resumable.py','backend/v11_registry.py','backend/submission_evidence.py',\n    'scripts/__init__.py','scripts/analysis_worker.py','scripts/apply_postgres_migrations.py',\n    'db/01_research_core.sql','db/02_product_extensions.sql','db/03_demo_plan_seed.sql',\n    'models/hafta7_v11/research_week6.joblib',\n    'reports/hafta07_10/v11/acceptance.json','reports/hafta07_10/v11/data_gate.json',\n    'frontend/dist/index.html',\n]\noptional = [\n    'models/hafta6_live/research_week6.joblib','models/ana_veri_model/research_week6.joblib',\n    'models/hafta6/research_week6.joblib','models/mevcut_asama_rota_adayi/research_week6.joblib',\n    'reports/hafta6_quick_pilot/offline_reference_model/research_week6.joblib',\n    'reports/hafta6_live/model_comparison.json','reports/ana_veri_model/model_comparison.json',\n    'reports/hafta6/model_comparison.json','reports/mevcut_asama_rota_adayi/model_comparison.json',\n    'reports/rolling_backtest/rolling_backtest_report.json','reports/hafta06_v456/summary_all.csv',\n    'reports/hafta06_v9/reference/consensus.json','reports/hafta06_v9/replica/consensus.json',\n    'reports/hafta6_quick_pilot/complete_minute_predictions.csv',\n    'reports/hafta07_10/v11/selected_model/model_comparison.json',\n]\nfor rel in required:\n    if not (root / rel).is_file():\n        raise SystemExit('Required file missing: '+rel)\nassets = [p.relative_to(root).as_posix() for p in (root/'frontend/dist').rglob('*')\n          if p.is_file() and p.suffix.lower() in {'.js','.css','.html','.svg','.png','.jpg','.jpeg','.webp','.ico','.woff','.woff2'}\n          and not any(x.startswith('.') for x in p.relative_to(root/'frontend/dist').parts)]\nif not any(s.startswith('frontend/dist/assets/') and s.endswith('.js') for s in assets):\n    raise SystemExit('Tested frontend build is missing.')\npackages = json.loads(subprocess.check_output([sys.executable,'-m','pip','--disable-pip-version-check','list','--format=json']))\nmeta = {'packages': packages, 'python': sys.version.split()[0], 'missing_optional': [s for s in optional if not (root/s).is_file()]}\narchive = io.BytesIO()\nwith zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:\n    for rel in sorted(set(required + [s for s in optional if (root/s).is_file()] + assets)):\n        p = root/rel\n        if p.resolve().is_relative_to(root.resolve()) and p.stat().st_size <= 20*1024*1024:\n            z.write(p,rel)\n        else:\n            raise SystemExit('Unsafe or too large export path: '+rel)\n    z.writestr('_export_runtime.json',json.dumps(meta))\nsys.stdout.buffer.write(archive.getvalue())\n"
ENTRY = '"""Railway-only startup. Does not change the original local application."""\nfrom __future__ import annotations\nimport os\nimport re\nimport secrets\nimport time\nfrom pathlib import Path\n\n\ndef runtime_settings():\n    from sqlalchemy.engine import make_url\n    url = make_url(os.environ.get(\'DATABASE_URL\', \'\'))\n    if url.drivername not in (\'postgres\', \'postgresql\', \'postgresql+psycopg\'):\n        raise ValueError(\'DATABASE_URL must point to PostgreSQL\')\n    if not (url.host or \'\').lower().endswith(\'.railway.internal\'):\n        raise ValueError(\'Use the private Railway PostgreSQL DATABASE_URL\')\n    os.environ[\'LOGSCOPE_DATABASE_URL\'] = url.set(drivername=\'postgresql+psycopg\').render_as_string(hide_password=False)\n    os.environ[\'LOGSCOPE_DEMO_MODE\'] = \'0\'\n    os.environ[\'LOGSCOPE_DEMO_PASSWORD\'] = secrets.token_urlsafe(36)\n    os.environ[\'LOGSCOPE_HTTPS\'] = \'1\'\n    os.environ[\'LOGSCOPE_AUTO_ANALYZE\'] = \'1\'\n    os.environ[\'LOGSCOPE_WORKER_MODEL\'] = \'v11_live\'\n    domain = os.environ.get(\'RAILWAY_PUBLIC_DOMAIN\', \'\').strip().lower()\n    # An empty allowlist before domain creation fails closed on browser mutations.\n    if domain and not re.fullmatch(r\'[a-z0-9][a-z0-9.-]+[a-z0-9]\', domain):\n        raise ValueError(\'Invalid RAILWAY_PUBLIC_DOMAIN\')\n    os.environ[\'LOGSCOPE_ALLOWED_ORIGINS\'] = \'https://\' + domain if domain else \'\'\n    mode = os.environ.get(\'LOGSCOPE_PROCESS\', \'api\')\n    if mode not in (\'api\', \'worker\'):\n        raise ValueError(\'LOGSCOPE_PROCESS must be api or worker\')\n    return url.set(drivername=\'postgresql\').render_as_string(hide_password=False), mode\n\n\ndef initialize(dsn, mode):\n    import psycopg\n    from sqlalchemy import select, insert\n    from backend.v11_registry import accepted_artifact\n    from scripts.apply_postgres_migrations import apply\n    root = Path(\'/app\')\n    if accepted_artifact(root) is None:\n        raise RuntimeError(\'V11 model digest or runtime verification failed\')\n    # Fresh database only: serialize schema initialization if both services start together.\n    for attempt in range(30):\n        try:\n            conn = psycopg.connect(dsn, connect_timeout=5)\n            break\n        except psycopg.OperationalError:\n            if attempt == 29:\n                raise RuntimeError(\'Private PostgreSQL connection unavailable\') from None\n            time.sleep(3)\n    with conn:\n        conn.execute(\'SELECT pg_advisory_lock(828420681)\')\n        conn.commit()\n        apply(conn, root / \'db\')\n        from backend import fullstack as f\n        if mode == \'api\':\n            email = os.environ.get(\'LOGSCOPE_ADMIN_EMAIL\', \'\').strip().lower()\n            password = os.environ.get(\'LOGSCOPE_ADMIN_PASSWORD\', \'\')\n            if not re.fullmatch(r\'[^\\s@]+@[^\\s@]+\\.[^\\s@]+\', email) or email == f.DEMO_EMAIL:\n                raise ValueError(\'Set a non-demo LOGSCOPE_ADMIN_EMAIL in Railway Variables\')\n            with f.engine.begin() as c:\n                row = c.execute(select(f.users.c.id).where(f.users.c.email == email)).first()\n                if row is None:\n                    if len(password) < 16 or len(password) > 200:\n                        raise ValueError(\'Set LOGSCOPE_ADMIN_PASSWORD (16-200 characters) for first start\')\n                    uid = c.execute(insert(f.users).values(email=email, display_name=\'LogScope Admin\', role=\'admin\', password_hash=f.hash_pw(password), created_at=f.now())).inserted_primary_key[0]\n                    f.seed_workspace(c, uid, \'LogScope\', with_demo=False)\n                    print(\'Initial owner created; demo data disabled.\', flush=True)\n        conn.execute(\'SELECT pg_advisory_unlock(828420681)\')\n        conn.commit()\n    return f\n\n\ndef main():\n    dsn, mode = runtime_settings()\n    f = initialize(dsn, mode)\n    print(\'V11_GATE=PASS; PostgreSQL schema ready; process=\' + mode, flush=True)\n    if mode == \'worker\':\n        from scripts.analysis_worker import main as work\n        work()\n        return\n    from fastapi import Request, Response\n    from sqlalchemy import text\n    import uvicorn\n\n    @f.app.middleware(\'http\')\n    async def railway_registration_guard(request: Request, call_next):\n        if request.method == \'POST\' and request.url.path.rstrip(\'/\') == \'/api/register\':\n            return Response(status_code=403, content=\'Public registration is disabled.\')\n        response = await call_next(request)\n        response.headers.setdefault(\'X-Content-Type-Options\', \'nosniff\')\n        response.headers.setdefault(\'Referrer-Policy\', \'same-origin\')\n        response.headers.setdefault(\'X-Frame-Options\', \'DENY\')\n        return response\n\n    @f.app.get(\'/healthz\', include_in_schema=False)\n    def readiness():\n        from fastapi import HTTPException\n        try:\n            with f.engine.connect() as c:\n                c.execute(text(\'SELECT 1\'))\n        except Exception:\n            raise HTTPException(503, \'Database unavailable\') from None\n        return {\'ok\': True, \'storage\': \'postgresql\', \'model\': \'v11_live\'}\n\n    uvicorn.run(f.app, host=\'0.0.0.0\', port=int(os.environ.get(\'PORT\', \'8000\')), log_level=\'info\', proxy_headers=True)\n\n\nif __name__ == \'__main__\':\n    try:\n        main()\n    except Exception as exc:\n        # Never print connection URLs, secret environment variables or full traces.\n        if isinstance(exc, (ValueError, RuntimeError)) and str(exc).startswith((\'DATABASE_URL must\', \'Use the private\', \'Invalid RAILWAY_\', \'LOGSCOPE_PROCESS must\', \'V11 model digest\', \'Private PostgreSQL connection\', \'Set a non-demo\', \'Set LOGSCOPE_ADMIN_PASSWORD\')):\n            print(\'STARTUP_FAILED: \' + str(exc), flush=True)\n        else:\n            print(\'STARTUP_FAILED: \' + type(exc).__name__, flush=True)\n        raise SystemExit(1) from None\n'
REQUIRED = ['backend/__init__.py', 'backend/analysis.py', 'backend/event_contract.py', 'backend/fullstack.py', 'backend/research_training.py', 'backend/research_pg.py', 'backend/resumable.py', 'backend/v11_registry.py', 'backend/submission_evidence.py', 'scripts/__init__.py', 'scripts/analysis_worker.py', 'scripts/apply_postgres_migrations.py', 'db/01_research_core.sql', 'db/02_product_extensions.sql', 'db/03_demo_plan_seed.sql', 'models/hafta7_v11/research_week6.joblib', 'reports/hafta07_10/v11/acceptance.json', 'reports/hafta07_10/v11/data_gate.json', 'frontend/dist/index.html']
ALLOWED = ['backend/__init__.py', 'backend/analysis.py', 'backend/event_contract.py', 'backend/fullstack.py', 'backend/research_training.py', 'backend/research_pg.py', 'backend/resumable.py', 'backend/v11_registry.py', 'backend/submission_evidence.py', 'scripts/__init__.py', 'scripts/analysis_worker.py', 'scripts/apply_postgres_migrations.py', 'db/01_research_core.sql', 'db/02_product_extensions.sql', 'db/03_demo_plan_seed.sql', 'models/hafta7_v11/research_week6.joblib', 'reports/hafta07_10/v11/acceptance.json', 'reports/hafta07_10/v11/data_gate.json', 'frontend/dist/index.html', 'models/hafta6_live/research_week6.joblib', 'models/ana_veri_model/research_week6.joblib', 'models/hafta6/research_week6.joblib', 'models/mevcut_asama_rota_adayi/research_week6.joblib', 'reports/hafta6_quick_pilot/offline_reference_model/research_week6.joblib', 'reports/hafta6_live/model_comparison.json', 'reports/ana_veri_model/model_comparison.json', 'reports/hafta6/model_comparison.json', 'reports/mevcut_asama_rota_adayi/model_comparison.json', 'reports/rolling_backtest/rolling_backtest_report.json', 'reports/hafta06_v456/summary_all.csv', 'reports/hafta06_v9/reference/consensus.json', 'reports/hafta06_v9/replica/consensus.json', 'reports/hafta6_quick_pilot/complete_minute_predictions.csv', 'reports/hafta07_10/v11/selected_model/model_comparison.json']


def valid_name(name):
    p = PurePosixPath(name)
    if p.is_absolute() or '\\' in name or ':' in name or any(x in ('', '.', '..') or x.startswith('.') for x in p.parts):
        return False
    return (name in ALLOWED or (name.startswith('frontend/dist/') and p.suffix.lower() in {'.js','.css','.html','.svg','.png','.jpg','.jpeg','.webp','.ico','.woff','.woff2'}))


def stage(payload, destination):
    if destination.exists():
        raise SystemExit('Output already exists; choose a new --out directory. No files overwritten.')
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or sum(x.file_size for x in z.infolist()) > 64*1024*1024:
            raise SystemExit('Invalid or oversized export archive.')
        if not set(REQUIRED).issubset(names) or '_export_runtime.json' not in names:
            raise SystemExit('Incomplete export; nothing deployed.')
        if any(n != '_export_runtime.json' and not valid_name(n) for n in names):
            raise SystemExit('Unapproved export path; nothing deployed.')
        meta = json.loads(z.read('_export_runtime.json'))
        versions = {}
        for pkg in meta['packages']:
            name, version = pkg['name'], pkg['version']
            if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]*', name) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.+!-]*', version):
                raise SystemExit('Unexpected package metadata; no deployment context created.')
            versions[name.lower().replace('_','-')] = version
        gate = json.loads(z.read('reports/hafta07_10/v11/acceptance.json'))
        sha = hashlib.sha256(z.read('models/hafta7_v11/research_week6.joblib')).hexdigest()
        if gate['status'] != 'PASS_CONTROLLED_HTTP' or sha != gate['artifact_sha256']:
            raise SystemExit('V11 model SHA-256 or acceptance status mismatch.')
        if gate['runtime'] != {'scikit_learn': versions.get('scikit-learn'), 'numpy':versions.get('numpy'), 'joblib':versions.get('joblib')}:
            raise SystemExit('V11 package versions mismatch.')
        if 'pip' not in versions or not meta['python'].startswith('3.12.'):
            raise SystemExit('Expected Python 3.12 runtime with pip.')
        m = re.match(r'(\d+)\.(\d+)', versions['pip'])
        if not m or tuple(map(int,m.groups())) < (26,2):
            raise SystemExit('Update the local tested pip first (minimum 26.2).')
        with tempfile.TemporaryDirectory(prefix='logscope_railway_',dir=destination.parent) as temp:
            out=Path(temp)/'context'; out.mkdir()
            for n in names:
                if n == '_export_runtime.json': continue
                p=out.joinpath(*PurePosixPath(n).parts);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(z.read(n))
            (out/'scripts'/'railway_entry.py').write_text(ENTRY,encoding='utf-8')
            (out/'requirements-railway.txt').write_text('\n'.join(f'{k}=={v}' for k,v in sorted(versions.items()) if k != 'pip')+'\n',encoding='utf-8')
            dockerfile = '''FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY requirements-railway.txt /tmp/requirements-railway.txt
RUN python -m pip install --no-cache-dir "pip==__PIP__" && python -m pip install --no-cache-dir -r /tmp/requirements-railway.txt && python -m pip check
COPY backend/ backend/
COPY scripts/ scripts/
COPY db/ db/
COPY models/ models/
COPY reports/ reports/
COPY frontend/dist/ frontend/dist/
RUN python -c "from backend.v11_registry import accepted_artifact; assert accepted_artifact('/app'), 'V11 verification failed'" && useradd --create-home --uid 10001 logscope && chown -R logscope:logscope /app
USER logscope
EXPOSE 8000
CMD ["python","-m","scripts.railway_entry"]
'''.replace('__PIP__',versions['pip'])
            (out/'Dockerfile').write_text(dockerfile,encoding='utf-8')
            (out/'.dockerignore').write_text('**/.env\n**/.env.*\n**/*.sqlite*\n**/*.jsonl\n**/*.pem\n**/*.key\n**/__pycache__/\n',encoding='utf-8')
            (out/'.railwayignore').write_text('**/.env\n**/.env.*\n**/*.sqlite*\n**/*.jsonl\n**/*.pem\n**/*.key\n**/__pycache__/\n',encoding='utf-8')
            manifest={ 'v11_sha256':sha,'runtime':gate['runtime'],'python_source':meta['python'],'pip':versions['pip'], 'raw_logs_copied':False,'database_copied':False,'env_copied':False,'optional_artifacts_missing':meta['missing_optional'],'files':{} }
            for f in sorted(out.rglob('*')):
                if f.is_file():manifest['files'][f.relative_to(out).as_posix()]=hashlib.sha256(f.read_bytes()).hexdigest()
            (out/'deployment_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n',encoding='utf-8')
            out.rename(destination)
    print('RAILWAY_CONTEXT_READY')
    print('Directory:',destination)
    print('V11 SHA256:',sha)
    print('Runtime:',json.dumps(gate['runtime']))
    print('pip:',versions['pip'])
    print('Files:',len(manifest['files']),'Size (MiB):',round(sum(p.stat().st_size for p in destination.rglob('*') if p.is_file())/1048576,2))
    print('No raw log, database or .env exported. No deployment or upload performed.')
    if meta['missing_optional']:print('Optional historical files absent:',', '.join(meta['missing_optional']))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project',default='.')
    p.add_argument('--out',default='railway_deploy')
    args=p.parse_args()
    root=Path(args.project).resolve()
    if not (root/'docker-compose.hafta8.yml').is_file():raise SystemExit('Run in LogScope_Tam_VSCode_ project directory.')
    dest=(root/args.out).resolve()
    if dest.parent!=root or dest.exists():raise SystemExit('Use an unused direct child directory for --out; no files overwritten.')
    print('Reading the verified running API container (no DB modifications)...',flush=True)
    try:
        proc=subprocess.run(['docker','compose','-f','docker-compose.hafta8.yml','exec','-T','api','python','-'],input=EXPORT.encode('utf-8'),stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=root,timeout=180)
    except (OSError,subprocess.TimeoutExpired):raise SystemExit('Docker unavailable or export timed out. Check local API container.')
    if proc.returncode:
        err=proc.stderr.decode('utf-8',errors='replace').splitlines()
        # Only print known safe export diagnostics, not credentials or URLs.
        for line in err:
            if line.startswith(('V11 acceptance gate failed','Required file missing:','Tested frontend build is missing','Unsafe or too large export path:')):print(line)
        raise SystemExit('Export failed. Check docker compose ps and accepted V11 artifact; nothing uploaded.')
    stage(proc.stdout,dest)


if __name__=='__main__':main()
