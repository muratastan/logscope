"""Fair request-level screening on LogScope, CSIC 2010 and Biblio-US17.

IMPORTANT: LogScope B0-B2 are *minute-level* models requiring timestamps,
response duration and session IDs. CSIC and Biblio do not contain these
features, so this script compares ONLY a separate, common request-level
method+path-shape Isolation Forest baseline independently fitted on each set.
It never fabricates absent metadata or generates external data.

No raw URI, payload, token, query string or IP is written to output reports.
"""
from __future__ import annotations
import argparse
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import json
from pathlib import Path
import random
import re
from urllib.parse import urlsplit
import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.metrics import average_precision_score, confusion_matrix
from sklearn.preprocessing import RobustScaler

HTTP_LINE = re.compile(r'(?i)\b(GET|POST|PUT|PATCH|DELETE|HEAD|OPTIONS)\s+(\S+)\s+HTTP/\d+(?:\.\d+)?')
FEATURES = ('method_is_post', 'method_is_get', 'log_path_length', 'path_depth',
            'mean_segment_length', 'digit_fraction', 'dot_count', 'punctuation_fraction',
            'has_extension')


def request_features(method, uri):
    """Only method and URL *path* shape (no full URI or query retained)."""
    if not isinstance(uri, str) or not isinstance(method, str):
        raise ValueError('Bad request')
    uri = uri.strip().strip('"')
    # urllib.parse removes query and fragment regardless of dataset source.
    path = urlsplit(uri).path or '/'
    if len(path) > 8192:
        path = path[:8192]
    chunks = [x for x in path.split('/') if x]
    n = max(1, len(path))
    punct = sum(not ch.isalnum() and ch not in '/_-' for ch in path)
    digits = sum(ch.isdigit() for ch in path)
    return np.asarray((float(method.upper() == 'POST'), float(method.upper() == 'GET'),
            float(np.log1p(len(path))), float(len(chunks)),
            float(sum(map(len, chunks)) / max(1, len(chunks))),
            digits / n, float(path.count('.')), punct / n,
            float(bool(chunks and '.' in chunks[-1]))), dtype=float)


def _reservoir(iterator, size, seed):
    rng = random.Random(seed)
    sample=[];count=0
    for item in iterator:
        count += 1
        if len(sample) < size:
            sample.append(item)
        else:
            k = rng.randrange(count)
            if k < size:
                sample[k] = item
    return sample, count


def _open_text(path):
    if path.suffix.lower() == '.gz':
        return gzip.open(path, 'rt', encoding='latin-1', errors='replace')
    return path.open('r', encoding='latin-1', errors='replace')


def _raw_http_requests(path, limit_scanned=0):
    """Yield one entry per original CSIC HTTP request start line, not each header."""
    scanned=0
    with _open_text(Path(path)) as fh:
        for line in fh:
            if limit_scanned and scanned >= limit_scanned:
                break
            match = HTTP_LINE.match(line.lstrip())
            if match:
                scanned+=1
                yield request_features(match.group(1), match.group(2))


def _biblio_requests(folder, limit_scanned=0):
    """Extract method/path from source CLEAN or ATTACK files (no raw output)."""
    root = Path(folder)
    if not root.is_dir():
        raise FileNotFoundError(root)
    scanned=0
    for path in sorted(p for p in root.rglob('*') if p.is_file() and p.suffix.lower() not in ('.md','.json','.csv','.sha256','.pdf')):
        with _open_text(path) as fh:
            for line in fh:
                match = HTTP_LINE.search(line)
                if not match:
                    continue
                yield request_features(match.group(1), match.group(2))
                scanned+=1
                if limit_scanned and scanned >= limit_scanned:
                    return


def _manifest_index(path):
    with Path(path).open('r', newline='', encoding='utf-8-sig') as fh:
        result={}
        for row in csv.DictReader(fh):
            dt=datetime.fromisoformat(row['minute_start_utc'].replace('Z','+00:00'))
            if dt.utcoffset() is None:
                raise ValueError('Timezone missing in main minute manifest')
            key=dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M')
            if key in result:
                raise ValueError('Duplicate main minute')
            result[key]={'split':row['split'], 'label':int(row['ground_truth']=='anomaly')}
        return result


