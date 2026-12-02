"""Additional weak-label event-level learning -> minute-level alarm. NOT original B2."""
from __future__ import annotations
import argparse,csv,gzip,json,math,zipfile,warnings
from pathlib import Path
from collections import Counter
from types import SimpleNamespace
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits
import hedef_deney as old
import gercek_veri as parser
from f1_v456 import shape,SHAPE,trailing

def build(archive,events,labels,return_frame=False):
    g,l,audit=old.read_input(SimpleNamespace(mode='external',events=events,labels=labels));mins=[m for m in sorted(g) if l[m]['split']!='excluded'];mi={m:i for i,m in enumerate(mins)};rows=[{'minute':m.isoformat(),'split':l[m]['split'],'label':l[m]['label']} for m in mins]
    ref=Counter(e[2] for m,es in g.items() if l[m]['split']=='train' and l[m]['label']==0 for e in es);truth={r['event_id']:int(r['is_anomaly']) for r in csv.DictReader(open(labels,encoding='utf-8'))};ids={}
    with open(events,encoding='utf-8') as f:
        for r in csv.DictReader(f):
            m=old.minute(old.stamp(r['timestamp']))
            if m in mi:ids[r['event_id']]=(mi[m],r['session_id'],r['route'],truth[r['event_id']])
    rr=[];seen=set()
    with zipfile.ZipFile(archive) as z:
        for n in sorted(z.namelist()):
            if not parser.ACCESS.search(n):continue
            b=z.read(n);b=gzip.decompress(b) if n.endswith('.gz') else b
            for i,line in enumerate(b.decode('utf-8',errors='replace').splitlines(),1):
                uid=parser.digest(n+'\0'+str(i))
                if uid not in ids:continue
                match=parser.LOG.match(line)
                if not match:raise ValueError('Parse mismatch')
                _,_,req,_,size,_,_=match.groups();parts=req.split(' ');target=' '.join(parts[1:-1]) if len(parts)>=3 and parts[-1].startswith('HTTP/') else ' '.join(parts[1:]);k,sid,route,y=ids[uid];rr.append([k,sid,route,y,math.log1p(ref[route]),*shape(target,size)]);seen.add(uid)
    if seen!=set(ids):raise ValueError('Raw/prepared mismatch')
    d=pd.DataFrame(rr,columns=['minute_i','session','route','y','route_freq',*SHAPE]);idx=d.minute_i.to_numpy();target=d.y.to_numpy();ymin=np.array([r['label'] for r in rows]);assert np.array_equal(d.groupby('minute_i').y.max().reindex(range(len(rows))).to_numpy(),ymin)
    normal_minutes=np.array([i for i,r in enumerate(rows) if r['split']=='train' and r['label']==0]);normal=np.isin(idx,normal_minutes)
    for name,fields in [('size_depth',['bytes','depth']),('size_path',['bytes','path_len']),('path_query',['path_len','query_len']),('structure',['path_entropy','digit_ratio','other_ratio'])]:
        q=np.floor(d[fields].to_numpy()*2).astype('int64');counts=Counter(map(tuple,q[normal]));d[name+'_freq']=[math.log1p(counts[tuple(v)]) for v in q]
    # No rule text, exact route hash, IP, UA, method, status, event ID or label as predictors.
    grp=d.groupby(['minute_i','session']);d['client_count']=np.log1p(grp['route'].transform('size'));d['client_unique']=np.log1p(grp['route'].transform('nunique'));d['client_rarity_mean']=grp['route_freq'].transform('mean');d['client_rarity_min']=grp['route_freq'].transform('min');d['client_size_min']=grp['bytes'].transform('min');d['client_size_max']=grp['bytes'].transform('max');d['client_path_max']=grp['path_len'].transform('max');d['minute_count']=np.log1p(d.groupby('minute_i')['route'].transform('size'));d['minute_unique']=np.log1p(d.groupby('minute_i')['route'].transform('nunique'))
    cols=[c for c in d if c not in ('minute_i','session','route','y')];result=(rows,d[cols].to_numpy(),cols,target,idx,audit);return (*result,d) if return_frame else result

