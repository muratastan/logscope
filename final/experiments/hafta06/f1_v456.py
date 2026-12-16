"""V4/V5 normal-only components; V6 weak-label late fusion. Retrospective X test."""
from __future__ import annotations
import argparse,csv,gzip,json,math,zipfile,time,warnings
from pathlib import Path
from collections import Counter,defaultdict
from types import SimpleNamespace
from urllib.parse import urlsplit
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans,DBSCAN
from sklearn.ensemble import IsolationForest,HistGradientBoostingClassifier
from sklearn.neighbors import NearestNeighbors
from sklearn.feature_selection import f_classif
from threadpoolctl import threadpool_limits
import hedef_deney as old
import f1_v3 as v3
import gercek_veri as parser

SHAPE=['bytes','path_len','depth','query_len','has_query','seg_max','seg_mean','path_entropy','query_entropy','digit_ratio','alpha_ratio','other_ratio','distinct_ratio','param_count','size_missing']
BASIC=SHAPE[:5]
def entropy(s):
    if not s:return 0.
    n=len(s);return -sum((k/n)*math.log(k/n) for k in Counter(s).values())
def shape(target,size):
    try:u=urlsplit(target);path=u.path or '/';query=u.query
    except ValueError:path,_,query=target.partition('?')
    seg=[s for s in path.split('/') if s];n=max(1,len(target))
    return [math.log1p(int(size)) if size!='-' else 0.,math.log1p(len(path)),float(path.count('/')),math.log1p(len(query)),float(bool(query)),math.log1p(max(map(len,seg),default=0)),math.log1p(sum(map(len,seg))/max(1,len(seg))),entropy(path),entropy(query),sum(c.isdigit() for c in target)/n,sum(c.isalpha() for c in target)/n,sum(not c.isalnum() for c in target)/n,len(set(target))/n,math.log1p(1+query.count('&')) if query else 0.,float(size=='-')]

