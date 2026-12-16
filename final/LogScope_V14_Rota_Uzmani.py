"""LogScope V14: targeted route-exploration research pilot.
Requires local LogScope_V13.py and its existing project parser. No app/DB edits.
"""
from __future__ import annotations
import argparse, gzip, hashlib, json, math, warnings, zipfile
from collections import Counter, defaultdict, deque
from pathlib import Path
import numpy as np
import pandas as pd
import joblib
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits
import LogScope_V13 as v13

VERSION="v14-route-specialists-1"
LIMIT=.05
ROOT=Path(__file__).resolve().parent

def phases(rows):
    part=np.array([r["split"] for r in rows], dtype=object)
    tr=np.flatnonzero(part=="train")
    va=np.flatnonzero(part=="validation")
    if len(tr)<100 or len(va)<100: raise ValueError("Insufficient chronological windows")
    part[tr[:int(.4*len(tr))]]="reference"
    part[va[:(len(va)+1)//2]]="tune"
    part[va[(len(va)+1)//2:]]="calibration"
    return part

def fit_reference(d, mi, normal):
    q=d.loc[np.isin(mi,normal)]
    if len(q)<100: raise ValueError("Insufficient normal reference events")
    routes=Counter(q.route)
    profile=Counter(zip(q.masked,np.floor(q.log_response_bytes*4).astype(int)))
    bins=Counter(np.floor(q.log_response_bytes*4).astype(int))
    return {"routes":routes,"profile":profile,"size":bins,"n":len(q)}

def exploration(d,rows,part,ref):
    """Features available when a minute closes. No labels or raw identifiers in X.
    Route/session keys are used for counts and bounded history only."""
    mi=d.minute_i.to_numpy(int); n=len(rows)
    if not np.array_equal(np.unique(mi),np.arange(n)):raise ValueError("Missing minute")
    t=pd.to_datetime([r["minute"] for r in rows],utc=True)
    clock=t.asi8//(60*10**9)
    if np.any(np.diff(clock)<=0):raise ValueError("Non-increasing minute order")
    rc=np.array([ref["routes"].get(r,0) for r in d.route],float)
    b=np.floor(d.log_response_bytes.to_numpy()*4).astype(int)
    pc=np.array([ref["profile"].get((s,int(k)),0) for s,k in zip(d.masked,b)],float)
    sc=np.array([ref["size"].get(int(k),0) for k in b],float)
    # Frequencies are learned solely on the first normal reference period.
    # None of these are exact identifiers or rule matches.
    q=pd.DataFrame({"m":mi,"session":d.session.to_numpy(),"route":d.route.to_numpy(),
                    "route_novel":(rc==0).astype(float),"route_rare":(rc<=2).astype(float),
                    "route_rarity":np.log((ref["n"]+1)/(rc+1)),
                    "profile_rarity":np.log((ref["n"]+1)/(pc+1)),
                    "size_rarity":np.log((ref["n"]+1)/(sc+1))})
    for k in v13.NUM_NAMES:
        q[k]=d[k].to_numpy(float)
    numeric=[c for c in q if c not in ("m","session","route")]
    agg=q.groupby("m",sort=True)[numeric].agg(["mean","max","min","std"]).fillna(0)
    agg.columns=[f"minute_{a}_{b}" for a,b in agg.columns]
    cnt=q.groupby("m").size()
    uniq=q.groupby("m").route.nunique()
    clients=q.groupby("m").session.nunique()
    agg["log_requests"]=np.log1p(cnt)
    agg["log_routes"]=np.log1p(uniq)
    agg["distinct_fraction"]=uniq/cnt
    agg["log_sessions"]=np.log1p(clients)
    agg["routes_per_session"]=uniq/clients.clip(lower=1)
    states={}; prev_part=None; sr=[]
    for (m,sid),g in q.groupby(["m","session"],sort=False):
        m=int(m); now=int(clock[m])
        # q is built from globally sorted V13 events. Group order is chronological.
        if part[m]!=prev_part:
            states.clear();prev_part=part[m]
        h=states.setdefault(sid,deque())
        while h and now-h[0][0]>=15:h.popleft()
        # All same-minute requests are a set, not an artificial timestamp order.
        current=set(g.route); nr=len(g); nu=len(current)
        features=[math.log1p(nr),math.log1p(nu),nu/nr,
                  float(g.route_novel.mean()),float(g.route_rare.mean()),
                  float(g.route_rarity.mean()),float(g.profile_rarity.mean())]
        for horizon in (3,5,15):
            previous=[v for v in h if now-v[0]<horizon]
            known=set().union(*(v[1] for v in previous)) if previous else set()
            total=nr+sum(v[2] for v in previous)
            seen=known|current
            features.extend([math.log1p(total),math.log1p(len(seen)),
                             len(seen)/total,len(current-known)/max(1,nu),
                             math.log1p(len(current-known)),float(bool(previous))])
        h.append((now,current,nr))
        sr.append([m,*features])
        # Bound stale session states; session identities never become numeric features.
        if len(states)>10000:
            states={k:v for k,v in states.items() if v and now-v[-1][0]<15}
    sn=["log_count","log_unique","unique_fraction","novel_fraction","rare_fraction","rarity_mean","profile_mean"]
    for h in (3,5,15):sn.extend([f"h{h}_{s}" for s in ("count","unique","fraction","new_fraction","new_count","history")])
    a=pd.DataFrame(sr,columns=["m",*sn]).groupby("m")[sn].agg(["max","mean","min"])
    a.columns=[f"session_{c}_{op}" for c,op in a.columns]
    x=agg.join(a).reindex(range(n)).fillna(0)
    if not np.isfinite(x.to_numpy(float)).all():raise ValueError("Nonfinite features")
    return x

def family_labels(archive,rows,d,part):
    """Reconstruct weak categories for training/evaluation only, never predictors."""
    import yaml
    from datetime import datetime,timezone
    parser=v13.parser
    selected=[i for i in range(len(rows)) if part[i]!="test"]
    keys={rows[i]["minute"]:i for i in selected}
    categories=defaultdict(set); counts=Counter()
    with zipfile.ZipFile(archive) as z:
        truth=[n for n in z.namelist() if n.endswith("/ground-truth/organization-x.yaml")]
        if len(truth)!=1:raise ValueError("Unexpected labels")
        rules=[r for r in yaml.safe_load(z.read(truth[0])) if r["id"] not in
               ("bruteforce_login_server_attempt","unkown_sync")]
        for name in sorted(z.namelist()):
            if not parser.ACCESS.search(name):continue
            blob=z.read(name)
            if name.endswith(".gz"):blob=gzip.decompress(blob)
            for line in blob.decode("utf-8",errors="replace").splitlines():
                mat=parser.LOG.match(line)
                if not mat:continue
                ip,ts,req,status,size,referer,ua=mat.groups()
                status=int(status);fields=req.split(" ")
                method=fields[0] if len(fields)>=2 else ""
                target=" ".join(fields[1:-1]) if len(fields)>=3 and fields[-1].startswith("HTTP/") else " ".join(fields[1:])
                if not method or not target or not 100<=status<=599:continue
                try:t=datetime.strptime(ts,"%d/%b/%Y:%H:%M:%S %z").astimezone(timezone.utc)
                except ValueError:continue
                i=keys.get(t.replace(second=0,microsecond=0).isoformat())
                if i is None:continue
                counts[i]+=1
                categories[i].update(r["ground_truth_label"] for r in rules if parser.matches(r,method,status,ua,line.lower()))
    observed=np.bincount(d.minute_i.to_numpy(int),minlength=len(rows))
    if any(counts[i]!=observed[i] or bool(categories[i])!=bool(rows[i]["label"]) for i in selected):
        raise ValueError("Category/event reconstruction does not match original retained windows")
    scan=np.array([any(c.startswith("dir_scan") for c in categories.get(i,set())) for i in range(len(rows))])
    return categories,scan

def stats(y,s,t):
    p=np.asarray(s)>t;y=np.asarray(y,dtype=int)
    tn,fp,fn,tp=np.bincount(2*y+p.astype(int),minlength=4)
    return dict(tn=int(tn),fp=int(fp),fn=int(fn),tp=int(tp),
                f1=float(2*tp/max(1,2*tp+fp+fn)),fpr=float(fp/max(1,tn+fp)),
                precision=float(tp/max(1,tp+fp)),recall=float(tp/max(1,tp+fn)),
                average_precision=float(average_precision_score(y,s)))

def choose_threshold(y,s,limit=LIMIT):
    y=np.asarray(y,int);s=np.asarray(s,float)
    neg=np.sort(s[y==0]);pos=np.sort(s[y==1])
    if len(neg)<20 or not len(pos):raise ValueError("Need positive and normal tuning windows")
    u=np.unique(s)
    fp=len(neg)-np.searchsorted(neg,u,side="right")
    tp=len(pos)-np.searchsorted(pos,u,side="right")
    f=2*tp/np.maximum(1,tp+fp+len(pos))
    ok=np.flatnonzero(fp/len(neg)<=limit+1e-12)
    j=max(ok,key=lambda i:(f[i],-fp[i],u[i]))
    t=float(u[j]);return t,stats(y,s,t)

def fit_model(x,y,ix,seed,kind,weighted):
    z=y[ix].astype(int);n0=(z==0).sum();n1=(z==1).sum()
    if min(n0,n1)<10:raise ValueError("Insufficient training support for "+kind)
    w=np.where(z==1,math.sqrt(n0/n1),1.) if weighted else np.ones(len(ix))
    if kind=="HGB":
        model=HistGradientBoostingClassifier(max_iter=160,max_leaf_nodes=31,
            learning_rate=.08,l2_regularization=3,random_state=seed,early_stopping=False)
    elif kind=="LightGBM":
        from lightgbm import LGBMClassifier
        model=LGBMClassifier(n_estimators=180,num_leaves=31,max_depth=7,
            learning_rate=.06,min_child_samples=25,reg_lambda=3,random_state=seed,
            n_jobs=1,verbosity=-1)
    else:raise ValueError(kind)
    return model.fit(x[ix],z,sample_weight=w)

def run(a):
    out=v13.new_dir(a.out)
    d,rows,audit=v13.read_x(a.archive)
    part=phases(rows);y=np.array([r["label"] for r in rows],int)
    ref_ix=np.flatnonzero((part=="reference")&(y==0))
    train=np.flatnonzero(part=="train");tune=np.flatnonzero(part=="tune");cal=np.flatnonzero(part=="calibration")
    if len(cal)!=2001 or len(tune)!=2002:raise ValueError("Unexpected V13 split")
    ref=fit_reference(d,d.minute_i.to_numpy(int),ref_ix)
    features=exploration(d,rows,part,ref);x=features.to_numpy(float)
    categories,scan=family_labels(a.archive,rows,d,part)
    other=(y==1)&~scan
    # Exclusive specialist training pools. Mixed windows fall into scan family.
    pools={"general":(y,train),"scan":(scan.astype(int),train[(y[train]==0)|scan[train]]),
           "other":(other.astype(int),train[(y[train]==0)|other[train]])}
    print("FEATURES_READY",x.shape,"train pools",
          {k:{"normal":int((v[ix]==0).sum()),"positive":int((v[ix]==1).sum())} for k,(v,ix) in pools.items()},flush=True)
    records=[];tuning=[];pred=[];cat_rows=[];manifest=[]
    all_categories=sorted({c for i in cal for c in categories[int(i)]})
    for seed in a.seeds:
        # Compare against volume baseline with same tune-only threshold protocol.
        volume=features.log_requests.to_numpy()
        med=float(np.median(volume[ref_ix]));mad=max(float(np.median(abs(volume[ref_ix]-med))*1.4826),1e-6)
        scores={"R0_volume":abs(volume-med)/mad};objects={}
        for family,(target,ix) in pools.items():
            candidates=[]
            for kind in ("HGB","LightGBM"):
                for weighted in (False,True):
                    model=fit_model(x,target,ix,seed,kind,weighted)
                    # No historical test scoring in pilot.
                    s=np.zeros(len(rows));ev=np.r_[tune,cal]
                    with warnings.catch_warnings():
                        warnings.filterwarnings("ignore",message="X does not have valid feature names")
                        s[ev]=model.predict_proba(x[ev])[:,1]
                    threshold,m=choose_threshold(y[tune],s[tune]) if family=="general" else choose_threshold(
                        target[tune[(y[tune]==0)|(target[tune]==1)]],
                        s[tune[(y[tune]==0)|(target[tune]==1)]])
                    cfg=f"{kind}:weighted={weighted}"
                    tuning.append(dict(seed=seed,family=family,config=cfg,threshold=threshold,**m))
                    candidates.append(((m["f1"],-m["fpr"],cfg),model,s,cfg))
            _,model,s,cfg=max(candidates,key=lambda v:v[0])
            objects[family]={"model":model,"config":cfg};scores["R_"+family]=s
        g,ss,oo=scores["R_general"],scores["R_scan"],scores["R_other"]
        scores.update({"R_expert_max":np.maximum(ss,oo),"R_expert_mean":.5*(ss+oo),
                       "R_general_experts":.5*g+.5*np.maximum(ss,oo),
                       "R_scan_priority":np.maximum(.8*ss,.5*oo)})
        selections={}
        for name,s in scores.items():
            th,mt=choose_threshold(y[tune],s[tune]);mc=stats(y[cal],s[cal],th)
            selections[name]=(th,mt)
            records.append(dict(seed=seed,model=name,scope="calibration",threshold=th,
                                tune_f1=mt["f1"],tune_fpr=mt["fpr"],**mc))
            p=s[cal]>th
            for i,alarm,score in zip(cal,p,s[cal]):
                pred.append(dict(seed=seed,model=name,minute=rows[int(i)]["minute"],
                                 label=int(y[i]),prediction=int(alarm),score=float(score)))
            for c in all_categories:
                mask=np.array([c in categories[int(i)] for i in cal])
                cat_rows.append(dict(seed=seed,model=name,rule_label=c,positive_windows=int(mask.sum()),
                                     detected=int((mask&p).sum()),recall=float((mask&p).sum()/mask.sum())))
        primary=max(selections,key=lambda k:(selections[k][1]["f1"],-selections[k][1]["fpr"],k))
        artifact=out/f"seed_{seed}.joblib"
        # Only local trusted research artifact. Exact route hashes and structure
        # reference counts are pseudonymous and not intended for publishing.
        joblib.dump(dict(version=VERSION,reference=ref,feature_names=list(features.columns),
                         models=objects,thresholds={k:v[0] for k,v in selections.items()},
                         primary=primary,volume_median=med,volume_mad=mad,versions=v13.versions()),artifact,compress=3)
        manifest.append(dict(seed=seed,primary_tune_selected=primary,artifact=artifact.name,sha256=v13.sha(artifact)))
        print("SEED_COMPLETE",seed,"selected_on_tune",primary,flush=True)
        for data,name in [(records,"metrics.csv"),(tuning,"tuning_trials.csv"),(pred,"predictions.csv"),(cat_rows,"category_recall.csv")]:
            pd.DataFrame(data).to_csv(out/name,index=False)
    m=pd.DataFrame(records)
    summary=m.groupby("model").agg(runs=("seed","nunique"),mean_f1=("f1","mean"),mean_fpr=("fpr","mean"),
                                  mean_recall=("recall","mean"),min_f1=("f1","min"),max_fpr=("fpr","max")).sort_values("mean_f1",ascending=False)
    summary.to_csv(out/"summary.csv")
    v13.dump_json(out/"manifest.json",dict(version=VERSION,versions=v13.versions(),source=audit,
         split_counts={str(k):int((part==k).sum()) for k in np.unique(part)},
         fit_reference_normal_windows=len(ref_ix),feature_count=x.shape[1],feature_names=list(features.columns),
         models=manifest,scope="retrospective X development; calibration already inspected in V13; no independent test",
         limitations=["YAML weak labels and site-specific route frequency; not confirmed attacks.",
                      "Reference first 40% of original train; experts fit remaining train. Tune only selects thresholds/configs.",
                      "V13 results guided feature design; same calibration comparison is exploratory.",
                      "No historical test metrics or automatic product integration.",
                      "No raw request text or direct identifier in numeric features; hashed route reference is private."]))
    print(summary.round(4).to_string());print("V14_COMPLETE",out,flush=True)

def selftest():
    # Unit fixture only; never included in reported research results.
    rows=[dict(minute=f"2025-01-01T00:{i:02d}:00+00:00",split="train",label=0) for i in range(6)]
    d=pd.DataFrame(dict(minute_i=np.repeat(np.arange(6),2),session=["s"]*12,
                        route=["a","b","a","c","d","e","a","b","a","b","c","d"],masked=["^aa$N"]*12))
    for k in v13.NUM_NAMES:d[k]=1.
    ref={"routes":Counter({"a":10,"b":5}),"profile":Counter({("^aa$N",4):15}),"size":Counter({4:15}),"n":15}
    p=np.array(["train"]*6)
    full=exploration(d,rows,p,ref)
    short=exploration(d[d.minute_i<3],rows[:3],p[:3],ref)
    pd.testing.assert_frame_equal(full.iloc[:3],short)
    assert full.loc[1,"session_h5_new_fraction_max"]==.5
    assert full.loc[2,"session_h5_new_fraction_max"]==1.
    y=np.array([0]*20+[1]*4);s=np.r_[np.zeros(20),np.ones(4)]
    _,m=choose_threshold(y,s);assert m["f1"]==1 and m["fpr"]==0
    print("V14_SELFTEST_OK",v13.versions())

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    sub.add_parser("selftest")
    p=sub.add_parser("train");p.add_argument("--archive",type=Path,default=ROOT/"datasets/harici/organization-x.zip")
    p.add_argument("--out",type=Path,default=ROOT/"reports/model_uyumluluk/v14_pilot")
    p.add_argument("--seeds",type=int,nargs="+",default=[42])
    args=parser.parse_args()
    with threadpool_limits(1):
        if args.cmd=="selftest":selftest()
        else:run(args)
