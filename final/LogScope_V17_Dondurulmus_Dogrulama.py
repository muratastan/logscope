"""V17 frozen additional-host evaluation. Local trusted models only; no fit or retune.
Uses the same Organization Y weak labels and canonical format. Not independent attack truth.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, re, sys, tempfile, warnings
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zipfile import ZipFile
import joblib
import numpy as np
import sklearn
from sklearn.exceptions import InconsistentVersionWarning
from threadpoolctl import threadpool_limits
import LogScope_V17_Kalici_Davranis as v17
from LogScope_V17_Kalici_Davranis import v16

Y_MD5 = 'b1925ff7f043c391d501cfd404e0df10'
ACCESS = re.compile(r'/(?:[^/]+\.access_log(?:\.\d{4}_\d{2}_\d{2}(?:\.\d+)?)?|access\.log)$')
SOURCES = ('reference', 'replica')
SEED = 42


def load_json(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))


def check(condition, message):
    if not condition:
        raise ValueError(message)


def minute(s):
    dt = datetime.fromisoformat(s.replace('Z', '+00:00'))
    check(dt.utcoffset() is not None, 'UTC offset required')
    return math.floor(dt.timestamp()/60)


def ranked_hosts(archive):
    with archive.open('rb') as f:
        check(hashlib.file_digest(f, 'md5').hexdigest() == Y_MD5, 'Original Y archive MD5 mismatch')
    sizes = Counter()
    with ZipFile(archive) as z:
        for i in z.infolist():
            if not i.is_dir() and ACCESS.search(i.filename) and '/log/home/' in i.filename:
                sizes[i.filename.split('/')[3]] += i.file_size
    ranked = [k for k,_ in sorted(sizes.items(),key=lambda p:(p[1],p[0]))]
    check(len(ranked)>=12, 'Need 12 source vhosts')
    return {k: set(ranked[a:b]) for k,a,b in [('reference',0,4),('replica',4,8),('holdout',8,12)]}


def check_audit(path, expected_hosts, expected=None):
    a = load_json(path.with_suffix('.audit.json'))
    check(a['archive_md5']==Y_MD5, 'Audit archive mismatch')
    check(set(a['hosts'])==expected_hosts, 'Unexpected host ranks or overlap')
    check(len(a['hosts'])==4, 'Need four complete vhosts')
    if expected is not None:
        check(int(a['counts']['events'])==int(expected['events']), 'Audit event count mismatch')
        check(int(a['counts']['positive_events'])==int(expected['positive_rule_events']), 'Audit positive event count mismatch')
        check(sum(int(v['minutes']) for v in a['chronological_partitions'].values())==int(expected['minutes']), 'Audit minute count mismatch')
    return a


def load_models(run_dir, source_paths, expected_hosts):
    m = load_json(run_dir/'manifest.json')
    check(m['status']=='MEASURED_HISTORICAL_WEAK_LABELS', 'Incomplete source run')
    versions={'python':sys.version.split()[0], 'sklearn':sklearn.__version__,
              'numpy':np.__version__, 'joblib':joblib.__version__}
    check(m['versions']==versions, 'Run in the exact source Python/library environment; do not bypass')
    check(m['source_sha256']==v16.sha(v17.__file__) and m['v16_sha256']==v16.sha(v16.__file__), 'Source feature code changed')
    check(tuple(m['event_features'])==v17.EVENT_FEATURES and tuple(m['minute_features'])==v17.MINUTE_FEATURES, 'Source feature schema mismatch')
    models={}
    for name in SOURCES:
        p=source_paths[name]
        cohort=m['cohorts'][name]
        check(v16.sha(p)==cohort['sha256'], 'Source CSV hash mismatch: '+name)
        check_audit(p,expected_hosts[name],cohort)
        matches=[r for r in m['runs'] if r['experiment']==name+'_local' and int(r['seed'])==SEED]
        check(len(matches)==1, 'Expected one frozen local seed42 model: '+name)
        r=matches[0]
        path=run_dir/f'{name}_local_seed_{SEED}.joblib'
        digest=v16.sha(path)
        check(digest==r['artifact_sha256'], 'Artifact hash mismatch: '+name)
        # Only load trusted files produced locally by this project's own V17 run.
        with warnings.catch_warnings():
            warnings.simplefilter('error', InconsistentVersionWarning)
            b=joblib.load(path)
        check(tuple(b['event_features'])==v17.EVENT_FEATURES and tuple(b['minute_features'])==v17.MINUTE_FEATURES, 'Artifact schema mismatch')
        check(b['metadata']['source_sha256']==cohort['sha256'] and b['metadata']['experiment']==r['experiment'], 'Artifact source mismatch')
        for k in ('train','calibration','seed','supervised_primary'):
            check(b['metadata'][k]==r[k], 'Artifact metadata mismatch: '+k)
        check(r['supervised_primary']=='S_event_all', 'Unexpected primary; preserve the seed42 experiment')
        models[name]=(b,r,digest)
    return m,models


def common_test(times, last_calibration):
    # Prespecified last 20% of observed target minutes, then enforce strict time order.
    i=np.arange(int(.8*len(times)),len(times))
    return i[times[i]>last_calibration]


def block_ci(y,pred,seed=42,iterations=500,block_size=60):
    # Nonoverlapping blocks of observed minutes (not necessarily contiguous clock time).
    c=2*y.astype(int)+pred.astype(int)
    blocks=np.array([np.bincount(c[i:i+block_size],minlength=4) for i in range(0,len(c),block_size)])
    if len(blocks)<5: return None
    rng=np.random.default_rng(seed)
    vals=[]
    for _ in range(iterations):
        tn,fp,fn,tp=blocks[rng.integers(0,len(blocks),len(blocks))].sum(axis=0)
        if tn+fp and tp+fn:
            vals.append([2*tp/max(1,2*tp+fp+fn),fp/(tn+fp)])
    if len(vals)<iterations*.9: return None
    q=np.quantile(vals,[.025,.975],axis=0)
    return {'f1_ci95_low':float(q[0,0]),'f1_ci95_high':float(q[1,0]),
            'fpr_ci95_low':float(q[0,1]),'fpr_ci95_high':float(q[1,1])}


def evaluate(b,d,idx,name):
    y=d['y'][idx]
    check(np.min(np.bincount(y,minlength=2))>=10, 'Both target classes need at least 10 minutes')
    scores=v17.all_scores(b['model'],d,idx)
    check(set(scores)==set(b['thresholds']), 'Threshold schema mismatch')
    rows=[]
    for k,s in scores.items():
        th=float(b['thresholds'][k])
        check(np.isfinite(s).all() and np.isfinite(th), 'Nonfinite score or threshold')
        metric=v16.metrics(y,s,th)
        ci=block_ci(y,s>th)
        if ci is None: ci={k:None for k in ('f1_ci95_low','f1_ci95_high','fpr_ci95_low','fpr_ci95_high')}
        rows.append({'source':name,'target':'holdout_ranks_9_12','seed':SEED,'model':k,
                     'primary':k in ('S_event_all','N_hybrid'),**metric,**ci})
    return rows


def run(a):
    out=a.out.resolve()
    check(not out.exists() or not any(out.iterdir()), 'Output directory not empty')
    check(out!=a.run_dir.resolve(), 'Never overwrite source run')
    out.mkdir(parents=True,exist_ok=True)
    mp=out/'manifest.json'
    mp.write_text('{"status":"STARTED_NOT_VERIFIED"}',encoding='utf-8')
    hosts=ranked_hosts(a.archive)
    paths={'reference':a.reference,'replica':a.replica}
    m,models=load_models(a.run_dir,paths,hosts)
    check_audit(a.target,hosts['holdout'])
    target_sha=v16.sha(a.target)
    check(target_sha not in [m['cohorts'][k]['sha256'] for k in SOURCES], 'Target equals source')
    latest=max(minute(r['calibration']['end']) for _,r,_ in models.values())
    d=v17.read_cohort(a.target)
    check(d['audit']['sha256']==target_sha, 'Target changed during preparation')
    check_audit(a.target,hosts['holdout'],d['audit'])
    idx=common_test(d['times'],latest)
    check(len(idx)>=100,'Insufficient post-calibration target minutes; no alternate split selected')
    check(np.min(np.bincount(d['y'][idx],minlength=2))>=10,'Insufficient target classes; no alternate split selected')
    rows=[]
    for name,(b,r,digest) in models.items():
        rows.extend(evaluate(b,d,idx,name))
        # Detect accidental mutation of stored model; no save or refit ever.
        check(v16.sha(a.run_dir/f'{name}_local_seed_{SEED}.joblib')==digest,'Source artifact changed')
    v16.write_csv(out/'frozen_metrics.csv',rows)
    primary=[r for r in rows if r['primary'] and r['model']=='S_event_all']
    manifest={'status':'MEASURED_ADDITIONAL_HOSTS_WEAK_LABELS','seed':SEED,
              'archive_md5':Y_MD5,'host_ranks':{'reference':[1,4],'replica':[5,8],'holdout':[9,12]},
              'source_host_groups_disjoint_from_target':True,
              'source_manifest_sha256':v16.sha(a.run_dir/'manifest.json'),
              'source_artifacts':{name:digest for name,(_,_,digest) in models.items()},
              'target':d['audit'],'test':v16.describe(d,idx),
              'latest_source_calibration_end':v16.utc_minute(latest),
              'all_observed_target_minutes':len(d['times']),
              'last_20pct_minutes':len(d['times'])-int(.8*len(d['times'])),
              'excluded_temporally_overlapping_test_minutes':len(d['times'])-int(.8*len(d['times']))-len(idx),
              'supervised_target_passes':sum(r['both_targets'] for r in primary),
              'supervised_target_total':len(primary),
              'versions':m['versions'],'script_sha256':v16.sha(__file__),
              'limitations':['Same Organization Y and source weak YAML labels. Not independent attack ground truth.',
                'Additional hosts disjoint from V17 training cohorts; earlier investigations may have inspected them.',
                'Fixed source model and thresholds; no target fitting or threshold tuning; no best-source selection.',
                'Observed-minute bootstrap intervals are exploratory; shared hosts and time correlations remain.',
                'Response-size proxy dependence remains; no proof of operational attack detection.',
                'Canonical audits and checksums check consistency, not expert label correctness.',
                'No product deployment and no raw records or event predictions exported.']}
    mp.write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    for r in rows:
        if r['primary']:
            print(r['source'],r['model'],'F1',round(r['f1'],4),'FPR',round(r['fpr'],4),'both',r['both_targets'],flush=True)
    print('V17_FROZEN_COMPLETE',out,flush=True)


def selftest():
    check(np.array_equal(common_test(np.arange(1000),850),np.arange(851,1000)), 'Time filter')
    y=np.tile(np.array([0,1],dtype=np.int8),500)
    ci=block_ci(y,y.astype(bool))
    check(ci['f1_ci95_low']==1 and ci['fpr_ci95_high']==0, 'Bootstrap check')
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for j in range(2):
            f=root/f'c{j}.csv'
            with f.open('w',newline='',encoding='utf-8') as fh:
                w=csv.writer(fh)
                w.writerow(['event_id','timestamp','client_id','request_target','response_bytes','is_anomaly'])
                for t in range(600):
                    y=int(t%3==0)
                    for k in range(8 if y else 4):
                        w.writerow([f'{j}-{t}-{k}',datetime.fromtimestamp((1000000+1000*j+t)*60+k,timezone.utc).isoformat(),
                                    'repeat' if y else f'client-{k}', '/a' if y else f'/b/{k}', 100 if y else 2000,y])
        d=v17.read_cohort(root/'c0.csv')
        rows=[]
        r=v17.experiment('reference_local',d,d,*v16.partitions(d),42,root,rows)
        artifact=root/'reference_local_seed_42.joblib'
        b=joblib.load(artifact)
        before=v16.sha(artifact)
        tgt=v17.read_cohort(root/'c1.csv')
        idx=common_test(tgt['times'],minute(r['calibration']['end']))
        rr=evaluate(b,tgt,idx,'reference')
        check(len(rr)==10 and all(sum(row[k] for k in ('tn','fp','fn','tp'))==len(idx) for row in rr),'Frozen score coverage')
        check(v16.sha(artifact)==before,'Artifact mutation')
    print('V17_FROZEN_SELFTEST_OK (synthetic mechanics only)')


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('archive','reference','replica','target','run-dir','out'):
        p.add_argument('--'+k,type=Path)
    p.add_argument('--selftest',action='store_true')
    a=p.parse_args()
    with threadpool_limits(1):
        if a.selftest:selftest()
        elif all(getattr(a,k) for k in ('archive','reference','replica','target','run_dir','out')):run(a)
        else:p.error('All input paths required, or --selftest')
