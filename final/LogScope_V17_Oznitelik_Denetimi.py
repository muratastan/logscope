"""V17 metadata ablation, historical weak-rule evaluation only.
Reuses V17 definitions, chronology, classifier and V16 threshold protocol.
No new product model, no raw URL/client IDs, no writes to existing evidence.
"""
from __future__ import annotations
import argparse, csv, json, math, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import sklearn
from threadpoolctl import threadpool_limits
import LogScope_V17_Kalici_Davranis as v17
from LogScope_V17_Kalici_Davranis import v16

CONDITIONS = {'bytes_only': slice(0,2), 'shape_only': slice(2,8), 'metadata_only': slice(0,8)}


def read(path):
    digest = v16.sha(path)
    times, yy, xx = [], [], []
    seen = set()
    required = {'event_id','timestamp','client_id','request_target','response_bytes','is_anomaly'}
    with path.open(encoding='utf-8-sig',newline='') as f:
        rd = csv.DictReader(f)
        if not required.issubset(rd.fieldnames or []):
            raise ValueError('Canonical schema mismatch')
        for i,r in enumerate(rd,2):
            try:
                if not all(r[k] for k in ('event_id','client_id','request_target')):
                    raise ValueError('Missing event/client/path')
                uid = v16.token(r['event_id'])
                if uid in seen: raise ValueError('Duplicate UID')
                seen.add(uid)
                if r['is_anomaly'] not in ('0','1'): raise ValueError('Invalid label')
                dt = datetime.fromisoformat(r['timestamp'].replace('Z','+00:00'))
                if dt.utcoffset() is None: raise ValueError('Timezone required')
                b = r['response_bytes']; missing = b in ('','-')
                if not missing and not b.isdigit(): raise ValueError('Invalid size')
                xx.append([math.log1p(int(b)) if not missing else 0.,float(missing),*v17.shape(v17.safe_path(r['request_target']))])
                times.append(math.floor(dt.timestamp()/60)); yy.append(int(r['is_anomaly']))
            except (ValueError, TypeError, OverflowError, KeyError) as exc:
                raise ValueError(f'Invalid row {i}: {type(exc).__name__}') from None
            if (i-1)%100000==0: print(path.name,i-1,'events',flush=True)
    if not yy or digest!=v16.sha(path): raise ValueError('Empty or changed input')
    times = np.array(times,dtype=np.int64)
    order = np.argsort(times,kind='stable')
    times = times[order]
    x = np.asarray(xx,dtype=np.float32)[order]
    y = np.asarray(yy,dtype=np.int8)[order]
    t,start,count = np.unique(times,return_index=True,return_counts=True)
    if x.shape[1]!=len(v17.EVENT_META) or not np.isfinite(x).all(): raise ValueError('Bad features')
    return {'times':t,'y':np.maximum.reduceat(y,start),'start':start,'end':start+count,
            'event_x':x,'event_y':y,'audit':{'sha256':digest,'events':len(y),'minutes':len(t),'positive_events':int(y.sum()),'positive_minutes':int(np.maximum.reduceat(y,start).sum())}}


def fit(d, tr, va, seed):
    ts,_=v17.event_slice(d,tr)
    if min(np.bincount(d['event_y'][ts],minlength=2))<10: raise ValueError('Insufficient training classes')
    models={}
    for name,cols in CONDITIONS.items():
        m=v17.classifier(seed).fit(d['event_x'][ts,cols],d['event_y'][ts])
        s=score(m,d,va,cols)
        th=v16.supervised_threshold(s,d['y'][va])
        cal=v16.metrics(d['y'][va],s,th)
        if cal['fpr']>.05+1e-12: raise ValueError('Calibration FPR failure')
        models[name]=(m,th,cal)
    return models


def score(m,d,idx,cols):
    sl,starts=v17.event_slice(d,idx)
    return np.maximum.reduceat(m.predict_proba(d['event_x'][sl,cols])[:,1],starts)


