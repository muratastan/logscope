from __future__ import annotations
import argparse, csv, hashlib, itertools, json, math, re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans, DBSCAN
from sklearn.ensemble import IsolationForest
from sklearn.metrics import confusion_matrix, average_precision_score, silhouette_score
from sklearn.neighbors import NearestNeighbors
from threadpoolctl import threadpool_limits

SEEDS=(11,23,42,71,97)
CONDITIONS=('B0','B1','B1+D','B1+S','B2')
FLOORS={'log_count':.05,'rate_4xx':.005,'rate_5xx':.005,'log_p50':.03,'log_p95':.03,'sessions_per_request':.01,'route_diversity':.5,'mean_interval':.02,'rare_route_ratio':.01,'failed_login_rate':.005}

def stamp(x):
    t=datetime.fromisoformat(str(x).replace('Z','+00:00'))
    if t.utcoffset() is None: raise ValueError('Timezone required for every timestamp')
    return t.astimezone(timezone.utc)

def minute(t): return t.replace(second=0,microsecond=0)
def sha(path):
    with open(path,'rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()

def read_input(args):
    groups=defaultdict(list); labels={}; seen=set(); crossing=defaultdict(set)
    if args.mode=='offline':
        with open(args.labels,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):
                m=minute(stamp(r['minute_start_utc']))
                if m in labels: raise ValueError('Duplicate minute label')
                if r['ground_truth'] not in ('normal','anomaly'): raise ValueError('Bad label')
                labels[m]={'label':int(r['ground_truth']=='anomaly'),'split':r['split'],'seed':r['seed'],'scenario':r['scenario_code'],'count':int(r['request_count'])}
        with open(args.events,encoding='utf-8-sig') as f:
            for line in f:
                r=json.loads(line); t=stamp(r['occurred_at']); m=minute(t); uid=r['event_uid']
                if uid in seen or m not in labels: raise ValueError('Duplicate event or missing label minute')
                seen.add(uid); groups[m].append((t,r.get('session_ref'),r['route_template'],r['status_code'],float(r['duration_ms']),r['http_method']))
        if set(labels)!=set(groups) or any(len(groups[m])!=r['count'] for m,r in labels.items()): raise ValueError('Manifest mismatch')
        origin='OFFLINE_SIMULATION_NOT_REAL_HTTP'
    else:
        truth={}
        with open(args.labels,encoding='utf-8-sig',newline='') as f:
            for r in csv.DictReader(f):
                uid=r['event_id']; y=r['is_anomaly']
                if uid in truth or y not in ('0','1'): raise ValueError('Duplicate or invalid truth label')
                truth[uid]=int(y)
        minute_truth=defaultdict(list)
        with open(args.events,encoding='utf-8-sig',newline='') as f:
            reader=csv.DictReader(f)
            required={'event_id','timestamp','session_id','route','status','method'}
            if not required.issubset(reader.fieldnames or []): raise ValueError('Required event columns: '+str(sorted(required)))
            for r in reader:
                uid=r['event_id']; t=stamp(r['timestamp']); m=minute(t)
                if uid in seen or uid not in truth: raise ValueError('Duplicate event ID or missing ground truth')
                seen.add(uid); route=r['route']; session=r['session_id'].strip()
                if not route.startswith('/') or '?' in route or '#' in route: raise ValueError('Use privacy-safe route templates; no raw query strings')
                if not session: session=None
                duration=r.get('duration_ms','').strip()
                groups[m].append((t,session,route,int(r['status']),float(duration) if duration else None,r['method']))
                minute_truth[m].append(truth[uid])
        if seen!=set(truth): raise ValueError('Event and truth IDs must match exactly')
        minutes=sorted(groups); a=int(.6*len(minutes)); b=int(.8*len(minutes))
        for i,m in enumerate(minutes):
            labels[m]={'label':max(minute_truth[m]),'split':'train' if i<a else 'validation' if i<b else 'test','seed':None,'scenario':'external','count':len(groups[m])}
        origin='EXTERNAL_SOURCE_USER_SUPPLIED_NOT_INDEPENDENTLY_AUTHENTICATED'
    if not groups: raise ValueError('No records')
    rank={'train':0,'validation':1,'test':2}; ordered=[rank[labels[m]['split']] for m in sorted(groups) if labels[m]['split']!='excluded']
    if ordered!=sorted(ordered) or set(ordered)!={0,1,2}: raise ValueError('Chronological train/validation/test required')
    for m,events in groups.items():
        split=labels[m]['split']
        for t,s,r,status,d,method in events:
            if not 100<=int(status)<=599 or (d is not None and (not math.isfinite(d) or d<0)): raise ValueError('Invalid status or duration')
            if s and split!='excluded': crossing[s].add(split)
    bad={s for s,parts in crossing.items() if len(parts)>1}
    # A crossing session would contaminate adjacent route histories. Exclude full
    # affected windows before feature fitting; never remove windows by their label.
    dropped=[]
    if bad:
        for m,events in groups.items():
            if labels[m]['split']!='excluded' and any(s in bad for _,s,*_ in events):
                labels[m]['split']='excluded'; dropped.append(m)
    audit={'source':origin,'input_sha256':{'events':sha(args.events),'labels':sha(args.labels)},'events':len(seen),'observed_minutes':len(groups),'cross_split_sessions':len(bad),'excluded_crossing_windows':len(dropped),'traffic_seeds':sorted({v['seed'] for v in labels.values() if v['seed'] is not None}), 'minute_label_rule':'any externally labeled anomalous event' if args.mode=='external' else 'separate supplied minute manifest'}
    return groups,labels,audit

def features(groups,labels,offline):
    trainroutes=Counter(e[2] for m,es in groups.items() if labels[m]['split']=='train' and labels[m]['label']==0 for e in es)
    if not trainroutes: raise ValueError('No normal training routes')
    total=sum(trainroutes.values()); common={r for r,c in trainroutes.items() if c/total>=.025} or {trainroutes.most_common(1)[0][0]}
    normal_train=[e for m,es in groups.items() if labels[m]['split']=='train' and labels[m]['label']==0 for e in es]
    # Optional latency availability is established exclusively on normal training.
    latency=all(e[4] is not None for e in normal_train)
    names=['log_count','rate_4xx','rate_5xx']+(['log_p50','log_p95'] if latency else [])+['sessions_per_request','route_diversity','mean_interval','rare_route_ratio']+(['failed_login_rate'] if offline else [])
    rows=[]; x=[]; hist={}; missing_latency=0; tied_sequences=0
    for m,es in sorted(groups.items()):
        r=labels[m]; split=r['split']
        if split=='excluded': continue
        es=sorted(es,key=lambda e:e[0]); n=len(es); times=[e[0] for e in es]; routes=[e[2] for e in es]; status=[e[3] for e in es]; sessions=defaultdict(list)
        for t,s,p,*_ in es:
            if s: sessions[s].append((t,p))
        seq=[]
        for sid,items in sessions.items():
            key=(split,sid); past=hist.get(key,[]); start=items[0][0]
            history=([v for v in past if 0<=(start-v[0]).total_seconds()<=300]+items)[-32:]; hist[key]=history
            if len(history)>=2:
                if not offline and len({a for a,_ in history})!=len(history):
                    tied_sequences+=1; continue
                seq.append(tuple(p for _,p in history))
        values=[np.log1p(n),sum(400<=s<500 for s in status)/n,sum(500<=s<600 for s in status)/n]
        if latency:
            dur=[e[4] for e in es]
            if any(d is None for d in dur):
                missing_latency+=1; raise ValueError('Latency learned in train but absent in later windows; use consistently measured or omitted latency')
            values.extend(np.log1p(np.percentile(dur,[50,95])))
        values.extend([len(sessions)/n,len(set(routes)),np.mean([(b-a).total_seconds() for a,b in zip(times,times[1:])]) if n>1 else 60.,sum(p not in common for p in routes)/n])
        if offline: values.append(sum(p.startswith('/auth/login/') and 400<=s<500 for p,s in zip(routes,status))/n)
        rows.append({'minute':m.isoformat(),'split':split,'label':r['label'],'scenario':r['scenario'],'sequences':seq,'requests':n});x.append(values)
    return rows,np.array(x,float),names,{'latency_used':latency,'ambiguous_sequence_groups_skipped':tied_sequences,'train_common_routes':len(common)}

def prefixspan(seqs,min_support=.04,max_len=3,max_patterns=120):
    # Prefix-projected sequence database; support counts each sequence once.
    if not seqs: return []
    limit=max(2,math.ceil(len(seqs)*min_support)); out=[]
    def mine(prefix,projected):
        counts=Counter()
        for s in projected: counts.update(set(s))
        for token,count in sorted(counts.items(),key=lambda v:(-v[1],v[0])):
            if count<limit: continue
            pat=prefix+(token,)
            if len(pat)>=2: out.append((pat,count))
            if len(pat)<max_len:
                mine(pat,[s[s.index(token)+1:] for s in projected if token in s])
    mine((),seqs)
    return sorted(out,key=lambda v:(-v[1],-len(v[0]),v[0]))[:max_patterns]

def subseq(p,s):
    it=iter(s); return all(any(t==v for v in it) for t in p)

def seq_scores(rows,train):
    seqs=[s for i in train for s in rows[i]['sequences']]; patterns=prefixspan(seqs)
    if not patterns: raise ValueError('No real usable training sequences / frequent patterns: cannot claim B1+S or B2')
    mx=max(v for _,v in patterns); pairs=Counter(pair for s in seqs for pair in zip(s,s[1:]))
    score=[]
    for r in rows:
        seq=r['sequences']
        if not seq: score.append(np.nan); continue
        mismatch=[1-max((v/mx for p,v in patterns if subseq(p,s)),default=0) for s in seq]
        ps=[pair for s in seq for pair in zip(s,s[1:])]
        novelty=sum(p not in pairs for p in ps)/len(ps) if ps else np.mean(mismatch)
        score.append(.5*np.mean(mismatch)+.5*novelty)
    return np.array(score),len(patterns),len(seqs)

def scaled_tail(values,train):
    ref=values[train]; med=float(np.median(ref)); scale=max(float(np.percentile(ref,95)-med),float(np.std(ref)),1e-8)
    return np.maximum(0,(values-med)/scale)

def old_ecdf(values,train):
    return np.searchsorted(np.sort(values[train]),values,side='right')/len(train)

def metrics(y,pred,score):
    tn,fp,fn,tp=map(int,confusion_matrix(y,pred,labels=[0,1]).ravel()); den=2*tp+fp+fn
    return {'f1':2*tp/den if den else 0.,'fpr':fp/(tn+fp) if tn+fp else None,'precision':tp/(tp+fp) if tp+fp else 0.,'recall':tp/(tp+fn) if tp+fn else 0.,'tn':tn,'fp':fp,'fn':fn,'tp':tp,'average_precision':float(average_precision_score(y,score))}

def calibrate(scores,indices,y):
    # Select only on validation. Prediction is strict > threshold, including ties.
    s=scores[indices]; normal=s[y==0]; anomal=s[y==1]
    if len(normal)<20 or len(anomal)<1: raise ValueError('Need >=20 normal and >=1 anomaly validation windows')
    unique=np.unique(s); candidates=np.r_[np.nextafter(unique[0],-np.inf),unique]
    fp=len(normal)-np.searchsorted(np.sort(normal),candidates,side='right'); tp=len(anomal)-np.searchsorted(np.sort(anomal),candidates,side='right'); fn=len(anomal)-tp
    f1=np.divide(2*tp,2*tp+fp+fn,out=np.zeros(len(tp),float),where=(2*tp+fp+fn)>0)
    valid=np.where(fp/len(normal)<=.05+1e-12)[0]; j=max(valid,key=lambda i:(f1[i],-fp[i],candidates[i]))
    threshold=float(candidates[j]); return threshold,metrics(y,s>threshold,s)

def combine(arrs,weights):
    stack=np.array(arrs); w=np.array(weights)[:,None]; available=np.isfinite(stack)
    return (np.nan_to_num(stack,nan=0)*w).sum(axis=0)/(available*w).sum(axis=0)

def run_seed(rows,x,names,seed,m3,train,val,test):
    yv=np.array([rows[i]['label'] for i in val]); yt=np.array([rows[i]['label'] for i in test]); normal=x[train]
    med=np.median(normal,axis=0); q25,q75=np.percentile(normal,[25,75],axis=0)
    scale=np.maximum(q75-q25,np.array([FLOORS[n] for n in names])); z=(x-med)/scale; tr=z[train]
    kms=[]
    for k in range(2,min(6,len(train)-1)+1):
        km=KMeans(n_clusters=k,n_init=10,random_state=seed).fit(tr)
        if len(set(km.labels_))>1: kms.append((silhouette_score(tr,km.labels_,sample_size=min(1000,len(tr)),random_state=seed),-k,km))
    if not kms: raise ValueError('No distinct clusters in normal train')
    km=max(kms,key=lambda a:a[:2])[2]
    kd=np.min(np.linalg.norm(z[:,None,:]-km.cluster_centers_[None,:,:],axis=2),axis=1)
    n=min(5,len(tr)); nr=NearestNeighbors(n_neighbors=n).fit(tr).kneighbors(tr)[0][:,-1]
    eps=max(1e-5,float(np.quantile(nr,.8))); db=DBSCAN(eps=eps,min_samples=n).fit(tr); core=tr[db.core_sample_indices_]
    if not len(core): raise ValueError('DBSCAN found no core points; cannot claim density module')
    dd=NearestNeighbors(n_neighbors=1).fit(core).kneighbors(z)[0][:,0]
    forest=IsolationForest(n_estimators=160,random_state=seed,n_jobs=1).fit(tr); iso=-forest.score_samples(z)
    density=.65*scaled_tail(kd,train)+.35*scaled_tail(dd,train); isolation=scaled_tail(iso,train)
    # Sequence score on the same continuous scale; missing sequences are not zero anomaly scores.
    m3_train=train[np.isfinite(m3[train])]; sequence=scaled_tail(m3,m3_train)
    baseline=np.abs(x[:,0]-med[0])/max(.1,1.4826*np.median(np.abs(normal[:,0]-med[0])))
    # Every candidate is defined before looking at test outcomes. Only validation determines weights and thresholds.
    candidates={'B0':[((),baseline)],'B1':[((),isolation)],
      'B1+D':[((a,1-a),combine([isolation,density],[a,1-a])) for a in (.25,.5,.75)],
      'B1+S':[((a,1-a),combine([isolation,sequence],[a,1-a])) for a in (.25,.5,.75)],
      'B2':[((a,b,c),combine([isolation,density,sequence],[a,b,c])) for a,b,c in itertools.product((.1,.2,.3,.4,.5,.6,.7,.8),repeat=3) if abs(a+b+c-1)<1e-8]}
    # Include balanced positive fixed choices; all B2 weights must remain nonzero.
    candidates['B2'] += [((.50,.30,.20),combine([isolation,density,sequence],[.50,.30,.20])),((.34,.33,.33),combine([isolation,density,sequence],[.34,.33,.33]))]
    selected={}
    for name,opts in candidates.items():
        trial=[]
        for weights,score in opts:
            threshold,vm=calibrate(score,val,yv); trial.append((vm['f1'],-vm['fpr'],weights,threshold,vm,score))
        _,_,w,t,vm,s=max(trial,key=lambda a:(a[0],a[1],a[2]))
        selected[name]=(w,t,vm,s)
    result={}; predictions={}
    for name,(w,t,vm,s) in selected.items():
        # Test labels are accessed only here, after selection for all conditions.
        pred=s[test]>t; result[name]={'weights':list(w),'threshold':t,'validation':vm,'test':metrics(yt,pred,s[test])}; predictions[name]=(s[test],pred)
    return result,predictions,{'kmeans_k':int(km.n_clusters),'dbscan_eps':eps,'dbscan_core':len(core),'isolation_trees':160}

def main():
    parser=argparse.ArgumentParser(); parser.add_argument('--mode',choices=['offline','external'],required=True); parser.add_argument('--events',required=True); parser.add_argument('--labels',required=True); parser.add_argument('--out',required=True); args=parser.parse_args()
    out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
    groups,labels,audit=read_input(args); rows,x,names,fa=features(groups,labels,args.mode=='offline'); train=np.array([i for i,r in enumerate(rows) if r['split']=='train' and r['label']==0]); val=np.array([i for i,r in enumerate(rows) if r['split']=='validation']);test=np.array([i for i,r in enumerate(rows) if r['split']=='test']);
    if len(train)<30 or not len(val) or not len(test): raise ValueError('Insufficient chronological labeled data')
    if set(rows[i]['label'] for i in test)!={0,1}: raise ValueError('Both classes required on test')
    m3,npats,nseq=seq_scores(rows,train); coverage={p:float(np.mean([np.isfinite(m3[i]) for i,r in enumerate(rows) if r['split']==p])) for p in ('train','validation','test')}
    if min(coverage.values())<=0: raise ValueError('No usable sequences in a split; full B2 is not measurable')
    results={}; rows_out=[]; predictions=[]
    with threadpool_limits(limits=1):
        for seed in SEEDS:
            result,pred,details=run_seed(rows,x,names,seed,m3,train,val,test); results[str(seed)]={'conditions':result,'details':details}
            for name,m in result.items():
                rows_out.append({'model_seed':seed,'condition':name,**m['test'],'validation_f1':m['validation']['f1'],'validation_fpr':m['validation']['fpr'],'weights':json.dumps(m['weights']),'threshold':m['threshold']})
            for pos,i in enumerate(test):
                rr={'model_seed':seed,'minute':rows[i]['minute'],'label':rows[i]['label'],'scenario':rows[i]['scenario'],'m3_available':bool(np.isfinite(m3[i]))}
                for k,(scores,decisions) in pred.items(): rr[k+'_score']=float(scores[pos]);rr[k+'_pred']=int(decisions[pos])
                predictions.append(rr)
    frame=pd.DataFrame(rows_out);frame.to_csv(out/'metrics_by_seed.csv',index=False);pd.DataFrame(predictions).to_csv(out/'test_predictions.csv',index=False)
    summary={}
    for name,rs in frame.groupby('condition',sort=False):
        summary[name]={'mean_f1':float(rs.f1.mean()),'mean_fpr':float(rs.fpr.mean()),'min_f1':float(rs.f1.min()),'max_fpr':float(rs.fpr.max()),'both_targets_runs':int(((rs.f1>=.8)&(rs.fpr<=.05)).sum())}
    counts=Counter((r['split'],r['label']) for r in rows)
    report={'audit':audit,'feature_audit':fa,'features':names,'split_class_counts':{f'{p}_{y}':n for (p,y),n in counts.items()},'m3_coverage':coverage,'train_sequences':nseq,'prefixspan_patterns':npats,'model_seeds':list(SEEDS),'summary':summary,'runs':results,'limitations':['Five model seeds on one split are not five independent traffic datasets.','Existing offline test was previously used in project development; offline result is exploratory, not fresh independent external evidence.','External labels and data provenance must be verified separately; attack label rules can overlap model features.','Missing M3 windows use renormalized weights; inspect coverage before claiming session-level validation.','External chronology is based on observed nonempty minute windows; no empty windows are fabricated.']}
    (out/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8'); print(json.dumps({'source':audit['source'],'events':audit['events'],'observed_minutes':audit['observed_minutes'],'m3_coverage':coverage,'summary':summary},indent=2))

if __name__=='__main__': main()
