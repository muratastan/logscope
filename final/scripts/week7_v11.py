"""V11: predeclared B2 transition candidate, real controlled HTTP, strict holdout.
Never fits to the exploratory 16-minute pilot. All run evidence remains local.
"""
from __future__ import annotations
import argparse,csv,hashlib,json,warnings
from datetime import datetime
from pathlib import Path
import joblib,numpy as np,sklearn
from sklearn.exceptions import InconsistentVersionWarning
from threadpoolctl import threadpool_limits
from scripts.verify_live_runs import verify
from scripts.prepare_locust_dataset import transform
from scripts.verify_week3_acceptance import check
from backend.research_training import train_and_report,load_events,build_windows,_compute_signals,_stats

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/hafta07_10/v11'
MODELS=ROOT/'models/hafta7_v11'
REFERENCE=ROOT/'reports/hafta6_quick_pilot/offline_reference_model/research_week6.joblib'

def save(name,value):
    OUT.mkdir(parents=True,exist_ok=True)
    p=OUT/name;t=p.with_suffix('.tmp')
    t.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8');t.replace(p)

def strict_prepare(source):
    source=Path(source).resolve();integrity=verify(source)
    if not integrity['passed'] or integrity['run_count']!=40 or integrity['seed_count']!=5:
        raise ValueError('Exactly 40 verified source runs required (8 scenarios x 5 seeds)')
    with source.open(encoding='utf-8-sig',newline='') as f:cases=list(csv.DictReader(f))
    spans=sorted((float(r['start_unix']),float(r['finish_unix'])) for r in cases)
    if any(a[1]>b[0] for a,b in zip(spans,spans[1:])):
        raise ValueError('Overlapping runs')
    bounds={(int(r['seed']),r['scenario']):(float(r['start_unix']),float(r['finish_unix'])) for r in cases}
    for r in cases:
        p=Path(r['log_file'])
        if not p.is_absolute():p=source.parent/p
        if not p.with_name(p.stem+'_stats.csv').is_file():
            raise ValueError('Original Locust statistics CSV missing')
    d=transform(source,OUT/'prepared')
    p=Path(d['manifest']);strict=p.with_name('strict_minute_manifest.csv')
    with p.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
    excluded=0
    for row in rows:
        lo,hi=bounds[(int(row['seed']),row['scenario_code'])]
        t=datetime.fromisoformat(row['minute_start_utc'].replace('Z','+00:00')).timestamp()
        if row['split']=='excluded' or not(lo<=t and t+60<=hi):
            row['split']='excluded';row['ambiguous']='true';excluded+=1
    with strict.open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    gate=check(strict,events_path=d['jsonl'])
    gate.update(excluded_boundary_or_mixed_minutes=excluded,original_capture_integrity=integrity)
    gate.pop('manifest',None);gate.pop('events_file',None)
    # Verify each seed is entirely in exactly one split, all scenarios present.
    active=[r for r in rows if r['split']!='excluded']
    seed_splits={s:{r['split'] for r in active if int(r['seed'])==s} for s in gate['seeds']}
    seed_scenarios={s:{r['scenario_code'] for r in active if int(r['seed'])==s} for s in gate['seeds']}
    gate['seed_split_integrity']=all(len(v)==1 for v in seed_splits.values()) and all(len(v)==8 for v in seed_scenarios.values())
    split_seed_counts={p:sum(v=={p} for v in seed_splits.values()) for p in ('train','validation','test')}
    gate['split_seed_counts']=split_seed_counts
    gate['passed']=bool(gate['passed'] and gate['seed_split_integrity'] and split_seed_counts=={'train':3,'validation':1,'test':1})
    save('data_gate.json',gate)
    if not gate['passed']:raise ValueError('Full-minute data gate not met')
    return Path(d['jsonl']),strict,gate

def load_reference():
    if not REFERENCE.is_file():raise FileNotFoundError('Trusted local V10 reference artifact missing')
    with warnings.catch_warnings():
        warnings.simplefilter('error',InconsistentVersionWarning)
        return joblib.load(REFERENCE)

def compare_v10(data,labels,ref):
    buckets,truth,_=load_events(data,labels)
    rows,X,_=build_windows(buckets,truth,common_routes=ref['common_routes'],use_session_history=ref.get('version')=='week6-v2')
    signals=_compute_signals(ref,X,rows)
    ids=[i for i,r in enumerate(rows) if r['split']=='test']
    y=np.array([rows[i]['label'] for i in ids],dtype=int);scores=signals['conditions']['B2'][ids]
    return {'status':'COMPLETE','threshold':.825,'test_metrics':_stats(y,(scores>.825).astype(int),scores),
            'artifact_sha256':hashlib.sha256(REFERENCE.read_bytes()).hexdigest(),'scope':'Same new held-out chronological seed as V11'}

def run(capture,prepare_only=False):
    OUT.mkdir(parents=True,exist_ok=True)
    if (OUT/'acceptance.json').exists():
        prior=json.loads((OUT/'acceptance.json').read_text(encoding='utf-8'))
        if prior.get('test_metrics') is not None or (OUT/'selected_model/heldout_predictions.csv').exists():
            raise SystemExit('Test already opened. Preserve results; use new independent data for another candidate.')
    report={'status':'NOT_PASSED','data_gate':{'passed':False},'test_metrics':None,'v10_comparison':{'status':'NOT_RUN'},
            'protocol':'V11 transition B2 predeclared; normal train, normal validation threshold, chronological held-out seed',
            'limitations':'Controlled local HTTP labels, not independently verified external attacks. No post-hoc threshold changes.'}
    save('acceptance.json',report)
    try:
        data,labels,gate=strict_prepare(Path(capture)/'locust_runs_manifest.csv')
        report['data_gate']=gate
        if prepare_only:
            report['status']='DATA_READY_NOT_TRAINED';save('acceptance.json',report);print(json.dumps(report,indent=2,ensure_ascii=False));return 0
        ref=load_reference()
        with threadpool_limits(1):
            trained=train_and_report(data,labels,OUT/'selected_model',MODELS,seed=42,transition_candidate=True)
        m=trained['results_test_only']['B2'];report['test_metrics']=m
        report['runtime']={'scikit_learn':sklearn.__version__,'numpy':np.__version__,'joblib':joblib.__version__}
        report['artifact_sha256']=hashlib.sha256((MODELS/'research_week6.joblib').read_bytes()).hexdigest()
        report['input_sha256']=trained['input_sha256'];report['scenario_breakdown']=trained['scenario_breakdown_test_only']
        save('acceptance.json',report)
        with threadpool_limits(1):report['v10_comparison']=compare_v10(data,labels,ref)
        tp,fp,fn,tn=[int(m[k]) for k in ('tp','fp','fn','tn')]
        passed=tp+fn>0 and tn+fp>0 and 2*tp/(2*tp+fp+fn)>=.8 and fp/(fp+tn)<=.05
        report['status']='PASS_CONTROLLED_HTTP' if passed else 'TARGET_NOT_MET'
    except Exception as e:
        report['status']='BLOCKED_OR_FAILED';report['error_type']=type(e).__name__
        print('V11 gate blocked:',type(e).__name__)
    save('acceptance.json',report);print(json.dumps(report,ensure_ascii=False,indent=2))
    return 0 if report['status']=='PASS_CONTROLLED_HTTP' else 2

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--capture-dir',default=str(ROOT/'reports/hafta3_4_kapanis/full_capture'))
    p.add_argument('--prepare-only',action='store_true')
    a=p.parse_args();raise SystemExit(run(a.capture_dir,a.prepare_only))