def pool(s,idx,n):
    out=np.zeros(n);np.maximum.at(out,idx,s);return out

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--events',required=True);p.add_argument('--labels',required=True);p.add_argument('--out',required=True);p.add_argument('--seeds',nargs='+',type=int,default=[42,11,23,71,97]);p.add_argument('--validation-only',action='store_true');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    from catboost import CatBoostClassifier
    from lightgbm import LGBMClassifier
    rows,x,names,y,idx,audit=build(a.archive,a.events,a.labels);ym=np.array([r['label'] for r in rows]);trm=np.flatnonzero([r['split']=='train' for r in rows]);vm=np.flatnonzero([r['split']=='validation' for r in rows]);tm=np.flatnonzero([r['split']=='test' for r in rows]);tr=np.flatnonzero(np.isin(idx,trm));cnt=np.bincount(idx);weights=1/np.sqrt(cnt[idx[tr]]);weights/=weights.mean();ix={n:i for i,n in enumerate(names)};sets={'shape':np.array([ix[k] for k in SHAPE]),'shape_freq':np.array([ix[k] for k in names if k in SHAPE or k.endswith('_freq')]),'all':np.arange(len(names))};best_cfg={};trial=[];metric=[];pred=[];cfg=[];print('Event features',x.shape,'training events',len(tr),flush=True)
    with threadpool_limits(1),warnings.catch_warnings():
        warnings.simplefilter('ignore')
        for j,seed in enumerate(a.seeds):
            chosen={}
            for family in ('HGB','CatBoost','LightGBM'):
                candidates=[];configs=[(s,w) for s in sets for w in (False,True)] if j==0 else [best_cfg[family][:2]]
                for sn,wgt in configs:
                    xx=x[:,sets[sn]];w=weights if wgt else None
                    if family=='HGB':clf=HistGradientBoostingClassifier(max_iter=130,max_leaf_nodes=31,learning_rate=.08,l2_regularization=2,random_state=seed,early_stopping=False)
                    elif family=='CatBoost':clf=CatBoostClassifier(iterations=160,depth=6,learning_rate=.09,l2_leaf_reg=4,random_seed=seed,thread_count=1,verbose=False,allow_writing_files=False)
                    else:clf=LGBMClassifier(n_estimators=160,num_leaves=31,max_depth=6,learning_rate=.08,min_child_samples=30,reg_lambda=2,random_state=seed,n_jobs=1,verbosity=-1)
                    clf.fit(xx[tr],y[tr],sample_weight=w);p=pool(clf.predict_proba(xx)[:,1],idx,len(rows))
                    for window in (1,3,5) if j==0 else (best_cfg[family][2],):
                        score=trailing(p,rows,window);t,m=old.calibrate(score,vm,ym[vm]);conf=(sn,wgt,window);trial.append({'seed':seed,'model':'L_event_'+family,'config':str(conf),'threshold':t,**m});candidates.append((m['f1'],-m['fpr'],str(conf),score,t,m,conf))
                best=max(candidates,key=lambda v:v[:3]);_,_,desc,s,t,m,c=best;chosen['L_event_'+family]=(desc,s,t,m)
                if j==0:best_cfg[family]=c
                print('event',seed,family,round(m['f1'],4),round(m['fpr'],4),flush=True)
            # Average of separately selected probability scores; validation threshold only.
            ens=np.mean([v[1] for v in chosen.values()],axis=0);t,m=old.calibrate(ens,vm,ym[vm]);chosen['L_event_ensemble']=('three learners',ens,t,m)
            for name,(desc,s,t,m) in chosen.items():
                cfg.append({'seed':seed,'model':name,'config':desc,'threshold':t,**{'val_'+k:v for k,v in m.items()}})
                if a.validation_only:continue
                pr=s[tm]>t;mt=old.metrics(ym[tm],pr,s[tm]);metric.append({'seed':seed,'model':name,'config':desc,'threshold':t,'val_f1':m['f1'],'val_fpr':m['fpr'],**mt,'both_targets':bool(mt['f1']>=.8 and mt['fpr']<=.05)});pred.extend({'seed':seed,'model':name,'minute':rows[i]['minute'],'label':int(ym[i]),'pred':int(q),'score':float(sc)} for i,q,sc in zip(tm,pr,s[tm]))
            pd.DataFrame(trial).to_csv(out/'validation_trials.csv',index=False);pd.DataFrame(cfg).to_csv(out/'selected_validation.csv',index=False)
    if not a.validation_only:
        df=pd.DataFrame(metric);df.to_csv(out/'metrics.csv',index=False);pd.DataFrame(pred).to_csv(out/'predictions.csv',index=False);summary=df.groupby('model').agg(val_f1=('val_f1','mean'),val_fpr=('val_fpr','mean'),f1=('f1','mean'),fpr=('fpr','mean'),precision=('precision','mean'),recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),runs=('seed','count'),both_targets=('both_targets','sum'));summary.to_csv(out/'summary.csv');print(summary.to_string(),flush=True)
    audit.update({'features':names,'events':len(x),'weak_labels':'event-level YAML-derived training labels; generic structural and client-minute features; no exact signatures or IDs','test_status':'previously exposed retrospective test; not independent','seeds':a.seeds,'selection':'first-seed validation grid, frozen hyperparameters for subsequent seeds; threshold by validation F1 <=5% FPR; minute max pooling','minute_counts':{sp:int(sum(r['split']==sp for r in rows)) for sp in ('train','validation','test')}});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
if __name__=='__main__':main()
