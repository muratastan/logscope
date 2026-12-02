"""Additional V6-P: normal response profile rarity + out-of-fold event risk pooling.
Weak-label supervised comparison, not original B2; previously exposed X test.
"""
from __future__ import annotations
import argparse,json,math,warnings
from pathlib import Path
from collections import Counter
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_selection import f_classif
from threadpoolctl import threadpool_limits
from lightgbm import LGBMClassifier
from catboost import CatBoostClassifier
from f1_event_v6 import build
from f1_v456 import trailing
import hedef_deney as old

def profiles(d,normal):
    # Counts of normal-train response metadata; no raw URI or identifier as a predictor.
    d=d.copy();d['size_bin']=np.rint(np.expm1(d.bytes)).astype('int64');d['shape_bin']=np.floor(d.path_len*3).astype('int64')
    for nm,fields in [('response',['size_bin']),('route_response',['route','size_bin']),('shape_response',['shape_bin','depth','size_bin'])]:
        key=list(map(tuple,d[fields].itertuples(index=False,name=None)));counts=Counter(key[i] for i in normal);d[nm+'_profile_freq']=[math.log1p(counts[k]) for k in key]
    cols=[c for c in d if c not in ('minute_i','session','route','y','size_bin','shape_bin')]
    # General concentration and diversity (response size, route, structure), no signatures.
    grp=d.groupby(['minute_i','session'],sort=True);d['size_per_client']=grp['size_bin'].transform('nunique');d['same_size_count']=d.groupby(['minute_i','session','size_bin'])['route'].transform('size');d['same_size_routes']=d.groupby(['minute_i','session','size_bin'])['route'].transform('nunique');d['same_size_fraction']=d.same_size_count/grp['route'].transform('size');d['client_size_diversity']=d.size_per_client/grp['route'].transform('size');d['client_route_per_size']=d.same_size_routes/d.same_size_count
    cols+=['size_per_client','same_size_count','same_size_routes','same_size_fraction','client_size_diversity','client_route_per_size'];return d,cols

def pooled(d,cols,n):
    m=d.groupby('minute_i')[cols].agg(['mean','min','max','std','median']).fillna(0);m.columns=['global_'+a+'_'+b for a,b in m.columns]
    c=d.groupby(['minute_i','session'])[cols].agg(['mean','min','max','median']).fillna(0);c.columns=['client_'+a+'_'+b for a,b in c.columns];c=c.reset_index().drop(columns='session').groupby('minute_i').agg(['max','min','mean']);c.columns=[a+'_'+b for a,b in c.columns];return pd.concat([m,c],axis=1).reindex(range(n)).fillna(0)

