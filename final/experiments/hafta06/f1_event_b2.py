"""V5-E: normal-only event-level KMeans/DBSCAN/IF, minute-level PrefixSpan and fusion."""
from __future__ import annotations
import argparse,json,time
from pathlib import Path
from types import SimpleNamespace
from collections import defaultdict
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans,DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.neighbors import NearestNeighbors
from threadpoolctl import threadpool_limits
import hedef_deney as old
import f1_v3 as v3
from f1_v456 import robust,scale,context_scale,trailing
from f1_event_v6 import build,pool

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--events',required=True);p.add_argument('--labels',required=True);p.add_argument('--out',required=True);p.add_argument('--seeds',nargs='+',type=int,default=[42,11,23,71,97]);p.add_argument('--validation-only',action='store_true');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    rows,x,names,_,idx,audit=build(a.archive,a.events,a.labels);ym=np.array([r['label'] for r in rows]);tr=np.flatnonzero([r['split']=='train' for r in rows]);normal=tr[ym[tr]==0];ne=np.flatnonzero(np.isin(idx,normal));val=np.flatnonzero([r['split']=='validation' for r in rows]);test=np.flatnonzero([r['split']=='test' for r in rows]);g,l,_=old.read_input(SimpleNamespace(mode='external',events=a.events,labels=a.labels));rows3,b,bnames,seqs=v3.build_features(g,l);assert [r['minute'] for r in rows]==[r['minute'] for r in rows3];sraw,patterns=v3.seq_score(seqs,normal);seq=np.nan_to_num(scale(sraw,normal),nan=0.);cnt=b[:,bnames.index('log_count')];ctx=np.searchsorted(np.unique(np.quantile(cnt[normal],[.33,.67])),cnt,side='right');ix={n:i for i,n in enumerate(names)}
    sets={'shape':['bytes','path_len','depth','query_len','has_query'],'structure':['path_entropy','query_entropy','digit_ratio','alpha_ratio','other_ratio','distinct_ratio','seg_max','seg_mean'],'rarity':['route_freq','size_depth_freq','size_path_freq','path_query_freq','structure_freq'],'client':['client_count','client_unique','client_rarity_min','client_size_min','client_size_max','client_path_max']};dense={};trials=[];metrics=[];pred=[];configs=[]
    def minute_score(s):return scale(pool(s,idx,len(rows)),normal)
    def pick(name,opts,seed):
        best=None
        for cfg,s in opts:
            t,m=old.calibrate(s,val,ym[val]);trials.append({'seed':seed,'model':name,'config':cfg,'threshold':t,**m});key=(m['f1'],-m['fpr'],cfg)
            if best is None or key>best[0]:best=(key,cfg,s,t,m)
        _,cfg,s,t,m=best;configs.append({'seed':seed,'model':name,'config':cfg,'threshold':t,**{'val_'+k:v for k,v in m.items()}})
        if not a.validation_only:
            pr=s[test]>t;mt=old.metrics(ym[test],pr,s[test]);metrics.append({'seed':seed,'model':name,'config':cfg,'threshold':t,'val_f1':m['f1'],'val_fpr':m['fpr'],**mt,'both_targets':bool(mt['f1']>=.8 and mt['fpr']<=.05)});pred.extend({'seed':seed,'model':name,'minute':rows[i]['minute'],'label':int(ym[i]),'pred':int(q),'score':float(sc)} for i,q,sc in zip(test,pr,s[test]))
        return cfg,s,m
    with threadpool_limits(1):
        for k,nm in sets.items():
            z=robust(x[:,[ix[n] for n in nm]],ne);sample=z[np.sort(np.random.default_rng(42).choice(ne,min(4000,len(ne)),replace=False))];km=KMeans(n_clusters=8,n_init=4,random_state=42).fit(sample);kd=np.min(np.linalg.norm(z[:,None,:]-km.cluster_centers_[None,:,:],axis=2),axis=1);nr=NearestNeighbors(n_neighbors=5).fit(sample).kneighbors(sample)[0][:,-1];eps=max(1e-5,float(np.quantile(nr,.85)));db=DBSCAN(eps=eps,min_samples=5).fit(sample);core=sample[db.core_sample_indices_];dd=NearestNeighbors(n_neighbors=1).fit(core).kneighbors(z)[0][:,0];dense[k]=(z,.5*minute_score(kd)+.5*minute_score(dd));print('event density',k,flush=True)
        for seed in a.seeds:
            opts=defaultdict(list);pairs=[]
            for k,(z,ds) in dense.items():
                for ms in (128,512):
                    clf=IsolationForest(n_estimators=60,max_samples=ms,random_state=seed,n_jobs=1).fit(z[ne]);iscore=minute_score(-clf.score_samples(z));pairs.append((f'{k}:{ms}',iscore,ds))
            pairs.append(('group_max',np.max([v[1] for v in pairs],axis=0),np.max([v[2] for v in pairs],axis=0)))
            for cfg,ii,dd in pairs:
                opts['B1_E'].append((cfg,ii))
                for w in (.35,.65):opts['B1+D_E'].append((f'{cfg}:{w}',w*ii+(1-w)*dd));opts['B1+S_E'].append((f'{cfg}:{w}',w*ii+(1-w)*seq))
                for wi,wd,ws in ((.75,.15,.1),(.45,.45,.1),(.15,.75,.1),(.4,.25,.35)):
                    for t,s in [('mean',wi*ii+wd*dd+ws*seq),('max',np.maximum.reduce([wi*ii,wd*dd,ws*seq]))]:opts['B2_V5_E'].append((f'{cfg}:{t}:{wi},{wd},{ws}',s))
                ci=context_scale(ii,normal,ctx);cd=context_scale(dd,normal,ctx);cs=context_scale(seq,normal,ctx)
                for wi in (.35,.65):
                    w=np.where(ctx==ctx.max(),wi,1-wi);s=w*ci+(.9-w)*cd+.1*cs
                    for window in (1,3,5):opts['B2_V5_E'].append((f'{cfg}:adaptive:{wi}:{window}',trailing(s,rows,window)))
            for name in ('B1_E','B1+D_E','B1+S_E','B2_V5_E'):
                cfg,s,m=pick(name,opts[name],seed);print('event-B2',seed,name,round(m['f1'],4),round(m['fpr'],4),flush=True)
            # Added robust-volume auxiliary is separately named; not original B2.
            base=abs(cnt-np.median(cnt[normal]))/max(.1,1.4826*np.median(abs(cnt[normal]-np.median(cnt[normal]))));z=scale(base,normal);pick('B2+Z_E',[(f'B2_weight{w}',w*s+(1-w)*z) for w in (.25,.5,.75)],seed)
            pd.DataFrame(trials).to_csv(out/'validation_trials.csv',index=False);pd.DataFrame(configs).to_csv(out/'selected_validation.csv',index=False)
    if not a.validation_only:
        df=pd.DataFrame(metrics);df.to_csv(out/'metrics.csv',index=False);pd.DataFrame(pred).to_csv(out/'predictions.csv',index=False);summary=df.groupby('model').agg(val_f1=('val_f1','mean'),val_fpr=('val_fpr','mean'),f1=('f1','mean'),fpr=('fpr','mean'),precision=('precision','mean'),recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),runs=('seed','count'),both_targets=('both_targets','sum'));summary.to_csv(out/'summary.csv');print(summary.to_string(),flush=True)
    audit.update({'features':sets,'prefixspan_patterns':patterns,'test_status':'retrospective previously exposed test','fit':'Normal TRAIN events only; M1 density subsample 4000 fixed; M2 isolation forest; M3 V3 sequence; all thresholds and configurations selected on validation. B2+Z separately adds Robust Z volume.','seeds':a.seeds});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
if __name__=='__main__':main()
