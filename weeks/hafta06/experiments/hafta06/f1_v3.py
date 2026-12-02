"""Retrospective Organization X V3. No fresh holdout; weak source labels."""
from __future__ import annotations
import argparse,json,math,itertools
from pathlib import Path
from collections import Counter,defaultdict,deque
from types import SimpleNamespace
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans,DBSCAN
from sklearn.ensemble import IsolationForest,HistGradientBoostingClassifier,RandomForestClassifier
from sklearn.neighbors import NearestNeighbors
from threadpoolctl import threadpool_limits
import hedef_deney as old
from iyilestirme import feature_matrix


def build_features(g,l):
    rows,v2,names=feature_matrix(g,l)
    ref=Counter(e[2] for m,es in g.items() if l[m]['split']=='train' and l[m]['label']==0 for e in es)
    logref={r:math.log1p(c) for r,c in ref.items()}; top=max(logref.values())
    hist={}; extra=[]; seqs=[]; enames=None
    def bucket(paths):
        # Simultaneous routes are an unordered set, represented by frequency bands.
        return str(min(4,len(paths)))+':'+','.join(map(str,sorted({min(4,int(math.log10(ref[p]+1))) for p in paths})))
    def stats(paths):
        n=len(paths);cnt=Counter(paths);u=len(cnt);vals=[logref.get(p,0.) for p in paths];rare=sum(v<math.log(11) for v in vals);novel=sum(v==0 for v in vals)
        return {'n':math.log1p(n),'u':math.log1p(u),'u_ratio':u/n,'entropy':-sum(c/n*math.log(c/n) for c in cnt.values()),'rare':rare/n,'rare_count':math.log1p(rare),'novel':novel/n,'novel_count':math.log1p(novel),'rarity_mean':top-sum(vals)/n,'rarity_max':top-min(vals),'repetition':max(cnt.values())/n}
    for m,es in sorted(g.items()):
        sp=l[m]['split']
        if sp=='excluded':continue
        es=sorted(es,key=lambda e:e[0]); n=len(es);paths=[e[2] for e in es]; clients=defaultdict(list)
        for e in es:
            if e[1]:clients[e[1]].append(e)
        f={'global_'+k:v for k,v in stats(paths).items()}; sec=Counter(e[0] for e in es)
        f.update({'max_per_second':math.log1p(max(sec.values())),'active_seconds':math.log1p(len(sec)),'unique_per_second':len(set(paths))/len(sec),'mean_per_client':n/max(1,len(clients)),'client_concentration':max((len(a)/n for a in clients.values()),default=0.),'method_diversity':len({e[5] for e in es}),'non_get_head':sum(e[5] not in ('GET','HEAD') for e in es)/n})
        collector=defaultdict(list); window_seqs=[]
        for sid,cur in clients.items():
            q=hist.setdefault((sp,sid),deque()); end=cur[-1][0]
            while q and (end-q[0][0]).total_seconds()>900:q.popleft()
            q.extend(cur);recent=[e for e in q if (end-e[0]).total_seconds()<=300]
            for w,items in [('1m',cur),('5m',recent),('15m',list(q))]:
                ps=[e[2] for e in items];ss=stats(ps);sc=Counter(e[0] for e in items);ss['max_sec']=math.log1p(max(sc.values()));ss['active_sec']=math.log1p(len(sc));ss['routes_sec']=len(set(ps))/len(sc)
                for k,v in ss.items():collector[f'{w}_{k}'].append(v)
            bytime=defaultdict(set)
            for e in recent:bytime[e[0]].add(e[2])
            tokens=tuple(bucket(ps) for _,ps in sorted(bytime.items()))[-32:]
            if len(tokens)>=2:window_seqs.append(tokens)
        for w in ('1m','5m','15m'):
            for k in ('n','u','u_ratio','entropy','rare','rare_count','novel','novel_count','rarity_mean','rarity_max','repetition','max_sec','active_sec','routes_sec'):
                vals=collector[f'{w}_{k}'];f[f'client_max_{w}_{k}']=max(vals,default=0.);f[f'client_mean_{w}_{k}']=sum(vals)/len(vals) if vals else 0.
        seqs.append(window_seqs)
        if enames is None:enames=list(f)
        extra.append([f[k] for k in enames])
    return rows,np.column_stack([v2,extra]),names+enames,seqs


