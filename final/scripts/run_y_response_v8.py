"""Normal-response-profile B2 extension for the predefined Y cohort.
Counts and categorical novelty are learned only from normal training minutes.
No label-rule strings, raw status/method/UA, or client identity features.
Exploratory Y local test, not a fresh source holdout (Y was used for transfer).
"""
from __future__ import annotations
import argparse,json,math
from collections import defaultdict,Counter,deque
from pathlib import Path
import numpy as np,pandas as pd
from sklearn.ensemble import IsolationForest
from threadpoolctl import threadpool_limits
from run_f1_v7 import ROOT,normal_tail,density,calibrate,old
from run_y_behavior_v8 import fuse,two

def build(path):
    d=pd.read_csv(path,usecols=['event_id','timestamp','client_id','request_target','response_bytes','is_anomaly'],dtype={'response_bytes':str,'client_id':str},keep_default_na=False)
    if d.event_id.duplicated().any() or not d.is_anomaly.isin([0,1]).all():raise ValueError('Invalid canonical')
    d['time']=pd.to_datetime(d.timestamp,utc=True);d=d.sort_values(['time','event_id']).reset_index(drop=True);minutes=pd.DatetimeIndex(d.time.dt.floor('min').unique());mi=minutes.get_indexer(d.time.dt.floor('min'));n=len(minutes);t0=int(.6*n);t1=int(.8*n);tr=np.arange(t0);va=np.arange(t0,t1);te=np.arange(t1,n);y=d.is_anomaly.to_numpy(int);ym=np.zeros(n,int);np.maximum.at(ym,mi,y);normal=tr[ym[tr]==0];refmask=np.isin(mi,normal)
    d['minute']=mi;d['bytes_log']=np.log1p(pd.to_numeric(d.response_bytes,errors='coerce').fillna(0).to_numpy());freq=d.loc[refmask,'response_bytes'].value_counts();cnt=d.response_bytes.map(freq).fillna(0).to_numpy(int)-refmask.astype(int);cnt=np.maximum(cnt,0)
    d['novel']=(cnt==0).astype(int);d['rare']=(cnt<=2).astype(int);d['rsize']=-np.log((cnt+1)/(refmask.sum()+len(freq)+1));
    # Frequency of coarse request structure + response size (not raw target strings).
    d['length_bin']=np.minimum(10,np.floor(np.log2(d.request_target.str.len()+1))).astype(int);d['depth_bin']=np.minimum(10,d.request_target.str.count('/')).astype(int);d['query']=d.request_target.str.contains('?',regex=False).astype(int);key=d.length_bin.astype(str)+'|'+d.depth_bin.astype(str)+'|'+d['query'].astype(str)+'|'+d.response_bytes
    fr=key[refmask].value_counts();cc=np.maximum(key.map(fr).fillna(0).to_numpy(int)-refmask.astype(int),0);d['profile_novel']=(cc==0).astype(int);d['profile_rarity']=-np.log((cc+1)/(refmask.sum()+len(fr)+1))
    grp=d.groupby(['minute','client_id'],sort=True);g=grp.agg(n=('novel','size'),unseen=('novel','sum'),rare=('rare','sum'),profile_unseen=('profile_novel','sum'),rsize=('rsize','mean'),maxr=('rsize','max'),profile_rarity=('profile_rarity','mean'),bytes_mean=('bytes_log','mean'),bytes_std=('bytes_log','std'),bytes_max=('bytes_log','max')).fillna(0).reset_index();g['unseen_frac']=g.unseen/g.n;g['rare_frac']=g.rare/g.n;g['phase']=np.digitize(g.minute,[t0,t1]);g['time_min']=minutes.asi8[g.minute]//(60*10**9);g=g.sort_values(['phase','client_id','time_min']).reset_index(drop=True)
    for w in (3,5,15,60):g[f'unseen{w}']=0.;g[f'active{w}']=0.;g[f'cnt{w}']=0.
    seqs=[[] for _ in range(n)];normal_seqs=[]
    for _,c in g.groupby(['phase','client_id'],sort=False):
        ix=c.index.to_numpy();t=c.time_min.to_numpy();un=c.unseen.to_numpy();count=c.n.to_numpy();m=c.minute.to_numpy();nu=np.r_[0,np.cumsum(un)];na=np.r_[0,np.cumsum(count)];nact=np.r_[0,np.cumsum(un>0)]
        for w in (3,5,15,60):
            left=np.searchsorted(t,t-w+1);right=np.arange(1,len(c)+1);g.loc[ix,f'unseen{w}']=nu[right]-nu[left];g.loc[ix,f'active{w}']=nact[right]-nact[left];g.loc[ix,f'cnt{w}']=na[right]-na[left]
        tokens=[f'{min(4,int(math.log2(a+1)))}:{min(3,int(math.log2(b+1)))}:{min(3,int(3.999*b/max(1,a)))}' for a,b in zip(count,un)];hist=deque()
        for j,minute in enumerate(m):
            while hist and t[j]-t[hist[0]]>15:hist.popleft()
            hist.append(j)
            if len(hist)>=2:
                h=list(hist)[-16:];s=tuple(tokens[k] for k in h);seqs[minute].append(s)
                if minute<t0 and all(ym[m[k]]==0 for k in h):normal_seqs.append(s)
    patterns=old.prefixspan(normal_seqs,min_support=.02,max_len=3,max_patterns=120)
    if not patterns:raise ValueError('No normal response-sequence patterns')
    pairs=Counter(p for s in normal_seqs for p in zip(s,s[1:]));pre=Counter()
    for (a,b),k in pairs.items():pre[a]+=k
    vocab=max(2,len({a for a,b in pairs}|{b for a,b in pairs}));mx=max(v for _,v in patterns);sr=np.full(n,np.nan)
    for i,ss in enumerate(seqs):
        if ss:sr[i]=max(.5*(1-max((v/mx for p,v in patterns if old.subseq(p,s)),default=0))+.5*sum(-math.log((pairs[a,b]+1)/(pre[a]+vocab)) for a,b in zip(s,s[1:]))/(len(s)-1)/math.log(vocab) for s in ss)
    sn=normal[np.isfinite(sr[normal])];ss=normal_tail(sr,sn);ss[~np.isfinite(sr)]=np.nan
    m=d.groupby('minute').agg(n=('novel','size'),unseen=('novel','sum'),rare=('rare','sum'),profile_unseen=('profile_novel','sum'),clients=('client_id','nunique'),rsize=('rsize','mean'),profile_rarity=('profile_rarity','mean'),size_var=('bytes_log','std')).fillna(0);m['unseen_frac']=m.unseen/m.n;m['rare_frac']=m.rare/m.n;m['profile_frac']=m.profile_unseen/m.n
    gf=['unseen','rare','profile_unseen','unseen_frac','rare_frac','rsize','maxr','profile_rarity','bytes_mean','bytes_std','bytes_max']+[f'{z}{w}' for w in (3,5,15,60) for z in ('unseen','active','cnt')]
    ag=g.groupby('minute')[gf].max();ag.columns=['client_'+s for s in ag.columns];m=m.join(ag).fillna(0)
    cols1=['unseen','rare','unseen_frac','rare_frac','client_unseen','client_unseen_frac','client_unseen3','client_active3','client_unseen5','client_active5','client_unseen15','client_active15','client_unseen60','client_active60']
    cols2=cols1+['n','clients','profile_frac','profile_unseen','client_profile_unseen','rsize','profile_rarity','client_maxr','client_profile_rarity','size_var','client_bytes_mean','client_bytes_std','client_bytes_max']
    cols3=['unseen','unseen_frac','client_unseen','client_active3','client_active5','client_active15','client_unseen5','client_unseen15']
    features={name:np.log1p(np.maximum(0,m[c].to_numpy())) for name,c in [('rarity',cols1),('profile',cols2),('compact',cols3)]}
    # Simple interpretable normal-response novelty comparator, separately from B2.
    scores={col:normal_tail(np.log1p(m[col].to_numpy()),normal) for col in cols1+['profile_unseen','profile_frac','client_profile_unseen']}
    for a,b in [('unseen','client_active5'),('unseen_frac','client_active15'),('unseen','client_active15'),('client_unseen','client_active15'),('client_unseen5','client_active5'),('client_unseen','client_unseen_frac')]:
        scores[a+'+'+b]=scores[a]+scores[b]
    audit={'events':len(d),'minutes':n,'train_normal_events':int(refmask.sum()),'train_normal_minutes':len(normal),'normal_response_size_categories':len(freq),'sequence_patterns':len(patterns),'normal_train_sequences':len(normal_seqs),'sequence_coverage':{'train':float(np.isfinite(sr[tr]).mean()),'calibration':float(np.isfinite(sr[va]).mean()),'test':float(np.isfinite(sr[te]).mean())},'split':{'train':[0,t0],'calibration':[t0,t1],'test':[t1,n]},'feature_groups':{'rarity':cols1,'profile':cols2,'compact':cols3},'calibration_unseen_response_rate_positive_events':float(d.loc[(mi>=t0)&(mi<t1)&(y==1),'novel'].mean()),'calibration_seen_response_rate_negative_events':float(1-d.loc[(mi>=t0)&(mi<t1)&(y==0),'novel'].mean())}
    return features,scores,ss,ym,minutes,tr,va,te,normal,audit