def run(a):
    out=a.out
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()): raise ValueError('Output directory not empty')
    manifest=out/'manifest.json'
    manifest.write_text('{"status":"STARTED_NOT_VERIFIED"}',encoding='utf-8')
    d={'reference':read(a.reference)}
    if a.replica:
        d['replica']=read(a.replica)
        if d['reference']['audit']['sha256']==d['replica']['audit']['sha256']: raise ValueError('Same input')
    splits={k:v16.partitions(v) for k,v in d.items()}
    pairs=[(k,k) for k in d]
    if a.replica: pairs += [('reference','replica'),('replica','reference')]
    rows=[]; runs=[]; cache={}
    for source,target in pairs:
        src,tgt=d[source],d[target]
        te=splits[target][2]
        tr,va,_=splits[source] if source==target else v16.partitions(src,cutoff=tgt['times'][te[0]])
        if int(src['times'][va[-1]])>=int(tgt['times'][te[0]]): raise ValueError('Chronology violation')
        if min(np.bincount(tgt['y'][te],minlength=2))<10: raise ValueError('Insufficient test classes')
        key=(source,int(tr[-1]),int(va[-1]))
        if key not in cache: cache[key]=fit(src,tr,va,a.seed)
        models=cache[key]
        exp=source+'_local' if source==target else source+'_to_'+target
        runs.append({'experiment':exp,'train':v16.describe(src,tr),'calibration':v16.describe(src,va),'test':v16.describe(tgt,te)})
        for name,cols in CONDITIONS.items():
            m,th,cal=models[name]
            test=v16.metrics(tgt['y'][te],score(m,tgt,te,cols),th)
            row={'experiment':exp,'condition':name,'seed':a.seed,'calibration_f1':cal['f1'],'calibration_fpr':cal['fpr'],**test}
            rows.append(row)
            print(exp,name,'F1',round(test['f1'],4),'FPR',round(test['fpr'],4),flush=True)
    v16.write_csv(out/'audit_metrics.csv',rows)
    manifest.write_text(json.dumps({'status':'MEASURED_HISTORICAL_WEAK_LABELS','inputs':{k:v['audit'] for k,v in d.items()},'seed':a.seed,'versions':{'python':sys.version.split()[0],'sklearn':sklearn.__version__,'numpy':np.__version__},'code_sha256':v16.sha(__file__),'v17_sha256':v16.sha(v17.__file__),'v16_sha256':v16.sha(v16.__file__),'features':{k:list(v17.EVENT_META[s]) for k,s in CONDITIONS.items()},'runs':runs,'limitations':['Metadata-only diagnostic, not a production detector.','Known historical cohorts and rule-derived labels; not independently verified attacks.','A high score from metadata alone is evidence of proxy dependence risk, not proof of leakage or valid real attack detection.','Thresholds fit on source calibration only, no target test tuning.','No raw records or models exported.']},indent=2),encoding='utf-8')
    print('V17_METADATA_AUDIT_COMPLETE',out,flush=True)


def selftest():
    with tempfile.TemporaryDirectory() as td:
        p=Path(td); f=p/'data.csv'
        with f.open('w',encoding='utf-8',newline='') as fh:
            w=csv.writer(fh);w.writerow(['event_id','timestamp','client_id','request_target','response_bytes','is_anomaly'])
            for i in range(300):
                y=int(i%3==0)
                for j in range(5):
                    w.writerow([f'{i}-{j}',datetime.fromtimestamp((1000000+i)*60+j,timezone.utc).isoformat(),'anon','/page/long' if y else '/a',100 if y else 1000,y])
        run(argparse.Namespace(reference=f,replica=None,out=p/'out',seed=42))
        with (p/'out'/'audit_metrics.csv').open() as fh: rows=list(csv.DictReader(fh))
        assert len(rows)==3 and all(float(r['calibration_fpr'])<=.05+1e-12 for r in rows)
        assert all(sum(int(r[k]) for k in ('tn','fp','fn','tp'))==60 for r in rows)
    print('V17_AUDIT_SELFTEST_OK (synthetic mechanics only)')

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--reference',type=Path);p.add_argument('--replica',type=Path)
    p.add_argument('--out',type=Path);p.add_argument('--seed',type=int,default=42)
    p.add_argument('--selftest',action='store_true');a=p.parse_args()
    with threadpool_limits(1):
        if a.selftest:selftest()
        elif a.reference and a.out:run(a)
        else:p.error('--reference and --out required')