def seq_score(seqs,normal):
    tr=[s for i in normal for s in seqs[i]];patterns=old.prefixspan(tr,min_support=.02,max_len=3,max_patterns=120)
    if not patterns:raise ValueError('No PrefixSpan patterns')
    mx=max(v for _,v in patterns);pairs=Counter(p for s in tr for p in zip(s,s[1:]));pre=Counter()
    for (a,b),n in pairs.items():pre[a]+=n
    vocab=max(2,len({a for p in pairs for a in p}));scores=[]
    for ss in seqs:
        if not ss:scores.append(np.nan);continue
        v=[]
        for s in ss:
            match=max((n/mx for p,n in patterns if old.subseq(p,s)),default=0)
            surprise=sum(-math.log((pairs[a,b]+1)/(pre[a]+vocab)) for a,b in zip(s,s[1:]))/(len(s)-1)
            v.append(.5*(1-match)+.5*surprise/math.log(vocab))
        scores.append(max(v))
    return np.array(scores),len(patterns)


def scale(s,normal):
    ref=s[normal];ref=ref[np.isfinite(ref)];med,q=np.quantile(ref,[.5,.99]);den=max(q-med,np.std(ref)*.1,1e-8)
    return np.log1p(np.maximum(0,(s-med)/den))


def select(opts,val,y):
    best=None
    for desc,s in opts:
        t,m=old.calibrate(s,val,y);key=(m['f1'],-m['fpr'],desc)
        if best is None or key>best[0]:best=(key,desc,t,m,s)
    return best[1:]


