"""Exploratory scoring of actual Locust pilot captures with a fixed reference B2.
Never counts as full Week 3/6 acceptance. No tuning on pilot outcomes.
"""
from __future__ import annotations
import argparse, csv, json
from datetime import datetime, timezone
from pathlib import Path
from collections import Counter
from scripts.verify_live_runs import verify
from scripts.run_locust_matrix import SCENARIOS
from backend.research_training import CONDITIONS, predict_unlabeled, train_and_report

ROOT = Path(__file__).resolve().parents[1]

def complete_minute(value, start, finish):
    at = datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(timezone.utc).timestamp()
    return at >= start and at + 60 <= finish

def metrics(rows, name):
    counts = Counter((int(r['label']), int(r[name+'_alert'])) for r in rows)
    tn, fp, fn, tp = [counts[k] for k in [(0,0),(0,1),(1,0),(1,1)]]
    pos, neg = tp+fn, tn+fp
    return dict(tn=tn,fp=fp,fn=fn,tp=tp,
                f1=2*tp/(2*tp+fp+fn) if pos and neg else None,
                fpr=fp/neg if neg else None,
                recall=tp/pos if pos else None)

def run(capture_dir, out):
    capture_dir, out = Path(capture_dir).resolve(), Path(out).resolve()
    manifest = capture_dir/'locust_runs_manifest.csv'
    integrity = verify(manifest, require_full_matrix=False)
    with manifest.open(encoding='utf-8-sig',newline='') as f:
        cases=list(csv.DictReader(f))
    if (not integrity['passed'] or len(cases)!=8 or len({r['seed'] for r in cases})!=1
        or {r['scenario'] for r in cases}!=set(SCENARIOS)):
        raise ValueError('Complete verified eight-scenario, single-seed pilot required')
    # Refit the original frozen reference model using ONLY existing offline
    # training and validation splits. This avoids cross-version pickle errors.
    # Neither pilot events nor pilot labels enter this training function.
    out.mkdir(parents=True,exist_ok=True)
    data=ROOT/'datasets'/'ana'
    train_and_report(data/'logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl',
                     data/'logscope_ana_dakika_etiketleri.csv',out/'offline_reference',
                     out/'offline_reference_model',seed=42)
    model=out/'offline_reference_model'/'research_week6.joblib'
    kept=[]; details=[]
    for i, case in enumerate(cases):
        source=Path(case['log_file'])
        if not source.is_absolute(): source=capture_dir/source
        predfile=out/f'case_{i:02d}_scores.csv'
        audit=predict_unlabeled(source, model, predfile)
        with predfile.open(encoding='utf-8',newline='') as f: scored=list(csv.DictReader(f))
        good=[r for r in scored if complete_minute(r['minute_start_utc'],float(case['start_unix']),float(case['finish_unix']))]
        # Ground truth joined only after scoring. Discard boundary minutes.
        for row in good:
            kept.append({**row,'scenario':case['scenario'],'label':int(case['scenario'].startswith('anomaly_'))})
        details.append({'scenario':case['scenario'],'events':audit['input_events'],
                        'observed_full_minutes':len(good),'excluded_boundary_minutes':len(scored)-len(good),
                        'volume_shift_warning':audit['distribution_shift_warning']})
    if kept:
        with (out/'complete_minute_predictions.csv').open('w',encoding='utf-8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(kept[0]));w.writeheader();w.writerows(kept)
    result={'status':'EXPLORATORY_PILOT_ONLY','full_acceptance_passed':False,
            'model':'Original reference B0-B2, seed 42, fitted on offline simulation; not V9 Consensus',
            'observed_full_minutes':len(kept),'all_scenarios_have_full_minutes':all(d['observed_full_minutes'] for d in details),
            'capture_integrity':integrity,'scenarios':details,'metrics':{name:metrics(kept,name) for name in CONDITIONS},
            'limitations':['Only one traffic seed; small exploratory test; not an independent final benchmark.',
                           'Scenario labels describe controlled local conditions, not real-world attacks.',
                           'Partial boundary minutes excluded; minutes without requests are not evaluated.',
                           'Do not claim the 120000 HTTP/1200-minute/five-seed target or generalization from this pilot.']}
    (out/'quick_pilot_report.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(result,indent=2,ensure_ascii=False))
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture-dir',default=str(ROOT/'reports/hafta3_4_kapanis/pilot_2m_u2'))
    p.add_argument('--out',default=str(ROOT/'reports/hafta6_quick_pilot'))
    a=p.parse_args();run(a.capture_dir,a.out)
