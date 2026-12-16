from __future__ import annotations
import argparse, json, math
from collections import Counter, defaultdict, deque
from pathlib import Path
from types import SimpleNamespace
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans, DBSCAN
from sklearn.neighbors import NearestNeighbors
from sklearn.ensemble import IsolationForest
from threadpoolctl import threadpool_limits
import hedef_deney as old


def feature_matrix(groups, labels):
    ref=Counter(e[2] for m,es in groups.items() if labels[m]['split']=='train' and labels[m]['label']==0 for e in es)
    total=sum(ref.values()); hist={}; rows=[]; xx=[]; names=None
    for m,es in sorted(groups.items()):
        r=labels[m]; split=r['split']
        if split=='excluded': continue
        es=sorted(es,key=lambda e:e[0]); n=len(es); routes=Counter(e[2] for e in es); sessions=defaultdict(list)
        for t,s,p,status,_,method in es:
            if s: sessions[s].append((t,p,status))
        f={'log_count':np.log1p(n),'route_diversity':len(routes),'session_ratio':len(sessions)/n,'unseen_routes':sum(c for p,c in routes.items() if p not in ref)/n,'route_surprisal':max(-math.log((ref[p]+1)/(total+len(ref)+1)) for p in routes),'rate_4xx':sum(400<=e[3]<500 for e in es)/n,'rate_3xx':sum(300<=e[3]<400 for e in es)/n,'rate_5xx':sum(500<=e[3]<600 for e in es)/n}
        # No raw payloads, raw user agents, IPs, source-rule IDs or exact rule tests.
        stats=defaultdict(list)
        for sid,items in sessions.items():
            h=hist.setdefault((split,sid),deque());last=items[-1][0]
            while h and (last-h[0][0]).total_seconds()>900:h.popleft()
            h.extend(items)
            for w,seq in [('1m',items),('5m',[e for e in h if (last-e[0]).total_seconds()<=300]),('15m',list(h))]:
                rr=Counter(e[1] for e in seq);nr=len(seq);prob=np.array(list(rr.values()))/nr
                stats['burst_'+w].append(np.log1p(nr));stats['unique_'+w].append(np.log1p(len(rr)));stats['novel_'+w].append(sum(c for p,c in rr.items() if p not in ref)/nr);stats['entropy_'+w].append(float(-(prob*np.log(prob)).sum()));stats['errors_'+w].append(sum(400<=e[2]<600 for e in seq)/nr);stats['error_count_'+w].append(np.log1p(sum(400<=e[2]<600 for e in seq)));stats['redirects_'+w].append(sum(300<=e[2]<400 for e in seq)/nr)
        for w in ('1m','5m','15m'):
            for k in ('burst','unique','novel','entropy','errors','error_count','redirects'):
                a=stats[k+'_'+w];f['max_'+k+'_'+w]=max(a,default=0.)
        if names is None:names=list(f)
        xx.append([f[k] for k in names]);rows.append({'minute':m.isoformat(),'split':split,'label':r['label']})
    return rows,np.array(xx,float),names

def tail(x,tr):
    q50,q99=np.quantile(x[tr],[.5,.99]);return np.maximum(0,(x-q50)/max(q99-q50,1e-6))