def main():
    p=argparse.ArgumentParser();p.add_argument('--events',required=True);p.add_argument('--labels',required=True);p.add_argument('--out',required=True);p.add_argument('--validation-only',action='store_true');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    g,l,audit=old.read_input(SimpleNamespace(mode='external',events=a.events,labels=a.labels));rows,x,names,seqs=build_features(g,l);ix={n:i for i,n in enumerate(names)}
    tr=np.array([i for i,r in enumerate(rows) if r['split']=='train']);normal=np.array([i for i in tr if rows[i]['label']==0]);val=np.array([i for i,r in enumerate(rows) if r['split']=='validation']);test=np.array([i for i,r in enumerate(rows) if r['split']=='test']);ytr=np.array([rows[i]['label'] for i in tr]);yv=np.array([rows[i]['label'] for i in val]);s_raw,pattern_count=seq_score(seqs,normal);seq=scale(s_raw,normal)
    groups={'volume':['log_count','global_u','max_burst_1m','max_unique_1m','max_per_second','client_max_1m_routes_sec'],'novelty':['global_rare_count','global_novel_count','global_rarity_mean','client_max_1m_rare_count','client_max_5m_rare_count','client_max_5m_novel_count'],'client':['client_max_1m_u','client_max_1m_entropy','client_max_5m_u','client_max_5m_entropy','client_max_15m_u','client_max_15m_entropy','client_max_1m_routes_sec','client_max_5m_routes_sec'],'mixed':['log_count','global_u','global_rarity_mean','global_novel_count','client_max_1m_u','client_max_5m_u','client_max_15m_u','client_max_5m_rare_count','client_max_5m_entropy','rate_3xx','rate_4xx']}
    cols_behavior=np.array([i for i,n in enumerate(names) if not any(w in n for w in ('rate_','error','redirect','non_get_head','method_'))]); cols_all=np.arange(len(names)); coverage={k:float(np.isfinite(s_raw[j]).mean()) for k,j in [('train',tr),('validation',val),('test',test)]}; print('Features',x.shape,'coverage',coverage,'patterns',pattern_count,flush=True)
    selected={};details=[]
    with threadpool_limits(1):
        # Density fits do not depend on IF seed except KMeans. Fit a fixed reference once per group.
        fitted={}
        for group,nn in groups.items():
            z=x[:,[ix[n] for n in nn]];med=np.median(z[normal],axis=0);den=np.maximum(np.quantile(np.abs(z[normal]-med),.95,axis=0),.05);z=(z-med)/den
            km=KMeans(n_clusters=4,n_init=5,random_state=42).fit(z[normal]);kd=np.min(np.linalg.norm(z[:,None,:]-km.cluster_centers_[None,:,:],axis=2),axis=1)
            nr=NearestNeighbors(n_neighbors=5).fit(z[normal]).kneighbors(z[normal])[0][:,-1];eps=max(1e-6,float(np.quantile(nr,.8)));db=DBSCAN(eps=eps,min_samples=5).fit(z[normal]);core=z[normal][db.core_sample_indices_]
            if not len(core):raise ValueError('No DBSCAN core')
            dd=NearestNeighbors(n_neighbors=1).fit(core).kneighbors(z)[0][:,0];dens=.5*scale(kd,normal)+.5*scale(dd,normal);fitted[group]=(z,dens)
        for seed in old.SEEDS:
            opts=defaultdict(list);component=[]
            b0=x[:,ix['log_count']];md=np.median(b0[normal]);base=np.abs(b0-md)/max(.1,1.4826*np.median(np.abs(b0[normal]-md)));opts['B0']=[('original',base)]
            for group,(z,dens) in fitted.items():
                opts['B0_multi'].append((group,scale(np.max(z,axis=1),normal)))
                for ms in (128,512):
                    clf=IsolationForest(n_estimators=80,max_samples=ms,random_state=seed,n_jobs=1).fit(z[normal]);iso=scale(-clf.score_samples(z),normal);desc=f'{group}:{ms}';component.append((desc,iso,dens))
            # Specialist scores and a group-max ensemble.
            component.append(('group_max',np.max([c[1] for c in component],axis=0),np.max([c[2] for c in component],axis=0)))
            for desc,iso,dens in component:
                opts['B1'].append((desc,iso))
                for w in (.2,.5,.8):
                    opts['B1+D'].append((f'{desc}:{w}',old.combine([iso,dens],[w,1-w])));opts['B1+S'].append((f'{desc}:{w}',old.combine([iso,seq],[w,1-w])))
                for w in ((.7,.2,.1),(.45,.45,.1),(.2,.7,.1),(.4,.3,.3)):
                    opts['B2'].append((f'{desc}:mean:{w}',old.combine([iso,dens,seq],w)));opts['B2'].append((f'{desc}:max:{w}',np.nanmax(np.array([iso,dens,seq])*np.array(w)[:,None],axis=0)))
            # Separate weak-label supervised comparators; never counted as original B2.
            for nm,ci in [('behavior',cols_behavior),('all',cols_all)]:
                xx=x[:,ci]
                h=HistGradientBoostingClassifier(max_iter=100,max_depth=5,learning_rate=.08,l2_regularization=1.,random_state=seed,early_stopping=False).fit(xx[tr],ytr);opts['L_HGB'].append((nm,h.predict_proba(xx)[:,1]))
                rf=RandomForestClassifier(n_estimators=80,max_depth=12,min_samples_leaf=4,random_state=seed,n_jobs=1).fit(xx[tr],ytr);opts['L_RF'].append((nm,rf.predict_proba(xx)[:,1]))
            comp=np.column_stack([z for c in component for z in c[1:]]+[np.nan_to_num(seq,nan=-1),np.isfinite(seq).astype(float)])
            for nm,xx in [('component_only',comp),('behavior_plus_components',np.column_stack([x[:,cols_behavior],comp]))]:
                h=HistGradientBoostingClassifier(max_iter=100,max_depth=4,learning_rate=.08,l2_regularization=2.,random_state=seed,early_stopping=False).fit(xx[tr],ytr);opts['B2+L'].append((nm,h.predict_proba(xx)[:,1]))
            selected[seed]={}
            for model,op in opts.items():
                desc,t,vm,s=select(op,val,yv);selected[seed][model]=(desc,t,vm,s);details.append({'seed':seed,'model':model,'config':desc,'threshold':t,'val_f1':vm['f1'],'val_fpr':vm['fpr'],'val_recall':vm['recall']})
            print(seed,[(k,round(v[2]['f1'],4),v[0]) for k,v in selected[seed].items()],flush=True)
    pd.DataFrame(details).to_csv(out/'validation.csv',index=False)
    audit.update({'feature_count':len(names),'feature_names':names,'prefixspan_patterns':pattern_count,'m3_coverage':coverage,'split_counts':{k:len(j) for k,j in [('train',tr),('validation',val),('test',test)]},'test_previous_exposure':True,'label_type':'weak rule labels; not independently authenticated','method':'B0-B2 normal-train model fits; validation labels select features, weights and threshold; L and B2+L use weak train labels and are separate conditions. Status/method may overlap source label rules. No raw URL, UA, IP, or rule IDs used as features. Equal timestamps grouped into unordered frequency-band sets. KMeans fixed seed 42; IF and supervised classifier seed varied.','selection':'max validation F1 subject to FPR <= 5%, no test selection'});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
    if a.validation_only:return
    yt=np.array([rows[i]['label'] for i in test]);res=[];pred=[]
    for seed,ms in selected.items():
        for model,(desc,t,vm,s) in ms.items():
            pr=s[test]>t;met=old.metrics(yt,pr,s[test]);res.append({'seed':seed,'model':model,'config':desc,'threshold':t,'val_f1':vm['f1'],'val_fpr':vm['fpr'],**met,'both_targets':met['f1']>=.8 and met['fpr']<=.05})
            for i,b,sc in zip(test,pr,s[test]):pred.append({'seed':seed,'model':model,'minute':rows[i]['minute'],'label':rows[i]['label'],'pred':int(b),'score':float(sc)})
    d=pd.DataFrame(res);d.to_csv(out/'metrics.csv',index=False);pd.DataFrame(pred).to_csv(out/'predictions.csv',index=False);summary=d.groupby('model')[['val_f1','val_fpr','f1','fpr','precision','recall','both_targets']].mean();summary.to_csv(out/'summary.csv');print(summary.to_string(),flush=True)
if __name__=='__main__':main()
