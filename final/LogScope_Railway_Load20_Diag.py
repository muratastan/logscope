"""Bounded, authenticated, read-only 20-user acceptance load test for the owner's LogScope deployment.
Run with the project venv. No import, training, data modification or redeploy.
Use Railway CLI injection with --railway-env, or type credentials interactively.
The parent logs in once, passes a temporary session cookie in child memory,
and logs out at the end. Never prints credentials, cookies or response bodies.
"""
from __future__ import annotations

import os

HOST = 'https://logscope.example.invalid'
COOKIE = 'logscope_mvp_session'
TOKEN_ENV = 'LOGSCOPE_RAILWAY_LOAD_SESSION'
USERS = 20
RAMP = 1
SECONDS = 600
P95_TARGET_MS = 800
MAX_RUNTIME_SECONDS = 630
MAX_HISTORY_GAP_SECONDS = 15
MAX_RESPONSE_MS = 15000
ENDPOINTS = (
    ('/api/dashboard', 3),
    ('/api/alarms', 2),
    ('/api/traffic/windows', 2),
    ('/api/data-quality', 1),
    ('/api/health', 1),
)

if __name__ != '__main__':
    import gevent
    from locust import HttpUser, between, events, task
    import random
    import json
    import re

    class RailwayLoadUser(HttpUser):
        host = HOST
        wait_time = between(1, 2)

        def on_start(self):
            if self.host.rstrip('/') != HOST:
                raise RuntimeError('Unexpected deployment host')
            token = os.environ.get(TOKEN_ENV)
            if not token:
                raise RuntimeError('Run the Python launcher, not locust directly')
            self.client.cookies.set(COOKIE, token,
                                    domain='logscope.example.invalid',
                                    path='/', secure=True)

        @task
        def read_only(self):
            path = random.choices([p for p, _ in ENDPOINTS],
                                  weights=[w for _, w in ENDPOINTS], k=1)[0]
            with self.client.get(path, name=path, timeout=10,
                                 allow_redirects=False, catch_response=True) as response:
                if response.status_code != 200:
                    response.failure('HTTP ' + str(response.status_code))
                else:
                    try:
                        if not isinstance(response.json(), dict):
                            raise ValueError()
                    except ValueError:
                        response.failure('Expected JSON object')

    _env = None
    _bad = 0
    _stopping = False

    @events.init.add_listener
    def capture_environment(environment, **kwargs):
        global _env
        _env = environment

    @events.request.add_listener
    def stop_on_errors(request_type, name, response_time, response_length,
                       response=None, context=None, exception=None, **kwargs):
        global _bad, _stopping
        if _env is None or _env.runner is None or _stopping:
            return
        status = getattr(response, 'status_code', None)
        if response_time >= 1000 or exception is not None or status != 200:
            headers = getattr(response, 'headers', {}) or {}
            match = re.search(r'logscope;dur=([0-9.]+)', headers.get('Server-Timing', ''))
            row = {'path': name, 'client_ms': round(response_time, 2),
                   'app_ms': float(match.group(1)) if match else None,
                   'status': status, 'request_error': exception is not None}
            path = os.environ.get('LOGSCOPE_LOAD_DIAG_PATH')
            if path:
                try:
                    with open(path, 'a', encoding='utf-8') as f:
                        f.write(json.dumps(row) + '\n')
                except OSError:
                    print('DIAGNOSTIC_WRITE_FAILED', flush=True)
        if exception is not None or response_time > 3000:
            _bad += 1
        else:
            _bad = 0
        if status in (401, 403, 429, 503) or _bad >= 3:
            _stopping = True
            _env.process_exit_code = 2
            print('LOAD_STOP: service limit or repeated errors/slow responses', flush=True)
            gevent.spawn_later(0, _env.runner.quit)