def _main_events(jsonl, minute_manifest):
    label_by_minute = _manifest_index(minute_manifest)
    with Path(jsonl).open('r', encoding='utf-8') as fh:
        for line in fh:
            if not line.strip():
                continue
            item=json.loads(line)
            dt=datetime.fromisoformat(item['occurred_at'].replace('Z','+00:00'))
            minute=dt.astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M')
            info=label_by_minute.get(minute)
            if info is None or info['split'] not in ('train','validation','test'):
                continue
            yield info['split'], info['label'],request_features(item['http_method'],item['route_template'])


def main_corpus(jsonl, labels, sample_per_partition=18000, seed=42):
    """Sample without replacement in partitions; labels used only to form splits."""
    rng=random.Random(seed)
    names=('train_normal','validation_normal','test_normal','test_anomaly')
    samples={k:[] for k in names}
    total={k:0 for k in names}
    for split,label,features in _main_events(jsonl,labels):
        key=('train_normal' if split=='train' and label==0 else
             'validation_normal' if split=='validation' and label==0 else
             'test_normal' if split=='test' and label==0 else
             'test_anomaly' if split=='test' and label==1 else None)
        if key is None:
            continue
        total[key]+=1
        collection=samples[key]
        if len(collection)<sample_per_partition:
            collection.append(features)
        else:
            index=rng.randrange(total[key])
            if index<sample_per_partition:
                collection[index]=features
    return samples, {'available_rows_by_partition':total,'sampled_rows_by_partition':{k:len(v) for k,v in samples.items()},
                     'source':'LogScope 5-seed OFFLINE simulation; request-level diagnostic, not minute-level B2'}


def csic_corpus(folder, limit_each=18000, seed=42):
    root=Path(folder)
    paths={
        'train_normal':root/'normalTrafficTraining.txt',
        'test_normal':root/'normalTrafficTest.txt',
        'test_anomaly':root/'anomalousTrafficTest.txt',
    }
    for path in paths.values():
        if not path.is_file():
            raise FileNotFoundError(f'CSIC original request files missing: {path}')
    normal,train_count=_reservoir(_raw_http_requests(paths['train_normal']),limit_each,seed)
    rnd=random.Random(seed);rnd.shuffle(normal)
    validation_size=max(1,round(.20*len(normal)))
    train_normal=normal[:-validation_size];validation_normal=normal[-validation_size:]
    test_normal, test_count=_reservoir(_raw_http_requests(paths['test_normal']),limit_each,seed+1)
    test_attack, attack_count=_reservoir(_raw_http_requests(paths['test_anomaly']),limit_each,seed+2)
    return {'train_normal':train_normal,'validation_normal':validation_normal,
            'test_normal':test_normal,'test_anomaly':test_attack}, {
        'available_counts':{'train_normal_source':train_count,'test_normal_source':test_count,'test_anomaly_source':attack_count},
        'protocol':'Official CSIC train/test file separation, 80/20 normal training subsplit for threshold calibration',
        'source':'CSIC 2010 original raw HTTP request text; only method/path shape retained'}


def biblio_corpus(folder,limit_each=18000,max_scan_each=0,seed=42):
    root=Path(folder)
    clean=root/'CLEAN'
    attack=root/'ATTACK'
    if not clean.is_dir() or not attack.is_dir():
        raise FileNotFoundError('Biblio-US17 needs official CLEAN/ and ATTACK/ directories')
    normal,normal_seen=_reservoir(_biblio_requests(clean,max_scan_each),limit_each,seed)
    bad,bad_seen=_reservoir(_biblio_requests(attack,max_scan_each),limit_each,seed+1)
    rnd=random.Random(seed);rnd.shuffle(normal)
    train_end=int(.60*len(normal));val_end=int(.80*len(normal))
    return {'train_normal':normal[:train_end], 'validation_normal':normal[train_end:val_end],
            'test_normal':normal[val_end:], 'test_anomaly':bad}, {
        'available_scanned':{'clean':normal_seen,'attack':bad_seen},
        'sample_limit_per_class':limit_each,
        'scan_limit_per_class':max_scan_each or None,
        'protocol':'Deterministic shuffled sample / 60-20-20 normal training split; attack sample test only; not temporal validation',
        'source':'Biblio-US17 official CLEAN/ ATTACK/ entries; only method/path shape retained',
        'caveat':'Sampling/file selection and duplicated routes may bias comparison; no timestamps/latencies/sessions are available'}