def raw_features(archive,events,rows,g,l):
    mi={old.stamp(r['minute']):i for i,r in enumerate(rows)};ids={}
    with open(events,encoding='utf-8',newline='') as f:
        for r in csv.DictReader(f):
            m=old.minute(old.stamp(r['timestamp']))
            if m in mi:ids[r['event_id']]=(mi[m],r['session_id'],r['route'])
    ref=Counter(e[2] for m,es in g.items() if l[m]['split']=='train' and l[m]['label']==0 for e in es)
    rr=[];matched=set()
    with zipfile.ZipFile(archive) as z:
        for n in sorted(z.namelist()):
            if not parser.ACCESS.search(n):continue
            b=z.read(n);b=gzip.decompress(b) if n.endswith('.gz') else b
            for i,line in enumerate(b.decode('utf-8',errors='replace').splitlines(),1):
                uid=parser.digest(n+'\0'+str(i))
                if uid not in ids:continue
                m=parser.LOG.match(line)
                if not m:raise ValueError('Raw/prepared parse mismatch')
                _,_,req,_,size,_,_=m.groups();parts=req.split(' ');target=' '.join(parts[1:-1]) if len(parts)>=3 and parts[-1].startswith('HTTP/') else ' '.join(parts[1:])
                k,sid,route=ids[uid];rr.append([k,sid,math.log1p(ref[route]),*shape(target,size)]);matched.add(uid)
    if matched!=set(ids):raise ValueError('Raw/prepared event mismatch')
    d=pd.DataFrame(rr,columns=['minute_i','session','route_freq',*SHAPE]);cols=['route_freq',*SHAPE]
    grp=d.groupby(['minute_i','session'],sort=True)[cols];cur=grp.agg(['mean','min','max','std','median']).fillna(0);cur.columns=['c1_'+a+'_'+b for a,b in cur.columns];cur['c1_count']=np.log1p(grp.size().to_numpy());cur.reset_index(inplace=True)
    # Causal 5/15-minute summaries of client-minute means; no cross-split history.
    cs=d.groupby(['minute_i','session'],sort=True)[BASIC+['route_freq']].mean().reset_index();cs['timestamp']=pd.to_datetime([rows[i]['minute'] for i in cs.minute_i],utc=True);cs['split']=[rows[i]['split'] for i in cs.minute_i];cs=cs.sort_values(['split','session','timestamp']).reset_index(drop=True);cs['key']=cs['split']+'|'+cs['session']; cs=cs.set_index('timestamp');rollcols=BASIC+['route_freq'];temp=cs[['minute_i','session']].reset_index(drop=True)
    for w in (5,15):
        roll=cs.groupby('key',sort=False)[rollcols].rolling(f'{w}min',min_periods=1)
        for kind in ('mean','min','max','std'):
            z=getattr(roll,kind)().fillna(0).reset_index(drop=True);assert len(z)==len(temp)
            for c in rollcols:temp[f'c{w}_{c}_{kind}']=z[c].to_numpy()
    cur=cur.merge(temp,on=['minute_i','session'],validate='one_to_one');pooled=cur.drop(columns='session').groupby('minute_i').agg(['max','mean','min']);pooled.columns=['pool_'+a+'_'+b for a,b in pooled.columns]
    glob=d.groupby('minute_i')[cols].agg(['max','mean','min','std','median']).fillna(0);glob.columns=['global_'+a+'_'+b for a,b in glob.columns];f=pd.concat([pooled,glob],axis=1).reindex(range(len(rows))).fillna(0)
    # Generic joint metadata frequency estimated from normal TRAIN, not label rules.
    nidx={i for i,r in enumerate(rows) if r['split']=='train' and r['label']==0};normal=d.minute_i.isin(nidx).to_numpy()
    for name,fields in [('size_depth',['bytes','depth']),('size_path',['bytes','path_len']),('path_query',['path_len','query_len']),('structure',['path_entropy','digit_ratio','other_ratio'])]:
        q=np.floor(d[fields].to_numpy()*2).astype('int64');counts=Counter(map(tuple,q[normal]));freq=[math.log1p(counts[tuple(v)]) for v in q];t=pd.DataFrame({'minute_i':d.minute_i,'freq':freq}).groupby('minute_i')['freq'].agg(['min','mean','max']);t.columns=[name+'_normal_freq_'+c for c in t.columns];f=f.join(t)
    assert np.isfinite(f.to_numpy()).all();return f,{'matched_raw_events':len(matched),'client_minutes':len(cur),'raw_feature_count':len(f.columns)}

def robust(z,n):
    med=np.median(z[n],axis=0);den=np.maximum(np.quantile(abs(z[n]-med),.95,axis=0),.05);return (z-med)/den

def scale(s,n):return v3.scale(s,n)
def trailing(s,rows,w):
    if w==1:return s.copy()
    d=pd.DataFrame({'score':s,'split':[r['split'] for r in rows],'t':pd.to_datetime([r['minute'] for r in rows],utc=True)});out=np.empty(len(s))
    for _,h in d.groupby('split',sort=False):out[h.index]=h.set_index('t')['score'].rolling(f'{w}min',min_periods=1).max().to_numpy()
    return out

def context_scale(s,n,ctx):
    ans=scale(s,n)
    for c in np.unique(ctx):
        j=n[ctx[n]==c];k=ctx==c
        if len(j)>=50:ans[k]=scale(s,j)[k]
    return ans

