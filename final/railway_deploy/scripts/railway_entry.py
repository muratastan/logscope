"""Railway-only startup. Does not change the original local application."""
from __future__ import annotations
import os
import re
import secrets
import time
from pathlib import Path


def runtime_settings():
    from sqlalchemy.engine import make_url
    url = make_url(os.environ.get('DATABASE_URL', ''))
    if url.drivername not in ('postgres', 'postgresql', 'postgresql+psycopg'):
        raise ValueError('DATABASE_URL must point to PostgreSQL')
    if not (url.host or '').lower().endswith('.railway.internal'):
        raise ValueError('Use the private Railway PostgreSQL DATABASE_URL')
    os.environ['LOGSCOPE_DATABASE_URL'] = url.set(drivername='postgresql+psycopg').render_as_string(hide_password=False)
    os.environ['LOGSCOPE_DEMO_MODE'] = '0'
    os.environ['LOGSCOPE_DEMO_PASSWORD'] = secrets.token_urlsafe(36)
    os.environ['LOGSCOPE_HTTPS'] = '1'
    os.environ['LOGSCOPE_AUTO_ANALYZE'] = '1'
    os.environ['LOGSCOPE_WORKER_MODEL'] = 'v11_live'
    domain = os.environ.get('RAILWAY_PUBLIC_DOMAIN', '').strip().lower()
    # An empty allowlist before domain creation fails closed on browser mutations.
    if domain and not re.fullmatch(r'[a-z0-9][a-z0-9.-]+[a-z0-9]', domain):
        raise ValueError('Invalid RAILWAY_PUBLIC_DOMAIN')
    os.environ['LOGSCOPE_ALLOWED_ORIGINS'] = 'https://' + domain if domain else ''
    mode = os.environ.get('LOGSCOPE_PROCESS', 'api')
    if mode not in ('api', 'worker'):
        raise ValueError('LOGSCOPE_PROCESS must be api or worker')
    return url.set(drivername='postgresql').render_as_string(hide_password=False), mode


def initialize(dsn, mode):
    import psycopg
    from sqlalchemy import select, insert
    from backend.v11_registry import accepted_artifact
    from scripts.apply_postgres_migrations import apply
    root = Path('/app')
    if accepted_artifact(root) is None:
        raise RuntimeError('V11 model digest or runtime verification failed')
    # Fresh database only: serialize schema initialization if both services start together.
    for attempt in range(30):
        try:
            conn = psycopg.connect(dsn, connect_timeout=5)
            break
        except psycopg.OperationalError:
            if attempt == 29:
                raise RuntimeError('Private PostgreSQL connection unavailable') from None
            time.sleep(3)
    with conn:
        conn.execute('SELECT pg_advisory_lock(828420681)')
        conn.commit()
        apply(conn, root / 'db')
        from backend import fullstack as f
        if mode == 'api':
            email = os.environ.get('LOGSCOPE_ADMIN_EMAIL', '').strip().lower()
            password = os.environ.get('LOGSCOPE_ADMIN_PASSWORD', '')
            if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or email == f.DEMO_EMAIL:
                raise ValueError('Set a non-demo LOGSCOPE_ADMIN_EMAIL in Railway Variables')
            with f.engine.begin() as c:
                row = c.execute(select(f.users.c.id).where(f.users.c.email == email)).first()
                if row is None:
                    if len(password) < 16 or len(password) > 200:
                        raise ValueError('Set LOGSCOPE_ADMIN_PASSWORD (16-200 characters) for first start')
                    uid = c.execute(insert(f.users).values(email=email, display_name='LogScope Admin', role='admin', password_hash=f.hash_pw(password), created_at=f.now())).inserted_primary_key[0]
                    f.seed_workspace(c, uid, 'LogScope', with_demo=False)
                    print('Initial owner created; demo data disabled.', flush=True)
        conn.execute('SELECT pg_advisory_unlock(828420681)')
        conn.commit()
    return f


def main():
    dsn, mode = runtime_settings()
    f = initialize(dsn, mode)
    print('V11_GATE=PASS; PostgreSQL schema ready; process=' + mode, flush=True)
    if mode == 'worker':
        from scripts.analysis_worker import main as work
        work()
        return
    from fastapi import Request, Response
    from sqlalchemy import text
    import uvicorn

    @f.app.middleware('http')
    async def railway_registration_guard(request: Request, call_next):
        if request.method == 'POST' and request.url.path.rstrip('/') == '/api/register':
            return Response(status_code=403, content='Public registration is disabled.')
        response = await call_next(request)
        response.headers.setdefault('X-Content-Type-Options', 'nosniff')
        response.headers.setdefault('Referrer-Policy', 'same-origin')
        response.headers.setdefault('X-Frame-Options', 'DENY')
        return response

    @f.app.get('/healthz', include_in_schema=False)
    def readiness():
        from fastapi import HTTPException
        try:
            with f.engine.connect() as c:
                c.execute(text('SELECT 1'))
        except Exception:
            raise HTTPException(503, 'Database unavailable') from None
        return {'ok': True, 'storage': 'postgresql', 'model': 'v11_live'}

    uvicorn.run(f.app, host='0.0.0.0', port=int(os.environ.get('PORT', '8000')), log_level='info', proxy_headers=True)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Never print connection URLs, secret environment variables or full traces.
        if isinstance(exc, (ValueError, RuntimeError)) and str(exc).startswith(('DATABASE_URL must', 'Use the private', 'Invalid RAILWAY_', 'LOGSCOPE_PROCESS must', 'V11 model digest', 'Private PostgreSQL connection', 'Set a non-demo', 'Set LOGSCOPE_ADMIN_PASSWORD')):
            print('STARTUP_FAILED: ' + str(exc), flush=True)
        else:
            print('STARTUP_FAILED: ' + type(exc).__name__, flush=True)
        raise SystemExit(1) from None