def run(path,out,seeds):
    out.mkdir(parents=True,exist_ok=True);features,nov,ss,y,mins,tr,va,te,normal,audit=build(path);print('response features ready',audit,flush=True);trials=[];results=[];pred=[];prepared={}
    limit=.04  # fixed safety margin below project max .05, before this evaluation
    def cal(s):return calibrate(s,va,y,limit=limit)
    bestn=max(nov.items(),key=lambda v:(cal(v[1])[1]['f1'],-cal(v[1])[1]['fpr'],v[0]));nv=bestn[1]
    for name,arr in features.items():
        med=np.median(arr[normal],axis=0);den=np.maximum(np.quantile(np.abs(arr[normal]-med),.95,axis=0),.02);z=np.clip((arr-med)/den,-1000,1000);ds=density(z,normal);prepared[name]=(z,normal_tail(ds,normal))
    for seed in seeds:
        opts=defaultdict(list);opts['N_response_novelty']=list(nov.items())
        for name,(z,ds) in prepared.items():
            for ms in (128,512):
                si=normal_tail(-IsolationForest(n_estimators=100,max_samples=ms,random_state=seed,n_jobs=1).fit(z[normal]).score_samples(z),normal);desc=f'{name}:{ms}';opts['B1_response'].append((desc,si))
                for w in (.25,.5,.75):opts['B1+D_response'].append((f'{desc}:{w}',two(si,ds,w)));opts['B1+S_response'].append((f'{desc}:{w}',two(si,ss,w)))
                for w in ((.6,.3,.1),(.4,.4,.2),(.2,.6,.2),(.2,.2,.6),(.1,.8,.1)):
                    for mode in ('mean','max'):
                        s=fuse(si,ds,ss,w,mode);desc2=f'{desc}:{w}:{mode}';opts['B2_response'].append((desc2,s))
                        for nw in (.25,.5,.75):opts['B2+N_response'].append((desc2+f':N{nw}',(1-nw)*s+nw*nv))
        for model,choices in opts.items():
            best=None
            for desc,s in choices:
                th,vm=cal(s);trials.append({'seed':seed,'model':model,'config':desc,'threshold':th,**vm});key=(vm['f1'],-vm['fpr'],desc)
                if best is None or key>best[0]:best=(key,desc,s,th,vm)
            _,desc,s,th,vm=best;p=s[te]>th;em=old.metrics(y[te],p,s[te]);results.append({'seed':seed,'model':model,'config':desc,'threshold':th,'calibration_f1':vm['f1'],'calibration_fpr':vm['fpr'],**em,'both_targets':em['f1']>=.8 and em['fpr']<=.05});pred.extend((seed,model,mins[i].isoformat(),int(y[i]),int(q),float(sc)) for i,q,sc in zip(te,p,s[te]));print(seed,model,'cal',round(vm['f1'],4),'test',round(em['f1'],4),'fpr',round(em['fpr'],4),flush=True)
        pd.DataFrame(results).to_csv(out/'metrics.csv',index=False);pd.DataFrame(trials).to_csv(out/'calibration_trials.csv',index=False);pd.DataFrame(pred,columns=['seed','model','minute','label','pred','score']).to_csv(out/'predictions.csv',index=False)
    pd.DataFrame(results).groupby('model').agg(mean_f1=('f1','mean'),mean_fpr=('fpr','mean'),mean_recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),both_targets=('both_targets','sum'),runs=('seed','count')).to_csv(out/'summary.csv');audit.update({'seeds':seeds,'scope':'4 complete size-selected vhosts; exploratory local Y chronological split; same development dataset previously evaluated','normal_fit':'normal training minute events only, exact response size frequency, leave-one-out for own normal training event; no rule-match signals','threshold_policy':'selection on validation only; FPR<=.04 safety margin, test target FPR<=.05','limitations':'Weak rule labels, indirect correlations with response sizes; no independent adjudication, no exact duplicate removal; not full Y or external transfer. B2+N is additional model, B2_response contains original KMeans/DBSCAN/IF/PrefixSpan.'});(out/'audit.json').write_text(json.dumps(audit,indent=2),encoding='utf-8')
def main():
    p=argparse.ArgumentParser();p.add_argument('--canonical',type=Path,default=ROOT/'datasets'/'harici'/'organization-y-cohort-local.csv');p.add_argument('--out',type=Path,default=ROOT/'reports'/'hafta06_v8'/'response');p.add_argument('--seeds',nargs='+',type=int,default=[42,7,19,31,61]);a=p.parse_args()
    with threadpool_limits(1):run(a.canonical,a.out,a.seeds)
if __name__=='__main__':main()
