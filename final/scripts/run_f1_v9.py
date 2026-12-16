"""Normal-training-only profile smoothing B2. Exploratory, previously used Y cohort."""
import argparse,json
from collections import defaultdict
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.ensemble import IsolationForest
from threadpoolctl import threadpool_limits
from run_f1_v7 import ROOT,normal_tail,density,calibrate,old
from run_y_behavior_v8 import fuse,two
from run_y_response_v8 import build as response_build

def nearest(x,r):
    r=np.unique(r)
    if not len(r):raise ValueError('empty normal reference')
    i=np.searchsorted(r,x)
    return np.minimum(abs(x-r[np.clip(i,0,len(r)-1)]),abs(x-r[np.clip(i-1,0,len(r)-1)]))

def features(path):
    d=pd.read_csv(path,usecols=['timestamp','client_id','response_bytes','request_target','is_anomaly'],dtype={'response_bytes':str},keep_default_na=False)
    d['time']=pd.to_datetime(d.timestamp,utc=True);d=d.sort_values('time',kind='stable').reset_index(drop=True)
    mins=pd.DatetimeIndex(d.time.dt.floor('min').unique());mi=mins.get_indexer(d.time.dt.floor('min'));n=len(mins);t0=int(.6*n);t1=int(.8*n)
    y=np.zeros(n,int);np.maximum.at(y,mi,d.is_anomaly.to_numpy(int));normal=np.flatnonzero((np.arange(n)<t0)&(y==0));ref=np.isin(mi,normal)
    d['minute']=mi;lg=np.log1p(np.maximum(0,pd.to_numeric(d.response_bytes,errors='coerce').fillna(0).to_numpy()))
    p=d.request_target.str.split('?',n=1,regex=False).str[0];q=d.request_target.str.contains('?',regex=False).astype(int)
    group=np.minimum(12,np.floor(np.log2(p.str.len()+1))).astype(int).astype(str)+'|'+np.minimum(8,p.str.count('/')).astype(str)+'|'+q.astype(str)
    cols=[]
    for resolution in (.01,.03,.1,.25):
        b=np.floor(lg/resolution).astype(int);freq=pd.Series(b[ref]).value_counts();cnt=pd.Series(b).map(freq).fillna(0).to_numpy();name='nov_'+str(resolution);d[name]=-np.log((cnt+1)/(ref.sum()+len(freq)+1));cols.append(name)
    d['distance']=nearest(lg,lg[ref]);cols.append('distance');cond=d.distance.to_numpy().copy();known=np.zeros(len(d),bool)
    for _,ix in d.groupby(group,sort=False).groups.items():
        ids=np.asarray(ix);rr=ids[ref[ids]]
        if len(rr)>=20:cond[ids]=nearest(lg[ids],lg[rr]);known[ids]=True
    d['conditional_distance']=cond;cols.append('conditional_distance');d['shape_unknown']=(~known).astype(float);cols.append('shape_unknown')
    g=d.groupby('minute',sort=True);ag=pd.DataFrame(index=range(n))
    for c in cols:
        for a in ('max','mean','median'):ag[c+'_'+a]=getattr(g[c],a)()
        threshold=np.quantile(d.loc[ref,c],.995);v=(d[c].to_numpy()>threshold).astype(float);ag[c+'_tail']=np.bincount(mi,weights=v,minlength=n)/np.bincount(mi,minlength=n)
    cl=d.groupby(['minute','client_id'])[['distance','conditional_distance']].agg(['mean','max']);cl.columns=['client_'+ '_'.join(c) for c in cl.columns];ag=ag.join(cl.groupby(level=0).max()).fillna(0)
    f={k:np.log1p(np.maximum(0,ag.loc[:,[c for c in ag if m(c)]].to_numpy(float))) for k,m in [('continuous',lambda c:'distance' in c),('binned',lambda c:c.startswith('nov_')),('mixed',lambda c:True)]}
    return f,y,mins,normal,t0,t1,{'events':len(d),'normal_train_events':int(ref.sum()),'feature_names':list(ag.columns)}

