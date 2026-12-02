"""Local chronological Organization Y V8; four complete size-selected vhosts.
Separate supervised comparators from normal-only B0/B1/B2; weak YAML labels.
Features exclude source-rule predicates, raw user-agent, raw method/status and identifiers.
"""
from __future__ import annotations
import argparse,json,math,hashlib
from pathlib import Path
from collections import defaultdict,deque
from functools import lru_cache
import numpy as np,pandas as pd
from sklearn.ensemble import IsolationForest,HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits
from run_f1_v7 import ROOT,representation,parser,normal_tail,density,calibrate,old,pool
from f1_v3 import seq_score

@lru_cache(maxsize=100000)
def info(t,s):
    v,_,_=representation(t,s);return parser.route_template(t),v[[0,1,2,3,5,7,8,9,11,12,14,15,16,18,20,22,23]]

def poolmax(values,idx,n):
    out=np.full(n,-np.inf);np.maximum.at(out,idx,values);return np.where(np.isfinite(out),out,0.)

def build(path):
    df=pd.read_csv(path,dtype={'response_bytes':str,'client_id':str,'request_target':str,'event_id':str},keep_default_na=False)
    if df.event_id.duplicated().any() or not df.is_anomaly.isin([0,1]).all():raise ValueError('Invalid/duplicate source IDs or labels')
    df['time']=pd.to_datetime(df.timestamp,utc=True);df=df.sort_values(['time','event_id']).reset_index(drop=True);mins=df.time.dt.floor('min');minutes=pd.DatetimeIndex(mins.unique());n=len(minutes);mi=minutes.get_indexer(mins);t0=int(.6*n);t1=int(.8*n);tr=np.arange(t0);va=np.arange(t0,t1);te=np.arange(t1,n);y=df.is_anomaly.to_numpy(int);ym=np.zeros(n,int);np.maximum.at(ym,mi,y);normal=tr[ym[tr]==0];phase=np.digitize(mi,[t0,t1]);normal_event=np.isin(mi,normal)
    rr=[];xx=[]
    for t,s in zip(df.request_target,df.response_bytes):
        r,v=info(t,s);rr.append(r);xx.append(v)
    x=np.asarray(xx);d=pd.DataFrame({'minute':mi,'client':df.client_id,'route':rr,'label':y,'phase':phase})
    ref=d.loc[normal_event,'route'].value_counts();freq=d.route.map(ref).fillna(0).to_numpy();d['rare']=-np.log((freq+1)/(len(ref)+normal_event.sum()+1));d['unknown']=(freq==0).astype(float)
    for j in range(x.shape[1]):d[f's{j}']=x[:,j]
    grp=d.groupby(['minute','client'],sort=True);c=grp.agg(n=('route','size'),unique=('route','nunique'),rare=('rare','mean'),maxrare=('rare','max'),unknown=('unknown','mean'),label=('label','max'));c['dominant']=d.groupby(['minute','client','route']).size().groupby(level=[0,1]).max()/c.n;c['unique_fraction']=c.unique/c.n
    for col in ['s0','s1','s2','s3','s5','s6','s7','s8','s9','s11','s12','s14']:
        c[f'{col}_mean']=grp[col].mean();c[f'{col}_max']=grp[col].max();c[f'{col}_std']=grp[col].std().fillna(0)
    c=c.reset_index();cm=c.minute.to_numpy(int);c['phase']=np.digitize(cm,[t0,t1]);c['actual_minute']=minutes.asi8[cm]//(60*10**9)
    # Causal within-phase rolling features; no identity itself is a feature. Reset histories at split boundaries.
    c=c.sort_values(['phase','client','actual_minute']).reset_index(drop=True);cm=c.minute.to_numpy(int)
    for w in (5,15,60):
        c[f'count{w}']=0.;c[f'active{w}']=0.
    c['gap']=0.
    seqs=[[] for _ in range(n)]
    # Use separate training reference sequences containing only normal train minutes.
    normal_seqs=[[] for _ in range(n)]
    for _,g in c.groupby(['phase','client'],sort=False):
        ix=g.index.to_numpy();t=g.actual_minute.to_numpy();num=g.n.to_numpy();prefix=np.r_[0,np.cumsum(num)];
        c.loc[ix,'gap']=np.r_[60,np.minimum(np.diff(t),60)]
        for w in (5,15,60):
            left=np.searchsorted(t,t-w+1);right=np.arange(1,len(g)+1);c.loc[ix,f'count{w}']=prefix[right]-prefix[left];c.loc[ix,f'active{w}']=right-left
        hist=deque();mm=g.minute.to_numpy();tokens=[str(min(5,int(math.log2(a+1))))+':'+str(min(4,int(math.log2(b+1))))+':'+str(min(4,int(math.log2(u+1)))) for a,b,u in zip(num,g.unique,g.maxrare)]
        for j,m in enumerate(mm):
            while hist and t[j]-t[hist[0]]>15:hist.popleft()
            hist.append(j)
            if len(hist)>=2:
                h=list(hist)[-16:];s=tuple(tokens[k] for k in h);seqs[m].append(s)
                if m<t0 and all(ym[mm[k]]==0 for k in h):normal_seqs[m].append(s)
    # normal-only train histories for mining; evaluation sequence scores from all causal histories.
    train_seqs=[s for i in normal for s in normal_seqs[i]];patterns=old.prefixspan(train_seqs,min_support=.02,max_len=3,max_patterns=120)
    if not patterns:raise ValueError('No PrefixSpan patterns in normal training histories')
    from collections import Counter
    pairs=Counter(p for s in train_seqs for p in zip(s,s[1:]));pre=Counter()
    for (a,b),k in pairs.items():pre[a]+=k
    vocab=max(2,len({a for a,b in pairs}|{b for a,b in pairs}));mx=max(v for _,v in patterns);sr=np.full(n,np.nan)
    for i,ss in enumerate(seqs):
        if ss:
            sr[i]=max(.5*(1-max((v/mx for p,v in patterns if old.subseq(p,s)),default=0))+.5*sum(-math.log((pairs[a,b]+1)/(pre[a]+vocab)) for a,b in zip(s,s[1:]))/(len(s)-1)/math.log(vocab) for s in ss)
    sn=normal[np.isfinite(sr[normal])]
    if len(sn)<20:raise ValueError('Insufficient normal sequence windows')
    ss=normal_tail(sr,sn);ss[~np.isfinite(sr)]=np.nan
    for col in ['n','unique','count5','count15','count60','active5','active15','active60','gap']:c[col]=np.log1p(c[col])
    behavior=['n','unique','dominant','unique_fraction','rare','maxrare','unknown','count5','count15','count60','active5','active15','active60','gap'];resp=[col for col in c if col.startswith('s') and '_' in col];m=d.groupby('minute').agg(n=('route','size'),clients=('client','nunique'),routes=('route','nunique'),rare=('rare','mean'),maxrare=('rare','max'),unknown=('unknown','mean'))
    for col in ['n','clients','routes']:m[col]=np.log1p(m[col])
    cc=c.groupby('minute')[behavior+resp].agg(['max','mean','min']);cc.columns=[a+'_'+b for a,b in cc.columns];m=m.join(cc);m=m.fillna(0)
    feat={'traffic':(m[['n','clients','routes','rare','maxrare','unknown','n_max','unique_max','dominant_max','unique_fraction_min']].to_numpy(),np.arange(n),normal),'behavior':(c[behavior].to_numpy(),cm,np.flatnonzero(np.isin(cm,normal))),'response_behavior':(c[behavior+resp].to_numpy(),cm,np.flatnonzero(np.isin(cm,normal)))}
    audit={'events':len(d),'minutes':n,'positive_minutes':int(ym.sum()),'split':{'train':[0,t0],'calibration':[t0,t1],'test':[t1,n]},'train_normal_minutes':len(normal),'sequence_patterns':len(patterns),'train_sequences':len(train_seqs),'sequence_coverage':{k:float(np.isfinite(sr[ix]).mean()) for k,ix in [('train',tr),('calibration',va),('test',te)]},'client_minute_groups':len(c),'minute_features':len(m.columns),'client_features':len(behavior+resp)}
    return feat,m.to_numpy(),c[behavior+resp].to_numpy(),c.label.to_numpy(int),cm,ym,minutes,tr,va,te,normal,ss,audit

