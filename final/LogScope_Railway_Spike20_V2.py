"""Bounded, authenticated, read-only 5-to-20-to-5-user spike test for the owner's LogScope deployment.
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
RAMP = 10
SECONDS = 170
P95_TARGET_MS = 800
MAX_RUNTIME_SECONDS = 200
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
    from locust import HttpUser, LoadTestShape, between, events, task
    import random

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

    class SpikeShape(LoadTestShape):
        def tick(self):
            if _stopping:
                return None
            t = self.get_run_time()
            if t < 45:
                return (5, 2)
            if t < 110:
                return (USERS, RAMP)
            if t < SECONDS:
                return (5, 10)
            return None

    # A phase metric uses actual per-request Locust response times, not averages
    # of rolling percentiles. Boundary-spanning requests use completion phase.
    from collections import Counter
    import json
    from pathlib import Path
    _phase = {name: {'hist': Counter(), 'failures': 0}
              for name in ('baseline', 'spike', 'recovery')}

    @events.request.add_listener
    def phase_measurement(request_type, name, response_time, response_length,
                          exception=None, **kwargs):
        if _env is None or _env.shape_class is None:
            return
        t = _env.shape_class.get_run_time()
        if t < 10 or 45 <= t < 52 or 110 <= t < 117 or t >= SECONDS:
            return
        phase = 'baseline' if t < 45 else 'spike' if t < 110 else 'recovery'
        _phase[phase]['hist'][int(round(response_time))] += 1
        _phase[phase]['failures'] += int(exception is not None)

    @events.quitting.add_listener
    def write_phase_metrics(environment, **kwargs):
        path = os.environ.get('LOGSCOPE_SPIKE_PHASE_FILE')
        if not path:
            return
        import math
        result = {}
        for phase, data in _phase.items():
            n = sum(data['hist'].values())
            rank = math.ceil(n * .95)
            total = 0
            p95 = None
            for ms, count in sorted(data['hist'].items()):
                total += count
                if total >= rank:
                    p95 = ms
                    break
            result[phase] = {'requests': n, 'failures': data['failures'], 'p95_ms': p95}
        Path(path).write_text(json.dumps(result, indent=2), encoding='utf-8')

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
        if exception is not None or response_time > 3000:
            _bad += 1
        else:
            _bad = 0
        if status in (401, 403, 429, 503) or _bad >= 3:
            _stopping = True
            _env.process_exit_code = 2
            print('SPIKE_STOP: service limit or repeated errors/slow responses', flush=True)
            # Only LoadTestShape.tick owns shutdown. Do not call runner.quit here.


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

    parser = argparse.ArgumentParser(description='LogScope bounded Railway 5-to-20-to-5 spike test')
    parser.add_argument('--railway-env', action='store_true', help='Use credentials injected by railway run, without printing them')
    args = parser.parse_args()

    if importlib.util.find_spec('locust') is None or importlib.util.find_spec('requests') is None:
        print('Locust/requests missing in this venv. Install only the test dependencies: python -m pip install locust')
        return 2
    import requests

    print('Target: ' + HOST)
    print('Spike test: 5 users (45s), 20 users (65s), 5 users (60s); 10 users/s at transitions; read-only GETs.')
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
        root = Path('reports/hafta07_10/railway_spike_v2')
        previous = sorted(Path('reports/hafta07_10/railway_load_v2').glob('*/load_summary.json'), reverse=True)
        try:
            prior = json.loads(previous[0].read_text(encoding='utf-8'))
            prior_ok = (prior['status'] == 'PASS' and prior['target'] == HOST
                        and prior['planned_users'] == USERS and prior['event_count'] == counts['event_count'])
        except (OSError, KeyError, ValueError, IndexError, TypeError):
            prior_ok = False
        if not prior_ok:
            print('PREFLIGHT_STOP: passing 20-user evidence on same data required.')
            return 2
        if input('Confirm healthy services, sufficient credit/RAM and no other test (YES): ').strip().upper() != 'YES':
            print('PREFLIGHT_STOP: operator did not confirm.')
            return 2
        output = root / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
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
        child_env['LOGSCOPE_SPIKE_PHASE_FILE'] = str((output / 'phase_metrics.json').resolve())
        print('OUTPUT_DIR=' + str(output.resolve()), flush=True)
        cmd = [sys.executable, '-m', 'locust', '-f', str(Path(__file__).resolve()),
               '--headless', '--host', HOST,
               '--csv', str(output / 'spike'), '--csv-full-history', '--only-summary',
               '--html', str(output / 'spike.html'), '--stop-timeout', '10']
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
            print('SPIKE_WATCHDOG_STOP=' + watchdog_reason, flush=True)
        stats_path = output / 'spike_stats.csv'
        history_path = output / 'spike_stats_history.csv'
        summary = dict(counts, target=HOST, planned_users=USERS, planned_seconds=SECONDS,
                       spawn_rate=RAMP, planned_profile=[{'seconds':45,'users':5},{'seconds':65,'users':USERS},{'seconds':60,'users':5}], elapsed_seconds=round(elapsed, 2), locust_exit_code=rc,
                       status='INCOMPLETE', wall_elapsed_seconds=round(wall_elapsed, 2),
                       watchdog_reason=watchdog_reason, max_allowed_elapsed_seconds=MAX_RUNTIME_SECONDS,
                       windows_idle_sleep_guard=awake)
        try:
            with stats_path.open(encoding='utf-8-sig', newline='') as f:
                rows = list(csv.DictReader(f))
                aggregate = next(row for row in rows if row['Name'] == 'Aggregated')
                endpoint_p95 = {row['Name']: float(row['95%']) for row in rows
                                if row['Type'] == 'GET' and int(row['Request Count']) > 0}
                endpoint_complete = set(endpoint_p95) == {p for p, _ in ENDPOINTS}
            with history_path.open(encoding='utf-8-sig', newline='') as f:
                history = [(float(row['Timestamp']), int(row['User Count']))
                           for row in csv.DictReader(f) if row['Name'] == 'Aggregated']
            timeline = sorted(set(t for t, _ in history))
            observed_users = max(u for _, u in history)
            start = timeline[0]
            # Require evidence of all three stages, including sustained recovery.
            # CSV time origin may be slightly displaced from shape start.
            stage_spans = {}
            for stage, lo, hi, users in [('baseline', 8, 43, 5), ('spike', 53, 108, USERS), ('recovery', 118, 168, 5)]:
                selected = [t for t, u in history if lo <= t-start <= hi and u == users]
                stage_spans[stage] = max(selected)-min(selected) if selected else 0
            full_load_span = stage_spans['spike']
            phase_ok = stage_spans['baseline'] >= 25 and stage_spans['spike'] >= 45 and stage_spans['recovery'] >= 40
            phase_metrics = json.loads((output / 'phase_metrics.json').read_text(encoding='utf-8'))
            phase_performance_ok = all(phase_metrics[name]['requests'] > 0 and
                                       phase_metrics[name]['failures'] == 0 and
                                       phase_metrics[name]['p95_ms'] is not None and
                                       phase_metrics[name]['p95_ms'] < P95_TARGET_MS
                                       for name in ('baseline', 'spike', 'recovery'))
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
                         and phase_ok)
            summary.update(max_ms=max_ms, history_span_seconds=history_span,
                           max_history_gap_seconds=max_gap, full_load_span_seconds=full_load_span,
                           timing_ok=timing_ok, max_response_guard_ms=MAX_RESPONSE_MS)
            summary.update(endpoint_p95_ms=endpoint_p95, endpoint_complete=endpoint_complete, phase_spans_seconds=stage_spans, phase_metrics=phase_metrics, phase_performance_ok=phase_performance_ok)
            if rc == 0 and timing_ok and observed_users >= USERS and n > 0:
                summary['status'] = ('PASS' if failed == 0 and p95 < P95_TARGET_MS
                                     and max_ms <= MAX_RESPONSE_MS and endpoint_complete and phase_performance_ok
                                     and all(v < P95_TARGET_MS for v in endpoint_p95.values()) else 'FAIL')
        except (OSError, KeyError, ValueError, StopIteration, IndexError, TypeError):
            print('SPIKE_SUMMARY_INCOMPLETE: inspect raw Locust CSV files.')
        (output / 'spike_summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        print('SPIKE_RESULT=' + json.dumps(summary), flush=True)
        print('STATS_FILE=' + str(stats_path.resolve()), flush=True)
        print('SUMMARY_FILE=' + str((output / 'spike_summary.json').resolve()), flush=True)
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
