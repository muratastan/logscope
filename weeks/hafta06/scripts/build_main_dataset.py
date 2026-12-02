"""Build the 5-seed, 8-scenario, 1200-minute *OFFLINE SIMULATED* main dataset.

This is a reproducible development fixture, NOT 120,000 observed HTTP requests.
The separate scripts.run_locust_matrix flow is required for real Django HTTP.
Model-ready privacy-allowlisted JSONL and separate minute-label manifest are
created with disjoint seeds: 3 train, 1 validation, 1 test.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import random

from backend.analysis import synthetic_windows, SCENARIOS
from backend.event_contract import valid_event

SEEDS = (11, 23, 42, 71, 97)
SCENARIO_SEQUENCES = {
    'normal_steady': [('/', '/catalog/', '/items/{id}/', '/forms/checkout/')],
    'normal_hourly_rise': [('/', '/search/', '/items/{id}/'), ('/', '/catalog/', '/search/')],
    'normal_campaign': [('/', '/catalog/', '/items/{id}/', '/catalog/')],
    'normal_route_mix': [('/', '/search/', '/items/{id}/'), ('/auth/login/', '/catalog/', '/items/{id}/'),
                         ('/', '/catalog/', '/forms/checkout/'), ('/', '/search/', '/catalog/')],
    'anomaly_5xx': [('/catalog/', '/testing/error/', '/testing/error/')],
    'anomaly_latency': [('/', '/testing/slow/', '/testing/slow/')],
    'anomaly_login_fail': [('/auth/login/', '/auth/login/', '/auth/login/')],
    'anomaly_rare_route': [('/', '/admin/export/', '/admin/export/', '/auth/login/')],
}


def _hash_file(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as handle:
        while part := handle.read(1024 * 1024):
            digest.update(part)
    return digest.hexdigest()


def generate(out_dir='datasets/ana', windows=1200, rate=105, min_events=120000, seeds=SEEDS):
    if len(seeds) != 5 or len(set(seeds)) != 5:
        raise ValueError('The project protocol requires exactly five different seeds')
    if windows < 1200 or windows % (5 * len(SCENARIOS)):
        raise ValueError('Window count must be >=1200 and divisible by 40 for balanced seed/scenario conditions')
    if rate < 90 or min_events < 120000:
        raise ValueError('The proposed minimum number of 120,000 events may not be reduced')
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    data_file = out / 'logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'
    manifest_file = out / 'logscope_ana_dakika_etiketleri.csv'
    seed_file = out / 'tohum_senaryo_ozeti.csv'
    base_time = datetime(2026, 10, 1, tzinfo=timezone.utc)
    per_seed = windows // 5
    per_scenario = per_seed // len(SCENARIOS)
    stats = Counter(); scenario_counts = Counter(); scenario_minutes = Counter()
    split_counts = Counter(); status_counts = Counter(); per_seed_counts = Counter()
    observed_uids = set()
    label_scenarios = defaultdict(set)
    with data_file.open('w', encoding='utf-8') as events, manifest_file.open('w', newline='', encoding='utf-8') as labels:
        writer = csv.writer(labels)
        writer.writerow(['minute_start_utc', 'scenario_code', 'ground_truth', 'split', 'seed', 'request_count', 'ambiguous'])
        for ix, seed in enumerate(seeds):
            split = 'train' if ix < 3 else ('validation' if ix == 3 else 'test')
            rng = random.Random(seed + 987654321)
            synthetic = synthetic_windows(per_seed, rate, seed)
            for i, template in enumerate(synthetic):
                scenario = template.scenario
                minute = base_time + timedelta(minutes=ix * per_seed + i)
                count = template.request_count
                session_count = max(4, min(count // 3, template.distinct_sessions))
                session_patterns = [rng.choice(SCENARIO_SEQUENCES[scenario]) for _ in range(session_count)]
                for j in range(count):
                    session_index = j % session_count
                    pattern = session_patterns[session_index]
                    route = pattern[(j // session_count) % len(pattern)]
                    # Small independent background activity prevents a simple
                    # scenario-specific route token from determining every label.
                    if rng.random() < .035:
                        route = rng.choice(('/', '/catalog/', '/search/', '/items/{id}/'))
                    status = 200
                    if route == '/testing/error/':
                        status = 503
                    elif scenario == 'anomaly_5xx' and rng.random() < .08:
                        status = 503
                    elif scenario == 'anomaly_login_fail' and route == '/auth/login/' and rng.random() < .85:
                        status = 401
                    elif rng.random() < .012:
                        status = 404
                    elif rng.random() < .003:
                        status = 500
                    duration = max(3., rng.gauss(92, 21))
                    if route == '/testing/slow/':
                        duration += rng.uniform(350, 880)
                    elif rng.random() < .025:
                        duration *= rng.uniform(1.8, 3.1)
                    # Constant synthetic times can be *used* as simulated time
                    # windows but are NOT real 20-hour observation evidence.
                    dt = minute + timedelta(seconds=(j + .5) * 60 / count)
                    event = {
                        'event_uid': f'of-{seed}-{i}-{j}',
                        'occurred_at': dt.isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
                        'http_method': 'POST' if route == '/forms/checkout/' else 'GET',
                        'route_template': route,
                        'status_code': status,
                        'duration_ms': round(duration, 3),
                        'session_ref': f'ofs-{seed}-{i}-{session_index}',
                        'schema_version': '1.0',
                    }
                    if valid_event(event) is None:
                        raise AssertionError(f'Unexpected invalid generated event at seed {seed}, minute {i}')
                    if event['event_uid'] in observed_uids:
                        raise AssertionError('UID collision')
                    observed_uids.add(event['event_uid'])
                    events.write(json.dumps(event, ensure_ascii=False, separators=(',', ':')) + '\n')
                    status_counts[status] += 1
                writer.writerow([minute.isoformat().replace('+00:00', 'Z'), scenario,
                                 'anomaly' if scenario.startswith('anomaly_') else 'normal',
                                 split, seed, count, 'false'])
                stats['events'] += count
                stats['minutes'] += 1
                scenario_counts[scenario] += count
                scenario_minutes[scenario] += 1
                split_counts[split] += 1
                per_seed_counts[seed] += count
                label_scenarios[split].add(scenario)
    if stats['events'] < min_events or stats['minutes'] < windows:
        raise RuntimeError(f'OFFLINE dataset missed the stated thresholds: {stats}')
    if any(label_scenarios[s] != set(SCENARIOS) for s in ('train', 'validation', 'test')):
        raise RuntimeError('Not all scenarios occur in every split')
    if any(scenario_minutes[s] != 5 * per_scenario for s in SCENARIOS):
        raise RuntimeError('Scenario imbalance')
    with seed_file.open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(['seed', 'split', 'windows', 'events', 'observed_real_http'])
        for i, seed in enumerate(seeds):
            w.writerow([seed, 'train' if i < 3 else ('validation' if i == 3 else 'test'), per_seed,
                        per_seed_counts[seed], 'false'])
    summary = {
        'dataset_id': 'LogScope-main-offline-v1',
        'source_type': 'OFFLINE_SIMULATION_NOT_REAL_HTTP',
        'actual_django_locust_http_requests': 0,
        'simulation_event_rows': stats['events'],
        'simulated_1min_windows': stats['minutes'],
        'real_observation_minutes': 0,
        'scenario_counts': dict(scenario_counts),
        'scenario_window_counts': dict(scenario_minutes),
        'seeds': list(seeds),
        'events_per_seed': {str(k): v for k, v in per_seed_counts.items()},
        'split_windows': dict(split_counts),
        'http_status_distribution_simulated': {str(k): v for k, v in status_counts.items()},
        'train_validation_test_protocol': '60/20/20 chronological, disjoint 3/1/1 seeds; no scenario/label/seed as model input',
        'files': {'events': data_file.name, 'minute_labels': manifest_file.name, 'seed_summary': seed_file.name},
        'sha256': {'events': _hash_file(data_file), 'minute_labels': _hash_file(manifest_file)},
        'live_dataset_requirement_satisfied': False,
        'live_requirement': 'Run real Django+Locust 8 scenarios x 5 seeds, >=120000 observed HTTP responses, >=1200 genuine unambiguous 1-minute windows',
        'privacy': 'Only event UID/time/method/route template/status/duration/synthetic session/scheme. No IP/body/token/password/raw query.',
        'limitations': ['No real HTTP requests were sent; dates/response times/session sequences are simulated.',
                        'Designed for reproducible pipeline tests, not a valid generalization or real intrusion detection claim.',
                        'Synthetic anomaly patterns are deliberately structured and may make certain models overperform.'],
    }
    (out / 'veri_karti_ve_kabul_ozeti.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
    return summary


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--out', default='datasets/ana')
    p.add_argument('--windows', type=int, default=1200)
    p.add_argument('--rate', type=int, default=105)
    a = p.parse_args()
    report = generate(out_dir=a.out, windows=a.windows, rate=a.rate)
    print(json.dumps(report, ensure_ascii=False, indent=2))

if __name__ == '__main__':
    main()