def compare_one(splits,details=None,seed=42):
    arrays={k:np.asarray(v,dtype=float).reshape((-1,len(FEATURES))) for k,v in splits.items()}
    if any(len(arrays[k])<20 for k in ('train_normal','validation_normal','test_normal','test_anomaly')):
        raise ValueError('Need >=20 samples in each required partition, including independent test normal + anomaly')
    scaler=RobustScaler().fit(arrays['train_normal'])
    model=IsolationForest(n_estimators=140,contamination='auto',random_state=seed,n_jobs=1)
    model.fit(scaler.transform(arrays['train_normal']))
    calibration=-model.score_samples(scaler.transform(arrays['validation_normal']))
    cutoff=float(np.quantile(calibration,.95,method='higher'))
    x=np.concatenate([arrays['test_normal'],arrays['test_anomaly']],axis=0)
    labels=np.concatenate([np.zeros(len(arrays['test_normal']),dtype=int),np.ones(len(arrays['test_anomaly']),dtype=int)])
    scores=-model.score_samples(scaler.transform(x))
    predictions=(scores>cutoff).astype(int)
    tn,fp,fn,tp=map(int,confusion_matrix(labels,predictions,labels=[0,1]).ravel())
    precision=tp/max(1,tp+fp);recall=tp/max(1,tp+fn)
    f1=2*precision*recall/max(1e-12,precision+recall)
    return {
        'task':'per-request HTTP anomaly screening, NOT time-window anomaly detection',
        'algorithm':'IsolationForest + RobustScaler on method/path shape only',
        'feature_names':FEATURES,
        'train_normal_rows':len(arrays['train_normal']),
        'validation_normal_rows':len(arrays['validation_normal']),
        'test_normal_rows':len(arrays['test_normal']),
        'test_anomaly_rows':len(arrays['test_anomaly']),
        'threshold':round(cutoff,6),'precision':round(precision,4),'recall':round(recall,4),
        'f1':round(f1,4),'normal_fpr':round(fp/max(1,fp+tn),4),
        'average_precision':round(float(average_precision_score(labels,scores)),4),
        'confusion_matrix':{'tn':tn,'fp':fp,'fn':fn,'tp':tp},
        'source_details':details or {},
    }


def main():
    p=argparse.ArgumentParser(description='Only *comparable common request-level* experiments')
    p.add_argument('--main-jsonl',default='datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl')
    p.add_argument('--main-labels',default='datasets/ana/logscope_ana_dakika_etiketleri.csv')
    p.add_argument('--csic-dir',help='Directory containing official original normalTraffic*.txt/anomalousTrafficTest.txt')
    p.add_argument('--biblio-dir',help='Directory containing official CLEAN/ and ATTACK/ folders')
    p.add_argument('--max-per-partition',type=int,default=18000)
    p.add_argument('--max-biblio-scan',type=int,default=0,help='0=scan provided files fully; otherwise scanned rows cap per class')
    p.add_argument('--out',default='reports/harici/dogrulanabilir_istek_duzeyi_karsilastirma.json')
    p.add_argument('--seed',type=int,default=42)
    a=p.parse_args()
    out={'task':'separate common feature request-level evaluation',
         'warning':'Do not directly compare these request-level F1 scores to LogScope 1-minute B0-B2 F1 scores.',
         'datasets':{}}
    splits,details=main_corpus(a.main_jsonl,a.main_labels,a.max_per_partition,a.seed)
    out['datasets']['LogScope_OFFLINE_5seed']=compare_one(splits,details,a.seed)
    if a.csic_dir:
        splits,details=csic_corpus(a.csic_dir,a.max_per_partition,a.seed)
        out['datasets']['CSIC_2010']=compare_one(splits,details,a.seed)
    else:
        out['datasets']['CSIC_2010']={'status':'NOT_EVALUATED','reason':'Official original data not supplied; do not fabricate scores'}
    if a.biblio_dir:
        splits,details=biblio_corpus(a.biblio_dir,a.max_per_partition,a.max_biblio_scan,a.seed)
        out['datasets']['Biblio_US17']=compare_one(splits,details,a.seed)
    else:
        out['datasets']['Biblio_US17']={'status':'NOT_EVALUATED','reason':'Official corpus not supplied; do not fabricate scores'}
    target=Path(a.out);target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(json.dumps(out,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(out,indent=2,ensure_ascii=False))

if __name__=='__main__':
    main()
