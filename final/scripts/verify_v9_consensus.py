"""Recompute B2 metrics and fixed unanimous ensemble from all five predictions.
No threshold fitting; all five original validation-calibrated alarms must agree.
The consensus was proposed after primary development results, so the primary
cohort result is exploratory. Apply unchanged to a disjoint local cohort.
"""
import argparse,json
from pathlib import Path
import pandas as pd,numpy as np
from verify_v8_results import behavior,check
EXPECTED={42,7,19,31,61}
def run(path):
    verified=behavior(path);p=pd.read_csv(path/'predictions.csv');p=p[p.model=='B2_v9'];assert set(p.seed)==EXPECTED
    a=p.pivot(index=['minute','label'],columns='seed',values='pred');assert not a.isna().any().any();a['votes']=a[list(EXPECTED)].sum(axis=1);d=a[['votes']].reset_index();d['pred']=(d.votes==5).astype(int);m=check(d);m['both_targets']=bool(m['f1']>=.8 and m['fpr']<=.05);m['rule']='unanimous 5/5 original validation-calibrated predictions; no new threshold';m['verification']=verified
    d.to_csv(path/'consensus_predictions.csv',index=False);(path/'consensus.json').write_text(json.dumps(m,indent=2),encoding='utf-8');print(json.dumps(m,indent=2));return m
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('directory',type=Path);a=p.parse_args();run(a.directory)
