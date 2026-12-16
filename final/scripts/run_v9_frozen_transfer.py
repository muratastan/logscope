"""Frozen Y cohort-1 HGB to disjoint Y cohort-2 and X development data.
No target fitting/calibration; supervised weak-label comparator, not B2.
Both organizations previously used for development, not an untouched third source.
"""
import argparse,json
from pathlib import Path
import numpy as np,pandas as pd,joblib
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits
from run_f1_v7 import ROOT,representation,FEATURES,read_x,calibrate,pool,old
from run_organization_y_v8 import stats

def read_y(path):
    d=pd.read_csv(path,usecols=['timestamp','request_target','response_bytes','is_anomaly'],dtype={'response_bytes':str},keep_default_na=False);d['time']=pd.to_datetime(d.timestamp,utc=True);d=d.sort_values('time',kind='stable');mins=pd.DatetimeIndex(d.time.dt.floor('min').unique());mi=mins.get_indexer(d.time.dt.floor('min'));y=d.is_anomaly.to_numpy(int);ym=np.zeros(len(mins),int);np.maximum.at(ym,mi,y)
    ids,unique=pd.factorize(pd.MultiIndex.from_arrays([d.request_target,d.response_bytes]),sort=False);features=np.stack([representation(t,s)[0] for t,s in unique]);return features[ids],mi,y,ym,mins

def evaluate(name,x,mi,y,ym,mins,model,th,out,ix=None):
    scores=pool(model.predict_proba(x)[:,1],mi,len(mins));ix=np.arange(len(mins)) if ix is None else ix;pred=(scores[ix]>th).astype(int);m=stats(*np.bincount(2*ym[ix]+pred,minlength=4));pd.DataFrame({'minute':[mins[i].isoformat() for i in ix],'label':ym[ix],'score':scores[ix],'pred':pred}).to_csv(out/(name+'_predictions.csv'),index=False);m.update({'events':int(np.isin(mi,ix).sum()),'minutes':len(ix)});return m

def run(a):
    a.out.mkdir(parents=True,exist_ok=True);x,mi,y,ym,mins=read_y(a.reference);n=len(mins);t0=int(.6*n);t1=int(.8*n);mask=mi<t0
    model=HistGradientBoostingClassifier(max_iter=160,max_leaf_nodes=31,learning_rate=.08,l2_regularization=2,random_state=42,early_stopping=False).fit(x[mask],y[mask]);s=pool(model.predict_proba(x)[:,1],mi,n);th,v=calibrate(s,np.arange(t0,t1),ym,limit=.04);report={'model':'Y cohort 1 HGB request shape + response size, frozen; not B2','train_events':int(mask.sum()),'train_minutes':t0,'calibration_minutes':t1-t0,'threshold':th,'calibration':v,'reference_local_test':evaluate('reference_local_test',x,mi,y,ym,mins,model,th,a.out,np.arange(t1,n))}
    joblib.dump({'model':model,'features':FEATURES,'minute_threshold':th,'scope':report['model']},a.out/'frozen_y_hgb.joblib');del x,y,ym,mi
    print('reference frozen',report['reference_local_test'],flush=True)
    x,mi,y,ym,mins=read_y(a.replica);report['replica_all_minutes']=evaluate('replica_all_minutes',x,mi,y,ym,mins,model,th,a.out);print('Y replica transfer',report['replica_all_minutes'],flush=True);del x,mi,y,ym
    x,st,lt,y,mi,ym,mins,*_=read_x(a.x);report['organization_x_development_only']=evaluate('organization_x_development_only',x,mi,y,ym,mins,model,th,a.out);report['limitations']='Target labels only for metric calculation; fixed source-trained model and threshold. Both organizations previously examined, X first 80% only, Y2 disjoint hosts but same organization and overlapping time. Weak rule labels; supervised comparator, no new independent third source.';(a.out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--reference',type=Path,required=True);p.add_argument('--replica',type=Path,required=True);p.add_argument('--x',type=Path,default=ROOT/'datasets/harici/organization-x.zip');p.add_argument('--out',type=Path,default=ROOT/'reports/hafta06_v9/frozen_transfer');a=p.parse_args()
    with threadpool_limits(1):run(a)