def score_features(score,idx,n):
    d=pd.DataFrame({'minute_i':idx,'risk':score});g=d.groupby('minute_i').risk;z=g.agg(['max','mean','min','std','median']).fillna(0)
    z['risk_top2_mean']=g.apply(lambda s:s.nlargest(2).mean());z['risk_count_high']=d.assign(high=(score>.5).astype(float)).groupby('minute_i').high.sum();z['risk_count_mid']=d.assign(mid=(score>.2).astype(float)).groupby('minute_i').mid.sum();return z.reindex(range(n)).fillna(0).to_numpy()

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--events',required=True);p.add_argument('--labels',required=True);p.add_argument('--out',required=True);p.add_argument('--seeds',nargs='+',type=int,default=[42,11,23,71,97]);p.add_argument('--validation-only',action='store_true');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    rows,x,names,y,idx,audit,d=build(a.archive,a.events,a.labels,return_frame=True);ym=np.array([r['label'] for r in rows]);trm=np.flatnonzero([r['split']=='train' for r in rows]);vm=np.flatnonzero([r['split']=='validation' for r in rows]);tm=np.flatnonzero([r['split']=='test' for r in rows]);tr=np.flatnonzero(np.isin(idx,trm));normal=np.flatnonzero(np.isin(idx,trm[ym[trm]==0]));d,cols=profiles(d,normal);xx=d[cols].to_numpy(float);m=pooled(d,cols,len(rows));base=m.to_numpy(float);print('Profiles',xx.shape,base.shape,flush=True)
    folds=np.array_split(trm,3);res=[];pred=[];val_records=[];trials=[];best_cfg={}
    with threadpool_limits(1),warnings.catch_warnings():
        warnings.simplefilter('ignore');fs,_=f_classif(base[trm],ym[trm]);order=np.argsort(-np.nan_to_num(fs,nan=-1,posinf=1e20),kind='stable');feat={'top64':order[:64],'top128':order[:128],'all':np.arange(base.shape[1])}
        for j,seed in enumerate(a.seeds):
            # All event OOF training folds exclude entire held-out minute blocks.
            def model():return LGBMClassifier(n_estimators=140,num_leaves=31,max_depth=6,learning_rate=.08,min_child_samples=30,reg_lambda=2,random_state=seed,n_jobs=1,verbosity=-1)
            es=np.zeros(len(y));seen=np.zeros(len(y),bool)
            for fold in folds:
                va=np.flatnonzero(np.isin(idx,fold));fit=np.flatnonzero(np.isin(idx,np.setdiff1d(trm,fold)));assert not np.intersect1d(fit,va).size;clf=model();clf.fit(xx[fit],y[fit]);es[va]=clf.predict_proba(xx[va])[:,1];seen[va]=True
            other=np.flatnonzero(~np.isin(idx,trm));clf=model();clf.fit(xx[tr],y[tr]);es[other]=clf.predict_proba(xx[other])[:,1];seen[other]=True;assert seen.all();risk=score_features(es,idx,len(rows));chosen={}
            for family in ('HGB','CatBoost','LightGBM'):
                opts=[];candidates=[(k,s) for k in feat for s in (False,True)] if j==0 else [best_cfg[family][:2]]
                for k,stack in candidates:
                    v=base[:,feat[k]];v=np.column_stack([v,risk]) if stack else v
                    if family=='HGB':clf2=HistGradientBoostingClassifier(max_iter=140,max_depth=5,learning_rate=.08,l2_regularization=2,random_state=seed,early_stopping=False)
                    elif family=='CatBoost':clf2=CatBoostClassifier(iterations=160,depth=5,learning_rate=.09,l2_leaf_reg=4,random_seed=seed,thread_count=1,verbose=False,allow_writing_files=False)
                    else:clf2=LGBMClassifier(n_estimators=160,num_leaves=31,max_depth=5,learning_rate=.07,min_child_samples=25,reg_lambda=2,random_state=seed,n_jobs=1,verbosity=-1)
                    clf2.fit(v[trm],ym[trm]);s=clf2.predict_proba(v)[:,1]
                    for w in (1,3) if j==0 else (best_cfg[family][2],):
                        score=trailing(s,rows,w);t,met=old.calibrate(score,vm,ym[vm]);c=(k,stack,w);trials.append({'seed':seed,'model':'L_profile_'+family,'config':str(c),'threshold':t,**met});opts.append((met['f1'],-met['fpr'],str(c),score,t,met,c))
                _,_,desc,s,t,met,c=max(opts,key=lambda q:q[:3]);chosen['L_profile_'+family]=(desc,s,t,met)
                if j==0:best_cfg[family]=c
                print('profile',seed,family,round(met['f1'],4),flush=True)
            opts=[];scores=[v[1] for v in chosen.values()]
            for w in ((1,1,1),(2,1,1),(1,2,1),(1,1,2)):
                s=np.average(scores,axis=0,weights=w);t,met=old.calibrate(s,vm,ym[vm]);opts.append((met['f1'],-met['fpr'],str(w),s,t,met))
            _,_,desc,s,t,met=max(opts,key=lambda q:q[:3]);chosen['L_profile_ensemble']=(desc,s,t,met)
            for name,(desc,s,t,met) in chosen.items():
                val_records.append({'seed':seed,'model':name,'config':desc,'threshold':t,**{'val_'+k:v for k,v in met.items()}})
                if a.validation_only:continue
                pr=s[tm]>t;mt=old.metrics(ym[tm],pr,s[tm]);res.append({'seed':seed,'model':name,'config':desc,'threshold':t,'val_f1':met['f1'],'val_fpr':met['fpr'],**mt,'both_targets':bool(mt['f1']>=.8 and mt['fpr']<=.05)});pred.extend({'seed':seed,'model':name,'minute':rows[i]['minute'],'label':int(ym[i]),'pred':int(q),'score':float(sc)} for i,q,sc in zip(tm,pr,s[tm]))
            pd.DataFrame(trials).to_csv(out/'validation_trials.csv',index=False);pd.DataFrame(val_records).to_csv(out/'selected_validation.csv',index=False)
    if not a.validation_only:
        df=pd.DataFrame(res);df.to_csv(out/'metrics.csv',index=False);pd.DataFrame(pred).to_csv(out/'predictions.csv',index=False);summary=df.groupby('model').agg(val_f1=('val_f1','mean'),val_fpr=('val_fpr','mean'),f1=('f1','mean'),fpr=('fpr','mean'),precision=('precision','mean'),recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),runs=('seed','count'),both_targets=('both_targets','sum'));summary.to_csv(out/'summary.csv');print(summary.to_string(),flush=True)
    audit.update({'feature_count':base.shape[1],'event_feature_names':cols,'profile_counts':'normal training only; no raw identifiers or label rules in numeric predictors','oof':'3 contiguous training-only minute folds; each event scored by model that did not fit its minute block; full-train model scores validation/test','test_status':'previously exposed retrospective X test','seeds':a.seeds,'selection':'first-seed validation F1 constrained FPR; freeze configuration; weak labels; NOT original B2'});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
if __name__=='__main__':main()