def fuse(a,b,s,w,mode):
    vals=np.stack([a,b,s]);ww=np.array(w)[:,None];valid=np.isfinite(vals);q=np.where(valid,vals,0)*ww
    if mode=='max':return np.max(q,axis=0)
    return q.sum(0)/np.maximum((valid*ww).sum(0),1e-12)
def two(a,b,w):
    return np.where(np.isfinite(b),w*a+(1-w)*np.nan_to_num(b),a)

def run(path,out,seeds):
    out.mkdir(parents=True,exist_ok=True);feat,m,c,cy,cm,y,mins,tr,va,te,normal,ss,audit=build(path);n=len(y);print('features ready',audit,flush=True);trials=[];results=[];pred=[]
    prepared={};r0=np.abs(m[:,0]-np.median(m[normal,0]))/max(.1,1.4826*np.median(np.abs(m[normal,0]-np.median(m[normal,0]))))
    for gn,(arr,ix,nn) in feat.items():
        med=np.median(arr[nn],axis=0);den=np.maximum(np.quantile(np.abs(arr[nn]-med),.95,axis=0),.05);z=np.clip((arr-med)/den,-1000,1000);ds=density(z,nn);ds=poolmax(ds,ix,n);ds=normal_tail(ds,normal);rr=poolmax(np.max(np.abs(z),axis=1),ix,n);rr=normal_tail(rr,normal);prepared[gn]=(z,ix,nn,ds,rr)
    for seed in seeds:
        opts=defaultdict(list);opts['B0_volume']=[('volume',r0)];b2=[]
        for gn,(z,ix,nn,ds,rr) in prepared.items():
            # Fit only normal-train observations; no test labels/features in fitting.
            for ms in (128,512):
                mdl=IsolationForest(n_estimators=80,max_samples=ms,random_state=seed,n_jobs=1).fit(z[nn]);si=poolmax(-mdl.score_samples(z),ix,n);si=normal_tail(si,normal);desc=f'{gn}:IF{ms}';opts['B1'].append((desc,si));opts['B0_multivariate'].append((gn,rr))
                for w in (.25,.5,.75):opts['B1+D'].append((f'{desc}:{w}',two(si,ds,w)));opts['B1+S'].append((f'{desc}:{w}',two(si,ss,w)))
                for w in ((.6,.3,.1),(.4,.4,.2),(.2,.6,.2),(.2,.2,.6)):
                    for mode in ('mean','max'):
                        s=fuse(si,ds,ss,w,mode);opts['B2'].append((f'{desc}:{w}:{mode}',s));b2.append((f'{desc}:{w}:{mode}',s))
                        opts['B2+R'].append((f'{desc}:{w}:{mode}:robust',.75*s+.25*rr))
        # Supervised weak-label model uses training labels only; separate from original B2.
        lms=[]
        for arr,labels,ix,train,kind in [(m,y,np.arange(n),tr,'minute'),(c,cy,cm,np.flatnonzero(cm<tr[-1]+1),'client')]:
            for leaf in (15,31):
                h=HistGradientBoostingClassifier(max_iter=150,max_leaf_nodes=leaf,learning_rate=.08,l2_regularization=2,random_state=seed,early_stopping=False).fit(arr[train],labels[train]);score=poolmax(h.predict_proba(arr)[:,1],ix,n);lms.append((f'{kind}:leaf{leaf}',score));opts['L_HGB'].append((f'{kind}:leaf{leaf}',score))
        for a,sa in lms[:2]:
            for b,sb in lms[2:]:
                for w in (.25,.5,.75):opts['L_fusion'].append((f'{a}+{b}:{w}',w*sa+(1-w)*sb))
        # Model selection entirely on calibration. Pick best B2 candidate then evaluate supervised fusion separately.
        bestb=max(b2,key=lambda v:(calibrate(v[1],va,y)[1]['f1'],-calibrate(v[1],va,y)[1]['fpr']))
        bs=normal_tail(bestb[1],normal);bs=bs/(1+bs)
        for desc,s in lms+opts['L_fusion']:
            for w in (.1,.25,.5):opts['B2+L'].append((bestb[0]+'+'+desc+f':{w}',w*bs+(1-w)*s))
        for name,config in opts.items():
            best=None
            for desc,s in config:
                th,v=calibrate(s,va,y);trials.append({'seed':seed,'model':name,'config':desc,'threshold':th,**v});key=(v['f1'],-v['fpr'],desc)
                if best is None or key>best[0]:best=(key,desc,s,th,v)
            _,desc,s,th,v=best;p=s[te]>th;r=old.metrics(y[te],p,s[te]);results.append({'seed':seed,'model':name,'config':desc,'threshold':th,'calibration_f1':v['f1'],'calibration_fpr':v['fpr'],**r,'both_targets':r['f1']>=.8 and r['fpr']<=.05});pred.extend((seed,name,mins[i].isoformat(),int(y[i]),int(pr),float(sc)) for i,pr,sc in zip(te,p,s[te]));print(seed,name,'cal',round(v['f1'],4),'test',round(r['f1'],4),'fpr',round(r['fpr'],4),flush=True)
        pd.DataFrame(results).to_csv(out/'metrics.csv',index=False);pd.DataFrame(trials).to_csv(out/'calibration_trials.csv',index=False);pd.DataFrame(pred,columns=['seed','model','minute','label','pred','score']).to_csv(out/'predictions.csv',index=False)
    pd.DataFrame(results).groupby('model').agg(mean_f1=('f1','mean'),mean_fpr=('fpr','mean'),mean_recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),both_targets=('both_targets','sum'),runs=('seed','count')).to_csv(out/'summary.csv');audit.update({'seeds':seeds,'provenance':'Organization Y verified source, 4 smallest complete vhosts by bytes; weak rule labels','scope':'exploratory local 60/20/20 replication; Y was previously assessed by frozen transfer; not untouched external holdout','feature_policy':'no rule predicates/raw method/status/UA/identifier; client ID used for grouping only, route hash for frequency only. Weak rule correlations may remain.','threshold_policy':'F1 maximized under FPR<=.05 on calibration only; strict > threshold on test. No test tuning.','limitations':'Four-vhost cohort, not all Y; inferred client histories; no authenticated sessions, exact deduplication or independently verified labels.'});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')

def main():
    p=argparse.ArgumentParser();p.add_argument('--canonical',type=Path,default=ROOT/'datasets'/'harici'/'organization-y-cohort-local.csv');p.add_argument('--out',type=Path,default=ROOT/'reports'/'hafta06_v8'/'behavior');p.add_argument('--seeds',type=int,nargs='+',default=[42,7,19,31,61]);a=p.parse_args()
    with threadpool_limits(1):run(a.canonical,a.out,a.seeds)
if __name__=='__main__':main()
