"""Recompute confusion matrices from exported predictions; audit count conservation."""
import argparse,json
from pathlib import Path
import numpy as np,pandas as pd
from run_organization_y_v8 import stats

def check(rows,label='label',pred='pred'):
    y=rows[label].to_numpy();p=rows[pred].to_numpy()
    if not (np.isin(y,[0,1]).all() and np.isin(p,[0,1]).all()):raise ValueError('Nonbinary truth/prediction')
    return stats(*np.bincount(2*y+p,minlength=4))
def equal(a,b):
    for k in ('tn','fp','fn','tp','f1','fpr','recall','precision'):
        v,w=a[k],b[k]
        if v is None or w is None:
            if not(v is None and w is None):raise ValueError(f'{k}: {v} != {w}')
        elif not np.isclose(v,w,atol=1e-10,rtol=1e-10):raise ValueError(f'{k}: {v} != {w}')
def transfer(path):
    r=json.loads((path/'report.json').read_text());files=json.loads((path/'file_counts.json').read_text());counts=r['counts'];assert len(files)==r['selected_members'];assert sum(v['raw_lines'] for v in files)==counts['raw_lines'];assert sum(v['events'] for v in files)==counts['events'];assert sum(v['positive_events'] for v in files)==counts['positive_events'];assert counts['raw_lines']==counts['events']+sum(counts.get(k,0) for k in ('parse_failed','invalid_utf8','invalid_request','invalid_timestamp'))
    for name in ('vhosts','all_access'):
        d=pd.read_csv(path/f'{name}_minute_predictions.csv');assert d.minute_utc.is_unique;assert (d.label==(d.rule_positive_events>0)).all();assert (d.pred==(d.risk>r['thresholds']['minute'])).all();equal(check(d),r[name]['minutes']);assert d.events.sum()==r[name]['requests']['n'];assert d.rule_positive_events.sum()==r[name]['requests']['tp']+r[name]['requests']['fn']
    h=pd.read_csv(path/'host_minute_predictions.csv');assert not h.duplicated(['scope','minute_utc']).any();assert h.events.sum()==counts['events'];assert h.rule_positive_events.sum()==counts['positive_events'];assert (h.pred==(h.risk>r['thresholds']['minute'])).all()
    for k,g in h.groupby('scope'):equal(check(g),r['by_host'][k]['minutes'])
    return {'access_files':len(files),'events':counts['events'],'minute_groups':len(h),'transfer_metrics_verified':True}
def behavior(path):
    pred=pd.read_csv(path/'predictions.csv');met=pd.read_csv(path/'metrics.csv');val=pd.read_csv(path/'calibration_trials.csv');assert not pred.duplicated(['seed','model','minute']).any();assert not met.duplicated(['seed','model']).any();assert (val.fpr<=.05+1e-12).all();audit=json.loads((path/'audit.json').read_text());n=audit['split']['test'][1]-audit['split']['test'][0]
    for _,r in met.iterrows():
        g=pred[(pred.seed==r.seed)&(pred.model==r.model)];assert len(g)==n;assert (g.pred==(g.score>r.threshold)).all();equal(check(g),dict(r));c=val[(val.seed==r.seed)&(val.model==r.model)];assert np.isclose(c.f1.max(),r.calibration_f1);assert r.calibration_fpr<=.05+1e-12;assert bool(r.both_targets)==bool(r.f1>=.8 and r.fpr<=.05)
    return {'predictions':len(pred),'model_seed_tests':len(met),'calibration_trials':len(val),'both_targets':int(met.both_targets.sum()),'recomputed':True}
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]/'reports'/'hafta06_v8');p.add_argument('--transfer',default='transfer');p.add_argument('--behavior',default='behavior');a=p.parse_args();res={}
    if (a.root/a.transfer/'report.json').is_file():res['transfer']=transfer(a.root/a.transfer)
    if (a.root/a.behavior/'audit.json').is_file():res['behavior']=behavior(a.root/a.behavior)
    if (a.root/'response'/'audit.json').is_file():res['response']=behavior(a.root/'response')
    if not res:raise ValueError('No V8 result sets found')
    (a.root/'verification.json').write_text(json.dumps(res,indent=2),encoding='utf-8');print(json.dumps(res,indent=2))
if __name__=='__main__':main()