def main():
    import argparse
    import csv
    import time
    import getpass
    import importlib.util
    import json
    from datetime import datetime
    from pathlib import Path
    import subprocess
    import sys
    import ctypes

    parser = argparse.ArgumentParser(description='LogScope bounded Railway 20-user acceptance load test with timing diagnostics')
    parser.add_argument('--railway-env', action='store_true', help='Use credentials injected by railway run, without printing them')
    args = parser.parse_args()

    if importlib.util.find_spec('locust') is None or importlib.util.find_spec('requests') is None:
        print('Locust/requests missing in this venv. Install only the test dependencies: python -m pip install locust')
        return 2
    import requests

    print('Target: ' + HOST)
    print(f'Load test diagnostic: {USERS} virtual users, {RAMP} user/s, {SECONDS} seconds, read-only GETs.')
    print('Monitor Railway CPU/RAM/credit. Stop with Ctrl+C if memory approaches limit or the service restarts.')
    print('Use only your own authorized LogScope workspace; do not run alongside other load tests.')
    if args.railway_env:
        email = os.environ.pop('LOGSCOPE_ADMIN_EMAIL', '').strip()
        password = os.environ.pop('LOGSCOPE_ADMIN_PASSWORD', '')
        if not email or not password:
            print('PREFLIGHT_FAILED: Railway admin variables unavailable (missing or sealed).')
            return 2
        print('Credential source: Railway API service variables; values hidden.')
    else:
        email = input('LogScope email: ').strip()
        password = getpass.getpass('LogScope password (hidden): ')
    session = requests.Session()
    origin = {'Origin': HOST}
    try:
        response = session.post(HOST + '/api/login',
                                json={'email': email, 'password': password},
                                headers=origin, timeout=15, allow_redirects=False)
        if response.status_code != 200 or not session.cookies.get(COOKIE):
            print('PREFLIGHT_FAILED: login HTTP ' + str(response.status_code))
            if args.railway_env and response.status_code == 401:
                print('RAILWAY_ADMIN_CREDENTIALS_REJECTED: verify stored account password; no load sent.')
            session.close()
            return 2
    except requests.RequestException:
        print('PREFLIGHT_FAILED: HTTPS/login connection error')
        return 2
    finally:
        del password
    try:
        results = {}
        for path in dict.fromkeys(['/api/batches', '/api/analysis-jobs'] + [p for p, _ in ENDPOINTS]):
            try:
                r = session.get(HOST + path, timeout=15, allow_redirects=False)
                if r.status_code != 200:
                    print(f'PREFLIGHT_FAILED: {path} HTTP {r.status_code}')
                    return 2
                results[path] = r.json()
                if not isinstance(results[path], dict):
                    raise ValueError()
            except (requests.RequestException, ValueError):
                print('PREFLIGHT_FAILED: ' + path + ' connection or JSON error')
                return 2
        counts = {
            'event_count': results['/api/batches'].get('eventCount'),
            'alarm_total': results['/api/alarms'].get('total'),
            'auto_analyze_enabled': results['/api/analysis-jobs'].get('enabled'),
            'completed_v11_jobs': sum(j.get('status') == 'done' and j.get('model_variant') == 'v11_live'
                                      for j in results['/api/analysis-jobs'].get('jobs', [])),
        }
        print('PREFLIGHT_COUNTS=' + json.dumps(counts), flush=True)
        if not (counts['event_count'] and counts['alarm_total'] and counts['auto_analyze_enabled'] and counts['completed_v11_jobs']):
            print('PREFLIGHT_STOP: verify data, alarms and completed V11 job before load testing.')
            return 2
        output = Path('reports/hafta07_10/railway_load_diag') / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        output.mkdir(parents=True, exist_ok=False)
        (output / 'preflight.json').write_text(json.dumps(counts, indent=2), encoding='utf-8')
        # Railway injects other service secrets too. Do not pass them to Locust.
        allowed = {'PATH', 'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'USERPROFILE',
                   'HOMEDRIVE', 'HOMEPATH', 'APPDATA', 'LOCALAPPDATA', 'COMSPEC',
                   'PATHEXT', 'SYSTEMDRIVE', 'PROGRAMDATA', 'PROGRAMFILES',
                   'PROCESSOR_ARCHITECTURE', 'NUMBER_OF_PROCESSORS', 'HOME',
                   'LANG', 'LC_ALL', 'VIRTUAL_ENV', 'SSL_CERT_FILE', 'SSL_CERT_DIR',
                   'REQUESTS_CA_BUNDLE', 'CURL_CA_BUNDLE'}
        child_env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
        child_env[TOKEN_ENV] = session.cookies.get(COOKIE)
        diag_path = output / 'slow_requests.jsonl'
        diag_path.touch()
        child_env['LOGSCOPE_LOAD_DIAG_PATH'] = str(diag_path.resolve())
        print('OUTPUT_DIR=' + str(output.resolve()), flush=True)
        cmd = [sys.executable, '-m', 'locust', '-f', str(Path(__file__).resolve()),
               '--headless', '--host', HOST, '-u', str(USERS), '-r', str(RAMP), '-t', f'{SECONDS}s',
               '--csv', str(output / 'load'), '--csv-full-history', '--only-summary',
               '--html', str(output / 'load.html'), '--stop-timeout', '10']
        # Prevent automatic idle sleep on Windows during the measured run.
        # This cannot prevent manual sleep, lid closure, shutdown or all power policies.
        awake = False
        if os.name == 'nt':
            try:
                awake = bool(ctypes.windll.kernel32.SetThreadExecutionState(0x80000001))
            except (AttributeError, OSError):
                pass
            print('WINDOWS_IDLE_SLEEP_GUARD=' + ('ACTIVE' if awake else 'UNAVAILABLE'), flush=True)
        started = time.monotonic()
        wall_started = time.time()
        watchdog_reason = None
        proc = None
        rc = 2
        try:
            proc = subprocess.Popen(cmd, env=child_env)
            while True:
                mono_elapsed = time.monotonic() - started
                wall_elapsed = time.time() - wall_started
                if max(mono_elapsed, wall_elapsed) > MAX_RUNTIME_SECONDS:
                    watchdog_reason = 'deadline_exceeded'
                    break
                try:
                    rc = proc.wait(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    continue
        except KeyboardInterrupt:
            watchdog_reason = 'operator_interrupted'
        except OSError:
            watchdog_reason = 'locust_launch_failed'
        finally:
            if proc is not None and proc.poll() is None:
                proc.kill()
                proc.wait()
                rc = 2
            if awake:
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)
        elapsed = time.monotonic() - started
        wall_elapsed = time.time() - wall_started
        if max(elapsed, wall_elapsed) > MAX_RUNTIME_SECONDS:
            watchdog_reason = watchdog_reason or 'deadline_exceeded'
        if watchdog_reason:
            print('LOAD_WATCHDOG_STOP=' + watchdog_reason, flush=True)
        stats_path = output / 'load_stats.csv'
        history_path = output / 'load_stats_history.csv'
        summary = dict(counts, target=HOST, planned_users=USERS, planned_seconds=SECONDS,
                       spawn_rate=RAMP, elapsed_seconds=round(elapsed, 2), locust_exit_code=rc,
                       status='INCOMPLETE', wall_elapsed_seconds=round(wall_elapsed, 2),
                       watchdog_reason=watchdog_reason, max_allowed_elapsed_seconds=MAX_RUNTIME_SECONDS,
                       windows_idle_sleep_guard=awake)
        try:
            with stats_path.open(encoding='utf-8-sig', newline='') as f:
                aggregate = next(row for row in csv.DictReader(f) if row['Name'] == 'Aggregated')
            with history_path.open(encoding='utf-8-sig', newline='') as f:
                history = [(float(row['Timestamp']), int(row['User Count']))
                           for row in csv.DictReader(f) if row['Name'] == 'Aggregated']
            timeline = sorted(set(t for t, _ in history))
            observed_users = max(u for _, u in history)
            full_load_t = [t for t, u in history if u >= USERS]
            full_load_span = max(full_load_t) - min(full_load_t) if full_load_t else 0
            gaps = [b - a for a, b in zip(timeline, timeline[1:])]
            max_gap = max(gaps, default=0)
            history_span = timeline[-1] - timeline[0]
            n = int(aggregate['Request Count'])
            failed = int(aggregate['Failure Count'])
            p95 = float(aggregate['95%'])
            summary.update(requests=n, failures=failed, failure_pct=round(100*failed/n, 4) if n else None,
                           avg_ms=float(aggregate['Average Response Time']), p95_ms=p95,
                           p99_ms=float(aggregate['99%']), requests_per_second=float(aggregate['Requests/s']),
                           observed_peak_users=observed_users, p95_target_ms=P95_TARGET_MS)
            max_ms = float(aggregate['Max Response Time'])
            timing_ok = (not watchdog_reason
                         and SECONDS-3 <= elapsed <= MAX_RUNTIME_SECONDS
                         and SECONDS-3 <= wall_elapsed <= MAX_RUNTIME_SECONDS
                         and history_span >= SECONDS-15
                         and len(timeline) >= 2
                         and max_gap <= MAX_HISTORY_GAP_SECONDS
                         and full_load_span >= SECONDS - USERS / RAMP - 25)
            summary.update(max_ms=max_ms, history_span_seconds=history_span,
                           max_history_gap_seconds=max_gap, full_load_span_seconds=full_load_span,
                           timing_ok=timing_ok, max_response_guard_ms=MAX_RESPONSE_MS)
            if rc == 0 and timing_ok and observed_users >= USERS and n > 0:
                summary['status'] = ('PASS' if failed == 0 and p95 < P95_TARGET_MS
                                     and max_ms <= MAX_RESPONSE_MS else 'FAIL')
        except (OSError, KeyError, ValueError, StopIteration, IndexError):
            print('LOAD_SUMMARY_INCOMPLETE: inspect raw Locust CSV files.')
        try:
            slow = [json.loads(line) for line in diag_path.read_text(encoding='utf-8').splitlines() if line.strip()]
            timed = [r for r in slow if r['app_ms'] is not None]
            diagnostic = {'slow_or_failed_requests': len(slow), 'with_app_timing': len(timed),
                          'max_app_ms': max((r['app_ms'] for r in timed), default=None),
                          'max_client_ms': max((r['client_ms'] for r in slow), default=None),
                          'slowest': sorted(slow, key=lambda r:r['client_ms'], reverse=True)[:8]}
            summary['diagnostic'] = diagnostic
            print('SLOW_DIAGNOSTIC=' + json.dumps(diagnostic), flush=True)
        except (OSError, ValueError, KeyError):
            print('SLOW_DIAGNOSTIC_UNAVAILABLE', flush=True)
        (output / 'load_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print('LOAD_RESULT=' + json.dumps(summary), flush=True)
        print('STATS_FILE=' + str(stats_path.resolve()), flush=True)
        print('SUMMARY_FILE=' + str((output / 'load_summary.json').resolve()), flush=True)
        return 0 if summary['status'] == 'PASS' else 2
    finally:
        try:
            session.post(HOST + '/api/logout', headers=origin, timeout=10,
                         allow_redirects=False)
        except requests.RequestException:
            print('Test session logout could not be confirmed.')
        session.close()


if __name__ == '__main__':
    raise SystemExit(main())