def fit_density(z,n):
    tr=z[np.sort(np.random.default_rng(42).choice(n,min(3000,len(n)),replace=False))];km=KMeans(n_clusters=5,n_init=5,random_state=42).fit(tr);kd=np.min(np.linalg.norm(z[:,None,:]-km.cluster_centers_[None,:,:],axis=2),axis=1);nr=NearestNeighbors(n_neighbors=5).fit(tr).kneighbors(tr)[0][:,-1];eps=max(1e-5,float(np.quantile(nr,.85)));db=DBSCAN(eps=eps,min_samples=5).fit(tr);core=tr[db.core_sample_indices_]
    if not len(core):raise ValueError('No DBSCAN core')
    dd=NearestNeighbors(n_neighbors=1).fit(core).kneighbors(z)[0][:,0];return .5*scale(kd,n)+.5*scale(dd,n)

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',required=True);p.add_argument('--events',required=True);p.add_argument('--labels',required=True);p.add_argument('--out',required=True);p.add_argument('--validation-only',action='store_true');p.add_argument('--seeds',nargs='+',type=int,default=[42,11,23,71,97]);a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    from catboost import CatBoostClassifier
    from lightgbm import LGBMClassifier
    import sklearn,catboost,lightgbm
    g,l,audit=old.read_input(SimpleNamespace(mode='external',events=a.events,labels=a.labels));rows,b,bnames,seqs=v3.build_features(g,l);print('V3 features ready',flush=True);raw,ra=raw_features(a.archive,a.events,rows,g,l);print('Raw metadata ready',ra,flush=True)
    y=np.array([r['label'] for r in rows]);tr=np.flatnonzero([r['split']=='train' for r in rows]);normal=tr[y[tr]==0];val=np.flatnonzero([r['split']=='validation' for r in rows]);test=np.flatnonzero([r['split']=='test' for r in rows]);yv=y[val];sraw,patterns=v3.seq_score(seqs,normal);seq=np.nan_to_num(scale(sraw,normal),nan=0.);bix={n:i for i,n in enumerate(bnames)};count=b[:,bix['log_count']];ctx=np.searchsorted(np.unique(np.quantile(count[normal],[.33,.67])),count,side='right')
    names=list(raw.columns);r=raw.to_numpy();ix={n:i for i,n in enumerate(names)};basic=np.array([i for i,n in enumerate(names) if any('_'+k+'_' in n for k in BASIC) and 'normal_freq' not in n]);sh=np.array([i for i,n in enumerate(names) if 'route_freq' not in n]);bi=[i for i,n in enumerate(bnames) if not any(w in n for w in ('rate_','error','redirect','non_get_head','method_'))];full=np.column_stack([r,b[:,bi]]);fnames=names+[bnames[i] for i in bi]
    def rawcol(*cols):return r[:,[ix[c] for c in cols]]
    u={'traffic':b[:,[bix[n] for n in ('log_count','global_u','client_max_1m_u','client_max_5m_u','client_max_15m_u','client_max_5m_entropy','client_max_1m_routes_sec')]],'shape':rawcol('global_bytes_min','global_bytes_max','global_path_len_max','global_query_len_max','global_depth_max','global_path_entropy_max','global_other_ratio_max'),'rarity':rawcol('size_depth_normal_freq_min','size_path_normal_freq_min','path_query_normal_freq_min','structure_normal_freq_min','global_route_freq_min','global_route_freq_mean'),'session_shape':rawcol('pool_c1_bytes_min_min','pool_c1_path_len_max_max','pool_c5_bytes_mean_max','pool_c5_path_len_max_max','pool_c15_bytes_min_min','pool_c15_depth_max_max')}
    config=[];mets=[];pred=[];trials=[];best_super={};selected={}
    with threadpool_limits(1),warnings.catch_warnings():
        warnings.simplefilter('ignore');fs,_=f_classif(full[tr],y[tr]);rank=np.argsort(-np.nan_to_num(fs,nan=-1,posinf=1e20),kind='stable');colsets={'basic':basic,'shape':sh,'top64':rank[:64],'top128':rank[:128],'all':np.arange(full.shape[1])};fit={k:robust(z,normal) for k,z in u.items()};density={k:fit_density(z,normal) for k,z in fit.items()};print('matrix',full.shape,'patterns',patterns,'split',len(tr),len(val),len(test),flush=True)
        def select(model,opts,seed):
            best=None
            for desc,s in opts:
                t,m=old.calibrate(s,val,yv);trials.append({'seed':seed,'model':model,'config':desc,'threshold':t,**m});key=(m['f1'],-m['fpr'],desc)
                if best is None or key>best[0]:best=(key,desc,s,t,m)
            _,desc,s,t,m=best;selected[seed][model]=(desc,s,t,m);return s,desc
        for j,seed in enumerate(a.seeds):
            start=time.monotonic();selected[seed]={};opts=defaultdict(list);adapt=[]
            b0=abs(count-np.median(count[normal]))/max(.1,1.4826*np.median(abs(count[normal]-np.median(count[normal]))));select('B0',[('original_count',b0)],seed)
            for group,z in fit.items():
                for ms in (128,512):
                    iso=scale(-IsolationForest(n_estimators=80,max_samples=ms,random_state=seed,n_jobs=1).fit(z[normal]).score_samples(z),normal);den=density[group];desc=f'{group}:{ms}';opts['B1'].append((desc,iso))
                    for w in (.35,.65):opts['B1+D'].append((f'{desc}:{w}',w*iso+(1-w)*den));opts['B1+S'].append((f'{desc}:{w}',w*iso+(1-w)*seq))
                    for wi,wd,ws in ((.65,.25,.1),(.4,.4,.2),(.25,.65,.1),(.45,.25,.3)):
                        opts['B2_V4'].append((f'{desc}:mean:{wi},{wd},{ws}',wi*iso+wd*den+ws*seq));opts['B2_V4'].append((f'{desc}:max:{wi},{wd},{ws}',np.maximum.reduce([wi*iso,wd*den,ws*seq])))
                    si=context_scale(iso,normal,ctx);sd=context_scale(den,normal,ctx);ss=context_scale(seq,normal,ctx)
                    for rule,wi in [('high_if',np.where(ctx==ctx.max(),.65,.35)),('low_if',np.where(ctx==ctx.max(),.35,.65)),('balanced',np.full(len(ctx),.45))]:
                        ws=np.where(ctx==0,.25,.15);wd=1-wi-ws;f=wi*si+wd*sd+ws*ss
                        for w in (1,3,5):adapt.append((f'{desc}:{rule}:trailing{w}',trailing(f,rows,w)))
            for k in ('B1','B1+D','B1+S','B2_V4'):select(k,opts[k],seed)
            b4=selected[seed]['B2_V4'][1];b5,_=select('B2_V5',adapt+[('fixed_V4',b4)],seed)
            sup={}
            for family in ('HGB','CatBoost','LightGBM'):
                cand=[]
                # Full hyperparameter search on first seed; freeze the winning configuration for further seeds.
                configs=[(s,d) for s in colsets for d in (3,5)] if j==0 else [best_super[family][:2]]
                for s,d in configs:
                    xx=full[:,colsets[s]]
                    if family=='HGB':clf=HistGradientBoostingClassifier(max_iter=110,max_depth=d,learning_rate=.08,l2_regularization=2,random_state=seed,early_stopping=False)
                    elif family=='CatBoost':clf=CatBoostClassifier(iterations=140,depth=d,learning_rate=.08,l2_leaf_reg=4,random_seed=seed,thread_count=1,verbose=False,allow_writing_files=False)
                    else:clf=LGBMClassifier(n_estimators=140,max_depth=d,num_leaves=2**d-1,learning_rate=.06,min_child_samples=25,reg_lambda=2,random_state=seed,n_jobs=1,verbosity=-1)
                    clf.fit(xx[tr],y[tr]);ss=clf.predict_proba(xx)[:,1]
                    for w in (1,3,5) if j==0 else (best_super[family][2],):cand.append((f'{s}:{d}:{w}',trailing(ss,rows,w)))
                sup[family],desc=select('L_'+family,cand,seed)
                if j==0:s,d,w=desc.split(':');best_super[family]=(s,int(d),int(w))
                print('seed',seed,family,round(selected[seed]['L_'+family][3]['f1'],4),flush=True)
            ens,_=select('L_ensemble',[(nm,np.mean([sup[k] for k in keys],axis=0)) for nm,keys in [('all',list(sup)),('HGB_CatBoost',['HGB','CatBoost']),('HGB_LightGBM',['HGB','LightGBM']),('CatBoost_LightGBM',['CatBoost','LightGBM'])]],seed)
            rb=np.searchsorted(np.sort(b5[normal]),b5,side='right')/len(normal);late=[(f'{k}:B2_weight{w}',(1-w)*s+w*rb) for k,s in {**sup,'ensemble':ens}.items() for w in (.05,.1,.2,.35)];select('B2+L_V6',late,seed)
            print('seed',seed,'seconds',round(time.monotonic()-start,1),[(k,round(v[3]['f1'],4),round(v[3]['fpr'],4)) for k,v in selected[seed].items()],flush=True);pd.DataFrame(trials).to_csv(out/'validation_trials.csv',index=False)
        for seed,models in selected.items():
            for name,(desc,s,t,m) in models.items():
                config.append({'seed':seed,'model':name,'config':desc,'threshold':t,**{'val_'+k:v for k,v in m.items()}})
                if a.validation_only:continue
                pr=s[test]>t;mt=old.metrics(y[test],pr,s[test]);mets.append({'seed':seed,'model':name,'config':desc,'threshold':t,'val_f1':m['f1'],'val_fpr':m['fpr'],**mt,'both_targets':bool(mt['f1']>=.8 and mt['fpr']<=.05)});pred.extend({'seed':seed,'model':name,'minute':rows[i]['minute'],'label':int(y[i]),'pred':int(q),'score':float(sc)} for i,q,sc in zip(test,pr,s[test]))
    pd.DataFrame(config).to_csv(out/'selected_validation.csv',index=False)
    if not a.validation_only:
        df=pd.DataFrame(mets);df.to_csv(out/'metrics.csv',index=False);pd.DataFrame(pred).to_csv(out/'predictions.csv',index=False);summary=df.groupby('model').agg(val_f1=('val_f1','mean'),val_fpr=('val_fpr','mean'),f1=('f1','mean'),fpr=('fpr','mean'),precision=('precision','mean'),recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),runs=('seed','count'),both_targets=('both_targets','sum'));summary.to_csv(out/'summary.csv');print(summary.to_string(),flush=True)
    audit.update(ra);audit.update({'test_status':'previously exposed; retrospective, not independent','selection':'validation F1 under 5% FPR; supervised grid on first seed, frozen config for subsequent seeds','feature_names':fnames,'feature_sets':{k:[fnames[i] for i in vv] for k,vv in colsets.items()},'m3_coverage':{k:float(np.isfinite(sraw[ii]).mean()) for k,ii in [('train',tr),('validation',val),('test',test)]},'prefixspan_patterns':patterns,'split_counts':{k:{str(j):int((y[ii]==j).sum()) for j in (0,1)} for k,ii in [('train',tr),('validation',val),('test',test)]},'versions':{'sklearn':sklearn.__version__,'numpy':np.__version__,'pandas':pd.__version__,'catboost':catboost.__version__,'lightgbm':lightgbm.__version__},'seeds':a.seeds,'labels':'weak source YAML labels, not independent truth; no raw URI literals, client ID, exact signature, rule hits or label columns as predictors','warnings':['V4/V5 fit normal train; V6 uses weak-label supervised learners, not original B2.','Five model seeds share one chronological split.','Trailing scores use only current and prior observations within split.','Missing sequence score contributes zero.','DBSCAN fits a bounded sample of normal training; inferred sessions; no measured latency.']});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
if __name__=='__main__':main()
