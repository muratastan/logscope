"""Strict rolling-origin research evaluation across independent seed blocks.

Separate from the fixed 60/20/20 primary test: this is an exploratory
ROBUSTNESS check, not a replacement for the official held-out score.
No future seed enters route priors, scaling, patterns, clustering or thresholds.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime
import json
from pathlib import Path
import numpy as np

from backend.research_training import load_events, build_windows, fit, evaluate, scenario_breakdown


def rolling_partitions(labels):
    """Yield (test_seed, mapping, partition info) in chronological seed order."""
    first={}
    for minute,record in labels.items():
        seed=int(record['seed'])
        first[seed]=min(first.get(seed,minute), minute)
    chronological=[seed for seed,_ in sorted(first.items(),key=lambda item:(item[1],item[0]))]
    if len(chronological)<3:
        raise ValueError('Rolling test requires >=3 chronological independent seeds')
    for index in range(2,len(chronological)):
        train=set(chronological[:index-1]);validation=chronological[index-1];test=chronological[index]
        assigned={}
        for minute,row in labels.items():
            seed=int(row['seed'])
            new=dict(row)
            if new['split']=='excluded' or str(new.get('ambiguous','false')).lower() in ('true','1'):
                new['split']='excluded'
            elif seed in train:
                new['split']='train'
            elif seed==validation:
                new['split']='validation'
            elif seed==test:
                new['split']='test'
            else:
                new['split']='excluded'
            assigned[minute]=new
        active={part:[minute for minute,row in assigned.items() if row['split']==part]
                for part in ('train','validation','test')}
        if not all(active.values()):
            raise ValueError('Each rolling fold needs all three nonempty partitions')
        if not max(active['train'])<min(active['validation']) or not max(active['validation'])<min(active['test']):
            raise ValueError('Rolling split is not forward chronological')
        yield test,assigned,{'train_seeds':sorted(train),'validation_seed':validation,
                             'test_seed':test,'active_windows':{key:len(value) for key,value in active.items()}}


def run(events,manifest,out='reports/rolling_backtest',seed=42):
    buckets,labels,audit=load_events(events,manifest)
    if labels is None:
        raise ValueError('A separate verified minute label manifest is required')
    target=Path(out);target.mkdir(parents=True,exist_ok=True)
    folds=[];flat=[]
    for heldout,partition,info in rolling_partitions(labels):
        # IMPORTANT: recalculates route priors using NORMAL TRAIN of THIS fold,
        # rather than leaking the full dataset's initial 60/20/20 partition.
        rows,X,routes=build_windows(buckets,partition)
        model,signals=fit(rows,X,random_seed=seed)
        metrics,predictions,comparison=evaluate(rows,signals,model)
        details=scenario_breakdown(predictions)
        result={'heldout_seed':heldout,'partitions':info,'normal_train_minutes':model['train_normal_windows'],
                'normal_validation_minutes':model['val_normal_windows'],'train_route_reference_count':len(routes),
                'results_test_only':metrics,'scenario_breakdown_test_only':details,
                'comparison':comparison}
        folds.append(result)
        for name,metric in metrics.items():
            flat.append({'test_seed':heldout,'condition':name,'f1':metric['f1'],
                         'precision':metric['precision'],'recall':metric['recall'],
                         'normal_fpr':metric['normal_fpr'],'test_minutes':sum(info['active_windows'].get(x,0) for x in ('test',))})
    by_condition={}
    for condition in folds[0]['results_test_only']:
        f1=np.array([fold['results_test_only'][condition]['f1'] for fold in folds])
        fpr=np.array([fold['results_test_only'][condition]['normal_fpr'] for fold in folds])
        by_condition[condition]={
            'folds':len(f1), 'mean_test_f1':round(float(np.mean(f1)),4),
            'f1_min':round(float(np.min(f1)),4),'f1_max':round(float(np.max(f1)),4),
            'mean_normal_fpr':round(float(np.mean(fpr)),4),
            'worst_normal_fpr':round(float(np.max(fpr)),4),
            'folds_meeting_both_targets':sum(bool(a>=.8 and b<=.05) for a,b in zip(f1,fpr)),
        }
    result={
        'scope':'OFFLINE or externally supplied LOGS ONLY; source provenance must be confirmed separately',
        'primary_protocol_replaced':False,
        'method':'Expanding-window rolling origin. Past seeds train; immediately preceding seed validates; later seed tests. NO FUTURE DATA in model fitting.',
        'caveat':'Three time-ordered folds are not five independent experiments; overlapping train periods and synthetic scenario structure limit generalization. Fold averages are exploratory, not a 95% confidence interval.',
        'input_files':{'events':Path(events).name,'labels':Path(manifest).name},
        'num_folds':len(folds),'seed_heldouts':[f['heldout_seed'] for f in folds],
        'summaries':by_condition,'folds':folds,
    }
    (target/'rolling_backtest_report.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    with (target/'rolling_backtest_folds.csv').open('w',encoding='utf-8',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(flat[0]));writer.writeheader();writer.writerows(flat)
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--jsonl',default='datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl')
    parser.add_argument('--manifest',default='datasets/ana/logscope_ana_dakika_etiketleri.csv')
    parser.add_argument('--out',default='reports/rolling_backtest')
    parser.add_argument('--seed',type=int,default=42)
    opts=parser.parse_args()
    result=run(opts.jsonl,opts.manifest,opts.out,opts.seed)
    print(json.dumps({'folds':result['num_folds'],'seed_heldouts':result['seed_heldouts'],
                      'summaries':result['summaries'],'report':str(Path(opts.out)/'rolling_backtest_report.json')},
                     ensure_ascii=False,indent=2))

if __name__=='__main__':
    main()