def run(path,out,seeds):
    out.mkdir(parents=True,exist_ok=True);f,y,mins,normal,t0,t1,audit=features(path)
    orig,_,ss,y2,mins2,tr,va,te,n2,a2=response_build(path)
    assert np.array_equal(y,y2) and np.array_equal(normal,n2) and np.array_equal(mins.asi8,mins2.asi8)
    f['mixed_plus_response']=np.c_[f['mixed'],orig['compact']];prepared={}
    for name,a in f.items():
        med=np.median(a[normal],axis=0);den=np.maximum(np.quantile(abs(a[normal]-med),.95,axis=0),.02);z=np.clip((a-med)/den,-1000,1000);prepared[name]=(z,normal_tail(density(z,normal),normal))
    print('V9 profile features ready',audit,flush=True);rows=[];pred=[];trials=[]
    for seed in seeds:
        opts=defaultdict(list)
        for name,(z,ds) in prepared.items():
            for ms in (128,512):
                si=normal_tail(-IsolationForest(n_estimators=80,max_samples=ms,random_state=seed,n_jobs=1).fit(z[normal]).score_samples(z),normal);desc=f'{name}:{ms}';opts['B1_v9'].append((desc,si))
                for w in (.25,.5,.75):opts['B1+D_v9'].append((f'{desc}:{w}',two(si,ds,w)));opts['B1+S_v9'].append((f'{desc}:{w}',two(si,ss,w)))
                for w in ((.6,.3,.1),(.4,.4,.2),(.2,.6,.2),(.2,.2,.6)):
                    for mode in ('mean','max'):opts['B2_v9'].append((f'{desc}:{w}:{mode}',fuse(si,ds,ss,w,mode)))
        for model,choices in opts.items():
            best=None
            for desc,s in choices:
                th,m=calibrate(s,va,y,limit=.035)
                for block in np.array_split(va,4):
                    neg=block[y[block]==0]
                    if len(neg)>=100:
                        k=int(.05*len(neg));v=np.sort(s[neg]);th=max(th,float(v[len(v)-k-1]))
                m=old.metrics(y[va],s[va]>th,s[va]);trials.append({'seed':seed,'model':model,'config':desc,'threshold':th,**m});key=(m['f1'],-m['fpr'],desc)
                if best is None or key>best[0]:best=(key,desc,s,th,m)
            _,desc,s,th,v=best;p=s[te]>th;m=old.metrics(y[te],p,s[te]);rows.append({'seed':seed,'model':model,'config':desc,'threshold':th,'calibration_f1':v['f1'],'calibration_fpr':v['fpr'],**m,'both_targets':m['f1']>=.8 and m['fpr']<=.05});pred.extend((seed,model,mins[i].isoformat(),int(y[i]),int(pr),float(sc)) for i,pr,sc in zip(te,p,s[te]));print(seed,model,'val',round(v['f1'],4),'test',round(m['f1'],4),'fpr',round(m['fpr'],4),flush=True)
        pd.DataFrame(rows).to_csv(out/'metrics.csv',index=False);pd.DataFrame(trials).to_csv(out/'calibration_trials.csv',index=False);pd.DataFrame(pred,columns=['seed','model','minute','label','pred','score']).to_csv(out/'predictions.csv',index=False)
    pd.DataFrame(rows).groupby('model').agg(mean_f1=('f1','mean'),mean_fpr=('fpr','mean'),mean_recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),both_targets=('both_targets','sum'),runs=('seed','count')).to_csv(out/'summary.csv')
    audit.update({'scope':'same Y four-vhost development cohort, previously evaluated test; not independent final test','split':{'train':[0,t0],'calibration':[t0,t1],'test':[t1,len(y)]},'seeds':seeds,'threshold_policy':'validation F1 with FPR<=.035 and validation subblock FPR<=.05 when >=100 negatives; no test tuning','normal_reference':'normal train only; no rule predicate input; weak labels may correlate with response features','sequence_patterns':a2['sequence_patterns']});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--canonical',type=Path,default=ROOT/'datasets/harici/organization-y-cohort-local.csv');p.add_argument('--out',type=Path,default=ROOT/'reports/hafta06_v9/reproduction');p.add_argument('--seeds',type=int,nargs='+',default=[42,7,19,31,61]);a=p.parse_args()
    with threadpool_limits(1):run(a.canonical,a.out,a.seeds)
