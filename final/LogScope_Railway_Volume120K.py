"""LogScope volume stage 1: verified historical controlled HTTP events.
Adds 114,040 unique events to the already verified 5,960-event workspace.
Serial bounded uploads, verified persisted counters, one completed V11 job
before next upload. Never retries an uncertain POST automatically.
No model training, deletes, redeploys, raw body printing or database credentials.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path

HOST = 'https://logscope.example.invalid'
COOKIE = 'logscope_mvp_session'
SOURCE = Path('reports/hafta07_10/v11/prepared/locust_labeled_events.jsonl')
PREFIX_SHA = 'e20320082bebbf65eb834c047b485a906505c6821139a4f37eb7d27b139069e2'
BASE = 5960
TARGET = 120000
ADD = TARGET - BASE
BASE_FILENAME = 'LogScope_Railway_Ilk_Test_33_Dakika.jsonl'
SIZES = (10000, 20000, 20000, 20000, 20000, 20000, 4040)
ENDPOINTS = ('/api/dashboard', '/api/alarms', '/api/traffic/windows', '/api/data-quality', '/api/health')

class Stop(Exception):
    pass


def prepare(source):
    digest = hashlib.sha256()
    chunks = []
    ids = set()
    with Path(source).open('rb') as f:
        for idx, n in enumerate(SIZES, 1):
            lines = []
            for _ in range(n):
                line = f.readline()
                if not line:
                    raise Stop('Source has fewer than 114040 records.')
                line = line.rstrip(b'\r\n') + b'\n'
                try:
                    obj = json.loads(line)
                    uid = obj['event_uid']
                    if not isinstance(uid, str) or uid in ids:
                        raise ValueError()
                except (ValueError, KeyError, TypeError):
                    raise Stop('Invalid/duplicate source UID. Nothing uploaded.')
                ids.add(uid)
                digest.update(line)
                lines.append(line)
            raw = b''.join(lines)
            sha = hashlib.sha256(raw).hexdigest()
            chunks.append({'index': idx, 'records': n, 'sha256': sha,
                           'filename': f'logscope_volume120k_{idx:02d}_{sha[:12]}.jsonl',
                           'data': raw})
    if len(ids) != ADD or digest.hexdigest() != PREFIX_SHA:
        raise Stop('Source prefix differs from verified V11 archive. Nothing uploaded; send only this error.')
    return chunks


def safe_meta(c):
    return {k: v for k, v in c.items() if k != 'data'}


def verified(row, expected):
    return (row.get('persisted_events') == expected and row.get('accepted') == expected
            and row.get('reported_accepted') == expected and row.get('rejected') == 0
            and row.get('counter_mismatch') is False)


def inspect_batches(payload, chunks):
    """Accept only original baseline and a contiguous prefix of verified batches."""
    rows = payload.get('batches', [])
    if not isinstance(rows, list):
        raise Stop('Unexpected batch response.')
    initial = [r for r in rows if r.get('filename') == BASE_FILENAME and verified(r, BASE)]
    if len(initial) != 1:
        raise Stop('Original verified 5960-event batch not found; no upload.')
    known = {c['filename']: c for c in chunks}
    existing = {}
    for row in rows:
        name = row.get('filename')
        if name in known:
            if name in existing or not verified(row, known[name]['records']):
                raise Stop('A volume batch is duplicated or has unexpected persisted counters; do not retry blindly.')
            existing[name] = row
    seen_gap = False
    for c in chunks:
        if c['filename'] not in existing:
            seen_gap = True
        elif seen_gap:
            raise Stop('Non-contiguous volume batch history; inspect manually.')
    expected = BASE + sum(known[name]['records'] for name in existing)
    if payload.get('eventCount') != expected:
        raise Stop(f'Unexpected workspace event count; expected {expected}, got {payload.get("eventCount")}. No upload.')
    return existing, expected


def save(path, obj):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=True), encoding='utf-8')
    tmp.replace(path)


def main():
    import getpass
    import requests
    parser = argparse.ArgumentParser(description='Verified first Railway volume stage: 120000 total logs')
    parser.add_argument('--railway-env', action='store_true')
    parser.add_argument('--source', type=Path, default=SOURCE)
    args = parser.parse_args()
    print('Target:', HOST)
    print('Stage: 5960 -> 120000 total events; up to 20000 per upload; sequential V11 analysis.')
    print('This writes test log batches and new analysis/alarms into your authorized workspace. No deletes.')
    print('Monitor Railway API/worker/DB RAM, storage, remaining credit and service health. Do not run concurrent tests/imports.')
    try:
        chunks = prepare(args.source)
    except FileNotFoundError:
        print('VOLUME_STOP: verified source not found:', args.source)
        return 2
    except Stop as e:
        print('VOLUME_STOP:', e)
        return 2
    print('SOURCE_VERIFIED=', ADD, 'unique historical HTTP records; SHA-256 matched.', sep='')
    if args.railway_env:
        email = os.environ.pop('LOGSCOPE_ADMIN_EMAIL', '').strip()
        password = os.environ.pop('LOGSCOPE_ADMIN_PASSWORD', '')
        if not email or not password:
            print('VOLUME_STOP: Railway credentials unavailable.')
            return 2
    else:
        email = input('LogScope email: ').strip()
        password = getpass.getpass('LogScope password (hidden): ')
    session = requests.Session()
    session.headers.update({'Origin': HOST})
    out = Path('reports/hafta07_10/railway_volume/120000') / datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    out.mkdir(parents=True, exist_ok=False)
    report = {'target_event_count': TARGET, 'baseline_event_count': BASE, 'source_prefix_sha256': PREFIX_SHA,
              'source_kind': 'historical_controlled_django_locust_http_replay',
              'batch_manifest': [safe_meta(c) for c in chunks], 'verified_batches': [], 'status': 'INCOMPLETE'}
    summary = out / 'volume_summary.json'
    save(summary, report)
    logged_in = False
    started = time.monotonic()

    def api(method, path, timeout=30, **kwargs):
        try:
            r = session.request(method, HOST + path, timeout=timeout, allow_redirects=False, **kwargs)
        except requests.RequestException:
            raise Stop(f'{method} {path}: connection/timeout. If an upload was in progress, commit is uncertain; no automatic retry.') from None
        if r.status_code != 200:
            raise Stop(f'{method} {path}: HTTP {r.status_code}; no automatic retry.')
        try:
            v = r.json()
        except ValueError:
            raise Stop(f'{path}: invalid JSON response.') from None
        if not isinstance(v, dict):
            raise Stop(f'{path}: unexpected JSON type.')
        return v

    def wait_job(bid):
        deadline = time.monotonic() + 600
        last_status = None
        while time.monotonic() < deadline:
            v = api('GET', '/api/analysis-jobs')
            if v.get('enabled') is not True:
                raise Stop('Automatic analysis disabled.')
            jobs = [j for j in v.get('jobs', []) if j.get('batch_id') == bid]
            if len(jobs) > 1:
                raise Stop(f'Unexpected multiple jobs for batch {bid}.')
            if jobs:
                j = jobs[0]
                if j.get('model_variant') != 'v11_live':
                    raise Stop(f'Unexpected model variant in batch {bid}.')
                status = j.get('status')
                if status != last_status:
                    print(f'WORKER batch={bid} status={status}', flush=True)
                    last_status = status
                if status == 'done':
                    if not j.get('analysis_id') or j.get('error_code'):
                        raise Stop(f'Job done but evidence invalid for batch {bid}.')
                    return {k: j.get(k) for k in ('id', 'batch_id', 'model_variant', 'status', 'attempts', 'analysis_id', 'error_code', 'created_at', 'updated_at')}
                if status not in ('pending', 'running', 'processing', 'queued', 'retry'):
                    raise Stop(f'V11 job stopped with status {status} for batch {bid}.')
            time.sleep(5)
        raise Stop(f'V11 job not completed within 600s for batch {bid}. No further upload.')

    try:
        try:
            api('POST', '/api/login', timeout=15, json={'email': email, 'password': password})
        finally:
            del password
        logged_in = bool(session.cookies.get(COOKIE))
        if not logged_in:
            raise Stop('Missing authenticated session.')
        who = api('GET', '/api/session')
        if who.get('workspace_id') != 1 or who.get('workspace_role') != 'owner':
            raise Stop('Expected owner of workspace 1. No upload.')
        if api('GET', '/api/analysis-jobs').get('enabled') is not True:
            raise Stop('Automatic analysis disabled.')
        existing, count = inspect_batches(api('GET', '/api/batches'), chunks)
        report['start_event_count'] = count
        print(f'PREFLIGHT_COUNTS={{"event_count": {count}, "verified_volume_batches": {len(existing)}}}', flush=True)
        print('Check all services, disk/storage and credit before authorizing this write test.')
        if input('Confirm these test uploads and resource headroom (YES): ').strip() != 'YES':
            raise Stop('Operator did not confirm.')
        # Validate earlier successful batches again, including any committed before a lost response.
        for c in chunks:
            name, n = c['filename'], c['records']
            upload_seconds = None
            if name in existing:
                row = existing[name]
                print(f'RESUME batch={row["id"]} records={n}; no re-upload.', flush=True)
            else:
                # Check that no concurrent upload changed the workspace since the last checkpoint.
                old, before = inspect_batches(api('GET', '/api/batches'), chunks)
                if before != count or name in old:
                    raise Stop('Workspace changed during run. Inspect before continuing.')
                print(f'UPLOAD {c["index"]}/{len(chunks)} records={n} bytes={len(c["data"])}', flush=True)
                t = time.monotonic()
                receipt = api('POST', '/api/ingest', timeout=120,
                              files={'file': (name, c['data'], 'application/x-ndjson')})
                upload_seconds = round(time.monotonic() - t, 3)
                if (receipt.get('ok') is not True or receipt.get('accepted') != n
                        or receipt.get('rejected') != 0 or not receipt.get('batch')):
                    raise Stop('Upload receipt differs from planned counts. No further upload.')
                current, new_count = inspect_batches(api('GET', '/api/batches'), chunks)
                row = current.get(name)
                if not row or row.get('id') != receipt['batch'] or new_count != count + n:
                    raise Stop('Persisted batch/count differs from receipt. No further upload.')
                count = new_count
                existing = current
            bid = row['id']
            job = wait_job(bid)
            # Re-read DB-backed counts after the worker finishes.
            current, actual_count = inspect_batches(api('GET', '/api/batches'), chunks)
            if actual_count != count or current.get(name, {}).get('id') != bid:
                raise Stop('Workspace changed during V11 job. No further upload.')
            report['verified_batches'].append(dict(safe_meta(c), batch_id=bid, upload_seconds=upload_seconds, job=job))
            report['current_event_count'] = count
            save(summary, report)
            print(f'CHECKPOINT batch={bid} persisted={n} total={count} v11=done', flush=True)
            time.sleep(3)
        final_batches, final_count = inspect_batches(api('GET', '/api/batches'), chunks)
        if final_count != TARGET or len(final_batches) != len(chunks):
            raise Stop('Final count/batch gate failed.')
        quality = api('GET', '/api/data-quality', timeout=60)
        if quality.get('event_count') != TARGET or quality.get('unique_uids') != TARGET:
            # If aggregate cache from previous revision is transiently stale, wait for its 30s TTL once.
            time.sleep(32)
            quality = api('GET', '/api/data-quality', timeout=60)
        if quality.get('event_count') != TARGET or quality.get('unique_uids') != TARGET:
            raise Stop('Final data-quality event/unique UID count does not equal 120000.')
        report['final_event_count'] = final_count
        report['final_unique_uids'] = quality['unique_uids']
        report['unique_utc_minute_keys'] = quality.get('unique_utc_minute_keys')
        report['completed_volume_v11_jobs'] = len(report['verified_batches'])
        # Sequential smoke measurements are NOT a concurrent load test or a p95 estimate.
        timings = {}
        for path in ENDPOINTS:
            t = time.monotonic()
            v = api('GET', path, timeout=60)
            timings[path] = round((time.monotonic() - t)*1000, 2)
            if path == '/api/alarms':
                report['final_alarm_total'] = v.get('total')
            time.sleep(1)
        report['single_request_smoke_ms'] = timings
        report['status'] = 'PASS'
        report['scope'] = '120k storage, unique UIDs, verified batch V11 jobs and sequential API smoke; not 20-user capacity, model accuracy or 1200-minute coverage.'
    except Stop as e:
        report['stop_reason'] = str(e)
        print('VOLUME_STOP:', e, flush=True)
    except KeyboardInterrupt:
        report['stop_reason'] = 'operator_interrupted; current upload may have committed'
        print('VOLUME_STOP: operator interrupted; reconcile before resuming.', flush=True)
    finally:
        report['elapsed_seconds'] = round(time.monotonic()-started, 2)
        save(summary, report)
        if logged_in:
            try:
                session.post(HOST + '/api/logout', timeout=10, allow_redirects=False)
            except requests.RequestException:
                pass
        session.close()
    compact = {k: v for k, v in report.items() if k not in ('batch_manifest', 'verified_batches')}
    print('VOLUME_RESULT=' + json.dumps(compact, ensure_ascii=True), flush=True)
    print('SUMMARY_FILE=' + str(summary.resolve()))
    return 0 if report['status'] == 'PASS' else 2

if __name__ == '__main__':
    raise SystemExit(main())