def main():
    p=argparse.ArgumentParser();p.add_argument('--events',required=True);p.add_argument('--labels',required=True);p.add_argument('--out',required=True);p.add_argument('--validation-only',action='store_true');a=p.parse_args();out=Path(a.out);out.mkdir(parents=True,exist_ok=True)
    g,l,audit=old.read_input(SimpleNamespace(mode='external',events=a.events,labels=a.labels));base,_,_,_=old.features(g,l,False);rows,x,names=feature_matrix(g,l);assert [r['minute'] for r in rows]==[r['minute'] for r in base]
    train=np.array([i for i,r in enumerate(rows) if r['split']=='train' and r['label']==0]);val=np.array([i for i,r in enumerate(rows) if r['split']=='validation']);test=np.array([i for i,r in enumerate(rows) if r['split']=='test']);yv=np.array([rows[i]['label'] for i in val]);m3,_,_=old.seq_scores(base,train);seq=tail(m3,train[np.isfinite(m3[train])]);print('features',x.shape,'train',len(train),'val',len(val),'test',len(test),flush=True)
    cols={'traffic':list(range(8)),'behavior':[i for i,n in enumerate(names) if n.startswith(('max_burst','max_unique','max_novel','max_entropy')) or n in ('log_count','route_diversity','unseen_routes','route_surprisal')],'behavior_status':list(range(len(names)))}
    selected={}; details=[]; predictions=[]
    with threadpool_limits(1):
        for seed in old.SEEDS:
            trials=defaultdict(list)
            for name,ix in cols.items():
                z=x[:,ix];med=np.median(z[train],axis=0);scale=np.maximum(np.quantile(np.abs(z[train]-med),.95,axis=0),.01);z=(z-med)/scale;tr=z[train]
                for nm,v in [('positive',z.max(axis=1)),('absolute',np.abs(z).max(axis=1))]:trials['B0_multi'].append((name+':'+nm,tail(v,train)))
                km=KMeans(n_clusters=4,n_init=4,random_state=seed).fit(tr);kd=np.min(np.linalg.norm(z[:,None,:]-km.cluster_centers_[None,:,:],axis=2),axis=1);nr=NearestNeighbors(n_neighbors=5).fit(tr).kneighbors(tr)[0][:,-1];eps=max(1e-6,float(np.quantile(nr,.8)));db=DBSCAN(eps=eps,min_samples=5).fit(tr);core=tr[db.core_sample_indices_];dd=NearestNeighbors(n_neighbors=1).fit(core).kneighbors(z)[0][:,0] if len(core) else kd;dens=.5*tail(kd,train)+.5*tail(dd,train)
                for samples in (128,512):
                    iso=IsolationForest(n_estimators=80,max_samples=samples,random_state=seed,n_jobs=1).fit(tr);isc=tail(-iso.score_samples(z),train);desc=name+':'+str(samples);trials['B1'].append((desc,isc))
                    for w in (.25,.5,.75):
                        trials['B1+D'].append((desc+':'+str(w),old.combine([isc,dens],[w,1-w])));trials['B1+S'].append((desc+':'+str(w),old.combine([isc,seq],[w,1-w])))
                    for w in ((.6,.3,.1),(.3,.6,.1),(.4,.3,.3)):
                        trials['B2'].append((desc+':mean:'+str(w),old.combine([isc,dens,seq],w)));trials['B2'].append((desc+':max:'+str(w),np.nanmax(np.vstack([isc,dens,seq])*np.array(w)[:,None],axis=0)))
            cnt=x[:,0];md=np.median(cnt[train]);trials['B0']=[('original_count',np.abs(cnt-md)/max(.1,1.4826*np.median(np.abs(cnt[train]-md))))]; selected[seed]={}
            for model,opts in trials.items():
                candidates=[]
                for desc,s in opts:
                    t,vm=old.calibrate(s,val,yv);candidates.append((vm['f1'],-vm['fpr'],desc,t,vm,s))
                _,_,desc,t,vm,s=max(candidates,key=lambda v:v[:3]);selected[seed][model]=(desc,t,vm,s);details.append({'seed':seed,'model':model,'config':desc,'threshold':t,'val_f1':vm['f1'],'val_fpr':vm['fpr']})
            print(seed,[(k,round(v[2]['f1'],4),v[0]) for k,v in selected[seed].items()],flush=True)
    pd.DataFrame(details).to_csv(out/'validation.csv',index=False)
    if a.validation_only:return
    # This previously exposed test is only a retrospective comparison, NOT a fresh holdout.
    yt=np.array([rows[i]['label'] for i in test]);res=[]
    for seed,ms in selected.items():
        for model,(desc,t,vm,s) in ms.items():
            pr=s[test]>t;met=old.metrics(yt,pr,s[test]);res.append({'seed':seed,'model':model,'config':desc,'val_f1':vm['f1'],'val_fpr':vm['fpr'],**met})
            for i,p,sc in zip(test,pr,s[test]):predictions.append({'seed':seed,'model':model,'minute':rows[i]['minute'],'label':rows[i]['label'],'pred':int(p),'score':float(sc)})
    df=pd.DataFrame(res);df.to_csv(out/'metrics.csv',index=False);pd.DataFrame(predictions).to_csv(out/'predictions.csv',index=False);summary=df.groupby('model')[['val_f1','val_fpr','f1','fpr','precision','recall']].mean();summary.to_csv(out/'summary.csv');print(summary,flush=True)
    (out/'audit.json').write_text(json.dumps({'feature_names':names,'sets':{k:[names[i] for i in v] for k,v in cols.items()},'test_previous_exposure':True,'selection':'validation only; FPR <= 5%; no raw payloads, user agent, IP or rule IDs; rule labels are weak; status may overlap rule definitions','split_counts':dict(Counter(r['split'] for r in rows))},indent=2))
if __name__=='__main__':main()
