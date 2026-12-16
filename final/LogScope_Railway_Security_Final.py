"""Bounded owner-authorized checks on the deployed LogScope instance.
No scanning, fuzzing, data imports, account creation, or destructive tests.
Only the normal login/logout operations write session state. No secrets in output.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
from datetime import datetime
from pathlib import Path
from http.cookies import SimpleCookie

HOST = 'https://logscope.example.invalid'
COOKIE = 'logscope_mvp_session'
PROTECTED = ('/api/session', '/api/dashboard', '/api/alarms', '/api/traffic/windows',
             '/api/data-quality', '/api/batches', '/api/analysis-jobs',
             '/api/team', '/api/settings', '/api/export/alarms.csv')


def run(requests, email, password):
    checks = []
    stopped = False
    def check(name, good, detail=None):
        row = {'name': name, 'status': 'PASS' if good else 'FAIL'}
        if detail is not None:
            row['detail'] = detail
        checks.append(row)
        print(f"{row['status']} {name}" + (f" ({detail})" if detail is not None else ''), flush=True)
        return good

    def req(session, method, path, **kwargs):
        return session.request(method, HOST + path, timeout=12,
                               allow_redirects=False, **kwargs)

    def status(session, method, path, expected, name=None, **kwargs):
        response = req(session, method, path, **kwargs)
        return check(name or f'{method} {path}', response.status_code in expected,
                     f'HTTP {response.status_code}')

    def obj(r):
        try:
            value = r.json()
            return value if isinstance(value, dict) else {}
        except ValueError:
            return {}

    with requests.Session() as anon, requests.Session() as owner:
        # Ignore environmental proxy/netrc credentials for the fixed HTTPS target.
        anon.trust_env = owner.trust_env = False
        token = None
        logged_in = False
        try:
            h = req(anon, 'GET', '/healthz')
            data = obj(h)
            if not check('HTTPS and database readiness', h.status_code == 200 and
                         data.get('ok') is True and data.get('storage') == 'postgresql' and
                         data.get('model') == 'v11_live', f'HTTP {h.status_code}'):
                stopped = True
                return checks, stopped
            for key, expected in (('X-Content-Type-Options', 'nosniff'),
                                  ('X-Frame-Options', 'deny'),
                                  ('Referrer-Policy', 'same-origin')):
                check('Header ' + key, h.headers.get(key, '').lower() == expected)
            for path in PROTECTED:
                status(anon, 'GET', path, (401, 403), 'Unauthenticated ' + path)
            status(anon, 'GET', '/api/session', (401, 403), 'Invalid session rejected',
                   cookies={COOKIE: secrets.token_urlsafe(36)})
            # Deliberately invalid payload: cannot create an account even if guard is absent.
            status(anon, 'POST', '/api/register', (403,), 'Public registration guard',
                   json={}, headers={'Origin': HOST})
            # No valid credentials or account changes in the foreign-origin request.
            status(anon, 'POST', '/api/login', (403,), 'Foreign-origin mutation guard',
                   json={}, headers={'Origin': 'https://example.invalid'})
            login = req(owner, 'POST', '/api/login', json={'email': email, 'password': password},
                        headers={'Origin': HOST})
            logged_in = login.status_code == 200
            if not check('Authorized login', logged_in, f'HTTP {login.status_code}'):
                stopped = True
                return checks, stopped
            cookies = SimpleCookie()
            cookies.load(login.headers.get('Set-Cookie', ''))
            session_cookie = cookies.get(COOKIE)
            token = owner.cookies.get(COOKIE)
            check('Session cookie issued', bool(session_cookie and token))
            if session_cookie:
                check('Session cookie Secure', bool(session_cookie['secure']))
                check('Session cookie HttpOnly', bool(session_cookie['httponly']))
                check('Session cookie SameSite', session_cookie['samesite'].lower() in ('lax', 'strict'))
            else:
                check('Session cookie attributes', False)
            sess = req(owner, 'GET', '/api/session')
            user = obj(sess)
            check('Owner workspace authentication', sess.status_code == 200 and
                  user.get('email', '').lower() == email.lower() and
                  user.get('workspace_role') == 'owner' and bool(user.get('workspace_id')))
            check('Session response omits secrets', sess.status_code == 200 and
                  not any(k.lower() in ('password', 'password_hash', 'token', 'token_hash',
                                       'session_token', 'secret') for k in user))
            # Small response; avoids full-history scans on nearly full disk.
            jobs = req(owner, 'GET', '/api/analysis-jobs')
            jdata = obj(jobs)
            done = sum(1 for j in jdata.get('jobs', []) if isinstance(j, dict) and
                       j.get('model_variant') == 'v11_live' and j.get('status') == 'done')
            check('V11 completed jobs retained', jobs.status_code == 200 and done == 20,
                  f'completed={done}')
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            check('Check execution', False, type(exc).__name__)
            stopped = True
        finally:
            if logged_in:
                try:
                    status(owner, 'POST', '/api/logout', (200,), 'Logout', headers={'Origin': HOST})
                    if token:
                        status(anon, 'GET', '/api/session', (401, 403), 'Revoked session rejected',
                               cookies={COOKIE: token})
                    else:
                        check('Revoked session rejected', False, 'No session cookie')
                except (requests.RequestException, ValueError) as exc:
                    check('Logout verification', False, type(exc).__name__)
                    stopped = True
    return checks, stopped


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--railway-env', required=True, action='store_true')
    parser.parse_args()
    import requests
    email = os.environ.get('LOGSCOPE_ADMIN_EMAIL', '').strip()
    password = os.environ.get('LOGSCOPE_ADMIN_PASSWORD', '')
    if not email or not password:
        print('SECURITY_STOP: Railway admin variables unavailable; values not printed.')
        return 2
    print('Target: ' + HOST)
    print('Bounded security smoke; no load, imports, data deletion, or account creation.')
    print('Normal login/logout only; do not run alongside other tests.')
    out = Path('reports/hafta07_10/railway_security') / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True, exist_ok=False)
    checks, stopped = run(requests, email, password)
    passed = sum(c['status'] == 'PASS' for c in checks)
    failed = len(checks) - passed
    result = {'status': 'INCOMPLETE' if stopped else ('PASS' if not failed else 'FAIL'),
              'passed': passed, 'failed': failed, 'checks': checks,
              'scope': 'Bounded HTTPS/auth/session/headers/origin smoke only; not full OWASP, cross-tenant live verification, network exposure, or penetration testing.'}
    path = out / 'security_summary.json'
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    print('SECURITY_RESULT=' + json.dumps({k: v for k, v in result.items() if k != 'checks'}, ensure_ascii=False))
    print('SUMMARY_FILE=' + str(path.resolve()))
    return 0 if result['status'] == 'PASS' else 2

if __name__ == '__main__':
    raise SystemExit(main())
