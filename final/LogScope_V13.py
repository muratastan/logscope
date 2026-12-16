#!/usr/bin/env python
"""LogScope V13 phase 1: privacy-safe, frozen, multi-level research.
Additive research script; never changes the application, existing models or DB.
The X/Y labels are weak rule-derived labels, not confirmed attacks.
"""
from __future__ import annotations
import argparse, csv, gzip, hashlib, json, math, os, platform, re, subprocess, sys, tempfile, warnings, zipfile
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace
for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[k]="1"
import joblib
import numpy as np
import pandas as pd
import scipy
from scipy import sparse
import sklearn
from sklearn.cluster import DBSCAN, KMeans
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import HashingVectorizer, TfidfTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.neighbors import NearestNeighbors
from sklearn.neural_network import MLPRegressor
from sklearn.preprocessing import RobustScaler, StandardScaler
from sklearn.svm import LinearSVC
from sklearn.exceptions import InconsistentVersionWarning, ConvergenceWarning
from threadpoolctl import threadpool_limits

ROOT=Path(__file__).resolve().parent
EXP=ROOT/"experiments"/"hafta06"
if not (EXP/"gercek_veri.py").is_file():
    raise SystemExit("Copy LogScope_V13.py into the existing LogScope project root.")
sys.path.insert(0,str(EXP))
import gercek_veri as parser
import hedef_deney as old

VERSION="v13-phase1-1"
SOURCE_SHA="1429caba2803c3e8c90e9fb287bc04f6f8249f8bb34712b39127044e134d631f"
SEEDS=[42,11,23,71,97]
ALPHA=.04
F1_TARGET=.85
FPR_TARGET=.05
CONDITIONS=["A0_RobustZ","A1_B2_rebuilt","A2_ECDF_tail","A3_Copula_tail",
            "A4_CharLR","A5_CharSVM","A5b_CharSVM_shape","A7_Markov",
            "A10_Autoencoder","A12_ContentSession","A13_ContentTraffic",
            "A14_ThreeLevel","A15_ContextCalibrated"]
NUM_NAMES=["log_response_bytes","log_path_length","depth","alpha_ratio","digit_ratio",
           "other_ratio","log_encoded_count","has_query","log_segment_max","log_segment_mean",
           "log_class_changes","response_missing"]

def sha(path):
    with Path(path).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def versions():
    return {"python":platform.python_version(),"platform":platform.platform(),
            "sklearn":sklearn.__version__,"numpy":np.__version__,"scipy":scipy.__version__,
            "pandas":pd.__version__,"joblib":joblib.__version__}
def dump_json(p,x):
    Path(p).write_text(json.dumps(x,indent=2,ensure_ascii=False,allow_nan=False),encoding="utf-8")
def new_dir(p):
    p=Path(p)
    if p.exists() and any(p.iterdir()):raise FileExistsError(f"Output already exists and is not empty: {p}")
    p.mkdir(parents=True,exist_ok=True);return p

def mask_path(target,size):
    """Whitelist-based structural alphabet. No literal letters, digits, query values,
    host, IP, token, session ID, exact URI or raw text is a model feature."""
    path,sep,_=target.partition("?")
    # Do not include authority/user info for absolute URLs; strip fragments too.
    if "://" in path:
        path=path.split("://",1)[1];path=("/"+path.split("/",1)[1]) if "/" in path else "/"
    path=path.split("#",1)[0]
    L=len(path);p=path[:512];enc=len(re.findall(r"%[0-9A-Fa-f]{2}",p))
    p=re.sub(r"%[0-9A-Fa-f]{2}","%",p)
    sig="".join("a" if c.isalpha() else "d" if c.isdecimal() else
                c if c in "/._-%" else "s" if c.isspace() else "x" for c in p)
    sig="^"+sig+"$"+("Q" if sep else "N")
    segments=[len(x) for x in path[:4096].split("/") if x]
    den=max(1,len(p))
    missing=(str(size)=="-")
    b=0 if missing else int(size)
    if b<0:raise ValueError("Negative response size")
    num=[math.log1p(b),math.log1p(L),min(512,path.count("/")),
         sum(c.isalpha() for c in p)/den,sum(c.isdecimal() for c in p)/den,
         sum(not c.isalnum() for c in p)/den,math.log1p(enc),float(bool(sep)),
         math.log1p(max(segments,default=0)),math.log1p(np.mean(segments) if segments else 0),
         math.log1p(sum(a!=b for a,b in zip(sig,sig[1:]))),float(missing)]
    return sig,num

def finalize(records, rows):
    d=pd.DataFrame(records,columns=["time","order","minute_i","session","route","label","masked",*NUM_NAMES])
    d=d.sort_values(["time","order"],kind="stable").reset_index(drop=True)
    idx=d.minute_i.to_numpy(int);y=np.zeros(len(rows),int)
    np.maximum.at(y,idx,d.label.to_numpy(int))
    if not np.array_equal(y,np.array([r["label"] for r in rows],int)):
        raise ValueError("Event and minute labels disagree")
    if not np.array_equal(np.unique(idx),np.arange(len(rows))):raise ValueError("Missing minute")
    return d,rows

def read_x(archive):
    archive=Path(archive).resolve()
    if sha(archive)!=SOURCE_SHA:raise ValueError("Expected original Organization X SHA256")
    with tempfile.TemporaryDirectory(prefix="logscope_v13_x_") as td:
        prep=Path(td)
        subprocess.run([sys.executable,str(EXP/"gercek_veri.py"),"--zip",str(archive),
                        "--out",str(prep),"--prepare-only"],cwd=ROOT,check=True)
        events=prep/"hazir_veri/events.csv";labels=prep/"hazir_veri/labels.csv"
        g,l,audit=old.read_input(SimpleNamespace(mode="external",events=events,labels=labels))
        mins=[m for m in sorted(g) if l[m]["split"]!="excluded"];mi={m:i for i,m in enumerate(mins)}
        rows=[{"minute":m.isoformat(),"split":l[m]["split"],"label":int(l[m]["label"])} for m in mins]
        truth={r["event_id"]:int(r["is_anomaly"]) for r in csv.DictReader(labels.open(encoding="utf-8-sig"))}
        ids={}
        with events.open(encoding="utf-8-sig") as f:
            for order,r in enumerate(csv.DictReader(f)):
                t=old.stamp(r["timestamp"]);m=old.minute(t)
                if m in mi:ids[r["event_id"]]=(t,order,mi[m],r["session_id"],r["route"],truth[r["event_id"]])
        records=[];seen=set()
        with zipfile.ZipFile(archive) as z:
            for name in sorted(z.namelist()):
                if not parser.ACCESS.search(name):continue
                blob=z.read(name)
                if name.endswith(".gz"):blob=gzip.decompress(blob)
                for i,line in enumerate(blob.decode("utf-8",errors="replace").splitlines(),1):
                    uid=parser.digest(name+"\0"+str(i))
                    if uid not in ids:continue
                    mat=parser.LOG.match(line)
                    if not mat or uid in seen:raise ValueError("Archive mapping mismatch")
                    _,_,req,_,size,_,_=mat.groups();v=req.split(" ")
                    target=" ".join(v[1:-1]) if len(v)>=3 and v[-1].startswith("HTTP/") else " ".join(v[1:])
                    if parser.route_template(target)!=ids[uid][4]:raise ValueError("Route mapping mismatch")
                    sig,num=mask_path(target,size);records.append([*ids[uid],sig,*num]);seen.add(uid)
        if seen!=set(ids):raise ValueError("Unmatched archive events")
        d,rows=finalize(records,rows)
    audit.update({"archive_sha256":SOURCE_SHA,"retained_events":len(d),"retained_minutes":len(rows),
                  "label_kind":"weak YAML rule labels; not verified attack ground truth"})
    return d,rows,audit

def read_target(path,adapt=False):
    req=["event_id","timestamp","client_id","request_target","response_bytes","is_anomaly"]
    q=pd.read_csv(path,usecols=req,dtype=str,keep_default_na=False,encoding="utf-8-sig")
    if not len(q) or q.event_id.eq("").any() or q.event_id.duplicated().any():raise ValueError("Empty/duplicate event IDs")
    if not q.is_anomaly.isin(["0","1"]).all():raise ValueError("Need explicit event labels")
    if q.client_id.eq("").any() or q.request_target.eq("").any():raise ValueError("Missing client or target")
    if not q.response_bytes.str.fullmatch(r"\d+|-").all():raise ValueError("Invalid size")
    q["_time"]=[old.stamp(v) for v in q.timestamp]
    q=q.sort_values("_time",kind="stable").reset_index(drop=True)
    mins=sorted({old.minute(t) for t in q._time});mi={m:i for i,m in enumerate(mins)}
    n=len(mins);a=int(.6*n);b=int(.8*n)
    part=np.array(["train" if i<a else "validation" if i<b else "test" for i in range(n)]) if adapt else np.full(n,"target")
    last={};records=[];ym=np.zeros(n,int);cross=defaultdict(set)
    for order,r in enumerate(q.to_dict("records")):
        t=r["_time"];k=r["client_id"];m=mi[old.minute(t)]
        prev,start,sid=last.get(k,(None,None,None))
        if prev is None or (t-prev).total_seconds()>1800 or (t-start).total_seconds()>=1800:
            start=t;sid=parser.digest(k+"\0"+t.isoformat())
        last[k]=(t,start,sid);cross[sid].add(part[m])
        y=int(r["is_anomaly"]);ym[m]=max(ym[m],y)
        target=r["request_target"];sig,num=mask_path(target,r["response_bytes"])
        records.append([t,order,m,sid,parser.route_template(target),y,sig,*num])
    bad={k for k,v in cross.items() if len(v)>1}
    drop={r[2] for r in records if r[3] in bad}
    kept=[i for i in range(n) if i not in drop];remap={v:i for i,v in enumerate(kept)}
    records=[r[:2]+[remap[r[2]]]+r[3:] for r in records if r[2] in remap]
    rows=[{"minute":mins[i].isoformat(),"split":str(part[i]),"label":int(ym[i])} for i in kept]
    d,rows=finalize(records,rows)
    return d,rows,{"canonical_sha256":sha(path),"events":len(d),"minutes":len(rows),
                   "excluded_crossing_windows":len(drop),"label_kind":"provided event labels; provenance must be established separately"}

def indices(rows):
    y=np.array([r["label"] for r in rows],int);part=np.array([r["split"] for r in rows])
    return y,part
def require_normal(y,idx,n=50):
    normal=idx[y[idx]==0]
    if len(normal)<n:raise ValueError(f"Need >= {n} normal windows in fit/calibration")
    return normal

def pairs(d,rows):
    # Current and past only, split-bounded, no ambiguous same-second order.
    t=pd.to_datetime(d.time,utc=True);idx=d.minute_i.to_numpy(int)
    g=pd.DataFrame({"session":d.session,"split":np.array([r["split"] for r in rows])[idx],
                    "time":t,"route":d.route,"masked":d.masked,"minute":idx})
    grp=g.groupby(["split","session"],sort=False)
    prior=grp.route.shift(1);prior_s=grp.masked.shift(1);prev=grp.minute.shift(1)
    delta=(t-grp.time.shift(1)).dt.total_seconds()
    tied=g.duplicated(["split","session","time"],keep=False)
    pt=tied.groupby([g.split,g.session],sort=False).shift(1).fillna(True).astype(bool)
    valid=(delta.gt(0)&delta.le(300)&~tied&~pt).to_numpy()
    a=[(u,v) if ok else None for u,v,ok in zip(prior,g.route,valid)]
    b=[(u,v) if ok else None for u,v,ok in zip(prior_s,g.masked,valid)]
    seqs=defaultdict(list)
    for (m,_),v in g.groupby(["minute","session"],sort=False):
        if len(v)>=2 and v.time.nunique()==len(v):seqs[int(m)].append(tuple(v.route.iloc[-32:]))
    return a,b,prev.fillna(-1).to_numpy(int),valid,seqs

def fit_session(d,rows,normal,info):
    a,b,prev,valid,seqs=info;mi=d.minute_i.to_numpy(int)
    mask=np.isin(mi,normal)&np.isin(prev,normal)&valid
    ac=Counter(v for v,ok in zip(a,mask) if ok);bc=Counter(v for v,ok in zip(b,mask) if ok)
    def den(c):
        out=Counter()
        for (u,v),n in c.items():out[u]+=n
        return out
    s=[v for i in normal for v in seqs.get(int(i),[])]
    if len(s)>3000:
        ix=np.sort(np.random.default_rng(42).choice(len(s),3000,replace=False));s=[s[i] for i in ix]
    return {"route_pairs":ac,"struct_pairs":bc,"route_prefix":den(ac),"struct_prefix":den(bc),
            "route_v":max(2,len({b for a,b in ac})+1),"struct_v":max(2,len({b for a,b in bc})+1),
            "patterns":old.prefixspan(s,min_support=.05,max_len=3,max_patterns=60),
            "normal_pairs":int(mask.sum())}
def session_scores(d,rows,info,ref):
    a,b,prev,valid,seqs=info;mi=d.minute_i.to_numpy(int);n=len(rows)
    event=np.zeros(len(d))
    for i in np.flatnonzero(valid):
        p=a[i];q=b[i]
        if p[0] in ref["route_prefix"]:
            event[i]=-math.log((ref["route_pairs"].get(p,0)+1)/(ref["route_prefix"][p[0]]+ref["route_v"]))
        else:
            event[i]=-math.log((ref["struct_pairs"].get(q,0)+1)/(ref["struct_prefix"].get(q[0],0)+ref["struct_v"]))
    cnt=np.bincount(mi,weights=valid.astype(float),minlength=n)
    score=np.bincount(mi,weights=event,minlength=n)/np.maximum(cnt,1)
    peak=np.zeros(n);np.maximum.at(peak,mi,event)
    mark=.5*score+.5*peak
    pats=ref["patterns"];mismatch=np.zeros(n);avail=np.zeros(n,bool)
    if pats:
        mx=max(v for _,v in pats)
        for m,ss in seqs.items():
            mismatch[m]=np.mean([1-max((v/mx for p,v in pats if old.subseq(p,s)),default=0.) for s in ss])
            avail[m]=True
    return mark,cnt>0,mismatch,avail

def traffic(d,rows):
    mi=d.minute_i.to_numpy(int);n=len(rows)
    g=d.groupby("minute_i",sort=True);count=np.bincount(mi,minlength=n)
    t=pd.to_datetime(d.time,utc=True);span=(t.groupby(d.minute_i).max()-t.groupby(d.minute_i).min()).dt.total_seconds()
    a=g[NUM_NAMES].agg(["mean","max","std"]).fillna(0)
    a.columns=[x+"_"+y for x,y in a.columns]
    a["log_count"]=np.log1p(count)
    a["route_diversity"]=g.route.nunique().to_numpy()/count
    a["session_diversity"]=g.session.nunique().to_numpy()/count
    a["mean_interval"]=span.reindex(range(n)).to_numpy()/np.maximum(1,count-1)
    a["log_max_session_events"]=np.log1p(d.groupby(["minute_i","session"]).size().groupby(level=0).max().to_numpy())
    times=pd.DatetimeIndex(pd.to_datetime([r["minute"] for r in rows],utc=True))
    part=np.array([r["split"] for r in rows])
    # Time-based causal trailing aggregates, not previous N observed windows.
    for col in ["log_count","route_diversity","session_diversity","log_response_bytes_mean"]:
        for w in [3,5,15]:
            values=np.empty(n)
            for sp in np.unique(part):
                ix=np.flatnonzero(part==sp);s=pd.Series(a[col].to_numpy()[ix],index=times[ix])
                values[ix]=s.rolling(f"{w}min",closed="right").mean().to_numpy()
            a[f"{col}_delta{w}"]=a[col].to_numpy()-values
    return a.to_numpy(float),list(a.columns),count

def tail(scores,ref):
    ref=np.sort(np.asarray(ref,float));scores=np.asarray(scores,float)
    if not len(ref):raise ValueError("Empty normal score reference")
    # Conservative upper empirical tail. Ties count toward the tail.
    return -np.log((len(ref)-np.searchsorted(ref,scores,side="left")+1)/(len(ref)+1))

def marginal_scores(x,refs):
    lo=[];hi=[]
    for j,r in enumerate(refs):
        lo.append(-np.log((np.searchsorted(r,x[:,j],side="right")+1)/(len(r)+1)))
        hi.append(tail(x[:,j],r))
    lo=np.column_stack(lo);hi=np.column_stack(hi)
    # Frozen-reference ECDF-tail and copula-like directional tail approximations.
    # Not pyod.ECOD/COPOD exact implementations; no target batch refitting.
    return np.maximum(lo,hi).mean(axis=1), np.maximum(lo.mean(axis=1),hi.mean(axis=1))

def fit_traffic(x,normal,seed,quick):
    sc=RobustScaler().fit(x[normal]);z=np.clip(sc.transform(x),-20,20);zn=z[normal]
    km=KMeans(n_clusters=min(6,len(normal)),random_state=seed,n_init=5).fit(zn)
    sample=zn[np.sort(np.random.default_rng(seed).choice(len(zn),min(2500,len(zn)),replace=False))]
    nr=NearestNeighbors(n_neighbors=5).fit(sample).kneighbors(sample)[0][:,-1]
    eps=max(.01,float(np.quantile(nr,.85)))
    db=DBSCAN(eps=eps,min_samples=5).fit(sample);core=sample[db.core_sample_indices_]
    if not len(core):core=sample
    nn=NearestNeighbors(n_neighbors=1).fit(core)
    forest=IsolationForest(n_estimators=80,max_samples=min(256,len(zn)),random_state=seed,n_jobs=1).fit(zn)
    ae=MLPRegressor(hidden_layer_sizes=(32,8,32),max_iter=15 if quick else 80,
                    random_state=seed,early_stopping=False,batch_size=128,learning_rate_init=.001)
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always",ConvergenceWarning);ae.fit(zn,zn)
    return {"scaler":sc,"km":km,"db":db,"core_nn":nn,"forest":forest,"ae":ae,
            "marginals":[np.sort(x[normal,j]) for j in range(x.shape[1])],
            "ae_converged":not any(isinstance(v.message,ConvergenceWarning) for v in w),
            "dbscan_core_count":len(db.core_sample_indices_),"dbscan_eps":eps}

def raw_traffic(x,count,model,normal=None):
    z=np.clip(model["scaler"].transform(x),-20,20)
    ifv=-model["forest"].score_samples(z)
    kd=model["km"].transform(z).min(axis=1);dd=model["core_nn"].kneighbors(z)[0][:,0]
    e,c=marginal_scores(x,model["marginals"])
    ae=np.mean((z-model["ae"].predict(z))**2,axis=1)
    return {"IF":ifv,"KD":kd,"DD":dd,"ECDF":e,"COPULA":c,"AE":ae}

def pool_event(values,idx,n):
    out=np.full(n,-np.inf)
    np.maximum.at(out,idx,values)
    if not np.isfinite(out).all():raise ValueError("Empty minute in event pooling")
    return out

def content_features(d,train=None,bundle=None):
    # Hashing prevents a raw vocabulary from being serialized; IDF fit train only.
    hv=HashingVectorizer(analyzer="char",ngram_range=(2,5),n_features=2**16,
                         alternate_sign=False,norm=None,lowercase=False,dtype=np.float64)
    counts=hv.transform(d.masked)
    num=d[NUM_NAMES].to_numpy(float)
    if train is not None:
        tf=TfidfTransformer(sublinear_tf=True).fit(counts[train])
        sc=StandardScaler().fit(num[train]);bundle={"idf":tf,"scaler":sc}
    xx=bundle["idf"].transform(counts)
    mixed=sparse.hstack([xx,sparse.csr_matrix(np.clip(bundle["scaler"].transform(num),-10,10))],format="csr")
    return xx,mixed,bundle

def metric(y,p,score):
    y=np.asarray(y,int);p=np.asarray(p,int)
    tn,fp,fn,tp=map(int,np.bincount(2*y+p,minlength=4))
    return {"f1":2*tp/max(1,2*tp+fp+fn),"fpr":fp/(tn+fp) if tn+fp else None,
            "precision":tp/max(1,tp+fp),"recall":tp/(tp+fn) if tp+fn else None,
            "tn":tn,"fp":fp,"fn":fn,"tp":tp,
            "pr_auc":float(average_precision_score(y,score)) if len(np.unique(y))==2 else None}
def cutoff(score,normal,alpha=ALPHA):
    s=np.sort(np.asarray(score)[normal]);k=math.ceil((len(s)+1)*(1-alpha))
    if k>len(s):return None
    return float(s[k-1])
def decisions(score,threshold,context=None):
    if isinstance(threshold,dict):
        v=np.array([threshold["groups"].get(str(int(c)),threshold["global"]) if context is not None else threshold["global"] for c in (context if context is not None else np.zeros(len(score)))],object)
        return np.asarray(score)>np.array([float(x) if x is not None else np.inf for x in v])
    return np.asarray(score)>(threshold if threshold is not None else np.inf)

def choose_content(d,rows,tr,tune,normal,seed,quick):
    y,_=indices(rows);idx=d.minute_i.to_numpy(int);te=np.flatnonzero(np.isin(idx,tr));ye=d.label.to_numpy(int)
    if len(np.unique(ye[te]))<2:raise ValueError("Need both event classes for supervised content learners")
    xx,mix,base=content_features(d,train=te)
    tn=require_normal(y,tune,30);results=[];clfs={}
    for name,matrix,kind in [("A4_CharLR",xx,"lr"),("A5_CharSVM",xx,"svm"),("A5b_CharSVM_shape",mix,"svm")]:
        best=None
        for c in ([1.] if quick else [.25,1.,4.]):
            clf=(LogisticRegression(C=c,solver="liblinear",max_iter=300,class_weight="balanced",random_state=seed)
                 if kind=="lr" else LinearSVC(C=c,dual="auto",max_iter=4000,class_weight="balanced",random_state=seed))
            with warnings.catch_warnings(record=True) as w:
                warnings.simplefilter("always",ConvergenceWarning)
                clf.fit(matrix[te],ye[te])
            # Require numerical convergence for selection; record if all fail.
            converged=not any(isinstance(v.message,ConvergenceWarning) for v in w)
            score=pool_event(clf.decision_function(matrix),idx,len(rows))
            th=cutoff(score,tn);m=metric(y[tune],decisions(score[tune],th),score[tune])
            results.append({"model":name,"C":c,"converged":converged,**m})
            key=(converged,m["f1"],-m["fpr"],-c)
            if best is None or key>best[0]:best=(key,clf,c)
        clfs[name]=best[1]
        print(seed,name,"selected C",best[2],flush=True)
    base["classifiers"]=clfs
    return base,results
def content_scores(d,rows,content):
    xx,mix,_=content_features(d,bundle=content);idx=d.minute_i.to_numpy(int)
    return {n:pool_event(clf.decision_function(mix if n.endswith("_shape") else xx),idx,len(rows))
            for n,clf in content["classifiers"].items()}

def build_scores(d,rows,info,x,count,content,traffic_model,session_model,refs=None,normal=None):
    raw=raw_traffic(x,count,traffic_model);mark,available,prefix,pavail=session_scores(d,rows,info,session_model)
    raw["MARK"]=mark;raw["PREFIX"]=prefix
    raw.update(content_scores(d,rows,content))
    if refs is None:
        refs={k:np.sort(v[normal]) for k,v in raw.items()}
        refs["count_median"]=float(np.median(count[normal]))
        refs["count_mad"]=max(1.,1.4826*float(np.median(np.abs(count[normal]-refs["count_median"]))))
        refs["volume_edges"]=np.unique(np.quantile(count[normal],[1/3,2/3]))
    r={k:tail(v,refs[k]) for k,v in raw.items()}
    r["MARK"]=np.where(available,r["MARK"],0);r["PREFIX"]=np.where(pavail,r["PREFIX"],0)
    density=(r["KD"]+r["DD"])/2
    # Missing M3 is omitted, not treated as evidence of normality.
    seqden=available.astype(float)+pavail.astype(float)
    seq=(r["MARK"]+r["PREFIX"])/np.maximum(seqden,1)
    b2=(.50*r["IF"]+.25*density+.25*seq*(seqden>0))/(.75+.25*(seqden>0))
    content_score=(r["A4_CharLR"]+r["A5_CharSVM"]+r["A5b_CharSVM_shape"])/3
    traffic_score=(b2+r["ECDF"]+r["AE"])/3
    content_session=(.70*content_score+.30*r["MARK"]*available)/(.70+.30*available)
    three=(.60*content_score+.25*traffic_score+.15*r["MARK"]*available)/(.85+.15*available)
    scores={"A0_RobustZ":np.abs(count-refs["count_median"])/refs["count_mad"],
            "A1_B2_rebuilt":b2,"A2_ECDF_tail":r["ECDF"],"A3_Copula_tail":r["COPULA"],
            "A4_CharLR":raw["A4_CharLR"],"A5_CharSVM":raw["A5_CharSVM"],
            "A5b_CharSVM_shape":raw["A5b_CharSVM_shape"],"A7_Markov":r["MARK"],
            "A10_Autoencoder":r["AE"],"A12_ContentSession":content_session,
            "A13_ContentTraffic":.70*content_score+.30*traffic_score,
            "A14_ThreeLevel":three,"A15_ContextCalibrated":three}
    context=np.searchsorted(refs["volume_edges"],count,side="right")
    return scores,refs,context,{"markov_available_windows":int(available.sum()),
                               "prefix_available_windows":int(pavail.sum())}

def fit_thresholds(scores,y,cal,ctx):
    normal=require_normal(y,cal,50);out={k:cutoff(v,normal) for k,v in scores.items()}
    groups={}
    for c in np.unique(ctx):
        ni=normal[ctx[normal]==c]
        if len(ni)>=80:groups[str(int(c))]=cutoff(scores["A15_ContextCalibrated"],ni)
    out["A15_ContextCalibrated"]={"global":out["A15_ContextCalibrated"],"groups":groups}
    return out

def evaluate_scores(scores,y,part,ix,thresholds,ctx,seed,label,rows):
    if len(ix)==0:raise ValueError("Empty evaluation split")
    metrics=[];preds=[]
    for k in CONDITIONS:
        s=scores[k][ix];p=decisions(s,thresholds[k],ctx[ix]);m=metric(y[ix],p,s)
        metrics.append({"seed":seed,"model":k,"scope":label,**m,
                        "both_targets":bool(m["f1"]>=F1_TARGET and m["fpr"] is not None and m["fpr"]<=FPR_TARGET)})
        preds.extend({"seed":seed,"model":k,"minute":rows[i]["minute"],"label":int(y[i]),"prediction":int(a),"score":float(b)}
                     for i,a,b in zip(ix,p,s))
    return metrics,preds

def summary(metrics,path):
    d=pd.DataFrame(metrics);d.to_csv(path/"metrics.csv",index=False)
    a=d.groupby(["scope","model"]).agg(runs=("seed","nunique"),mean_f1=("f1","mean"),
       mean_fpr=("fpr","mean"),min_f1=("f1","min"),max_fpr=("fpr","max"),
       mean_precision=("precision","mean"),mean_recall=("recall","mean"),
       both_targets=("both_targets","sum")).sort_values(["scope","mean_f1"],ascending=[True,False])
    a.to_csv(path/"summary.csv");print(a.round(4).to_string(),flush=True);return a

def train(args):
    out=new_dir(args.out);models=out/"models";models.mkdir()
    d,rows,audit=read_x(args.archive);y,part=indices(rows)
    tr=np.flatnonzero(part=="train");va=np.flatnonzero(part=="validation")
    tune,cal=np.array_split(va,2);normal=require_normal(y,tr)
    for ii in [tune,cal]:
        require_normal(y,ii)
        if not np.any(y[ii]==1):raise ValueError("Need positives in both tune and validation halves")
    info=pairs(d,rows);x,names,count=traffic(d,rows);session_model=fit_session(d,rows,normal,info)
    allm=[];allp=[];trials=[];manifest=[]
    for seed in args.seeds:
        print("TRAIN seed",seed,"events",len(d),"minutes",len(rows),flush=True)
        content,trial=choose_content(d,rows,tr,tune,normal,seed,args.quick)
        trials.extend({"seed":seed,**r} for r in trial)
        tm=fit_traffic(x,normal,seed,args.quick)
        scores,refs,ctx,coverage=build_scores(d,rows,info,x,count,content,tm,session_model,normal=normal)
        thresholds=fit_thresholds(scores,y,cal,ctx)
        m,p=evaluate_scores(scores,y,part,cal,thresholds,ctx,seed,"source_calibration",rows)
        allm.extend(m);allp.extend(p)
        bundle={"version":VERSION,"versions":versions(),"source_sha":SOURCE_SHA,
                "seed":seed,"quick":args.quick,"content":content,"traffic":tm,"session":session_model,
                "refs":refs,"thresholds":thresholds,"traffic_names":names,"coverage":coverage,
                "training_input_sha":audit["input_sha256"],"calibration_policy":"normal-only order statistic, alpha=.04"}
        pth=models/f"seed_{seed}.joblib";joblib.dump(bundle,pth,compress=3)
        with warnings.catch_warnings():
            warnings.simplefilter("error",InconsistentVersionWarning);loaded=joblib.load(pth)
        if loaded["version"]!=VERSION:raise RuntimeError("Model round-trip failed")
        manifest.append({"file":str(pth.relative_to(out)).replace("\\","/"),"sha256":sha(pth),"seed":seed,
                         "ae_converged":tm["ae_converged"],"markov_normal_pairs":session_model["normal_pairs"]})
        pd.DataFrame(trials).to_csv(out/"tuning_trials.csv",index=False)
        pd.DataFrame(allm).to_csv(out/"metrics.csv",index=False)
        dump_json(out/"manifest_partial.json",manifest)
    a=summary(allm,out);pd.DataFrame(allp).to_csv(out/"predictions.csv",index=False)
    # Primary selection from calibration only, prefer every repeat within FPR guardrail.
    rank=a.reset_index();eligible=rank[(rank.max_fpr<=FPR_TARGET)&(rank.runs==len(args.seeds))]
    if len(eligible):
        chosen=eligible.sort_values(["mean_f1","max_fpr","model"],ascending=[False,True,True]).iloc[0]["model"]
    else:chosen=None
    dump_json(out/"frozen_manifest.json",{"version":VERSION,"versions":versions(),"source":audit,
      "models":manifest,"primary_candidate":chosen,"seeds":args.seeds,"quick":args.quick,
      "conditions":CONDITIONS,"fpr_target":FPR_TARGET,"f1_target":F1_TARGET,
      "split_counts":{k:{"windows":int(len(ii)),"normal":int((y[ii]==0).sum()),"positive":int((y[ii]==1).sum())}
                      for k,ii in [("train",tr),("tune",tune),("calibration",cal),("historical_test",np.flatnonzero(part=="test"))]},
      "scope":"Development source X weak labels; five model seeds share one chronological source split. No historical-test metric computed here.",
      "limitations":["ECDF-tail/Copula-tail are frozen-reference inspired approximations, not exact PyOD ECOD/COPOD.",
                     "Masked character structure, not raw lexical payload model.",
                     "B2 comparator rebuilt for common features, not original product artifact.",
                     "Conformal-style threshold is not a distribution-shift guarantee.",
                     "A6 Char-CNN, A8 GRU/DeepLog, A9 LogBERT and A11 Deep SVDD deferred.",
                     "Only approved local artifacts should be unpickled. Research models are not production replacements."]})
    print("FROZEN_MANIFEST_COMPLETE",chosen,flush=True)

def load_manifest(run):
    p=Path(run);m=json.loads((p/"frozen_manifest.json").read_text(encoding="utf-8"))
    if m["version"]!=VERSION:raise ValueError("Different model schema")
    for k in ["sklearn","numpy","scipy","pandas","joblib"]:
        if m["versions"][k]!=versions()[k]:raise ValueError("Runtime version mismatch: "+k)
    for v in m["models"]:
        f=(p/v["file"]).resolve()
        if not f.is_relative_to(p.resolve()) or sha(f)!=v["sha256"]:raise ValueError("Model path/hash mismatch")
    return m
def load_bundle(run,entry):
    with warnings.catch_warnings():
        warnings.simplefilter("error",InconsistentVersionWarning)
        return joblib.load(Path(run)/entry["file"])

def test(args,transfer=False):
    out=new_dir(args.out);manifest=load_manifest(args.run_dir)
    if transfer:
        d,rows,audit=read_target(args.canonical,adapt=args.adapt)
        label="target_frozen"
    else:
        d,rows,audit=read_x(args.archive);label="source_historical_retrospective"
        if audit["input_sha256"]!=manifest["source"]["input_sha256"]:raise ValueError("Source input changed")
    y,part=indices(rows);info=pairs(d,rows);x,names,count=traffic(d,rows)
    ix=np.flatnonzero(part=="test") if not transfer or args.adapt else np.arange(len(rows))
    if transfer and args.adapt:
        tr=np.flatnonzero(part=="train");cal=np.flatnonzero(part=="validation");normal=require_normal(y,tr)
        # Oracle weak-label normal prefix adaptation: no supervised target refit and no target-test fitting.
        adapted_session=fit_session(d,rows,normal,info)
    allm=[];allp=[]
    for entry in manifest["models"]:
        b=load_bundle(args.run_dir,entry);seed=b["seed"]
        if names!=b["traffic_names"]:raise ValueError("Traffic feature schema mismatch")
        scores,_,ctx,_=build_scores(d,rows,info,x,count,b["content"],b["traffic"],b["session"],refs=b["refs"])
        m,p=evaluate_scores(scores,y,part,ix,b["thresholds"],ctx,seed,label,rows)
        allm.extend(m);allp.extend(p)
        if transfer and args.adapt:
            tm=fit_traffic(x,normal,seed,b["quick"])
            scores,_,ctx,_=build_scores(d,rows,info,x,count,b["content"],tm,adapted_session,normal=normal)
            th=fit_thresholds(scores,y,cal,ctx)
            m,p=evaluate_scores(scores,y,part,ix,th,ctx,seed,"target_normal_prefix_adaptation",rows)
            allm.extend(m);allp.extend(p)
    a=summary(allm,out);pd.DataFrame(allp).to_csv(out/"predictions.csv",index=False)
    dump_json(out/"audit.json",{"version":VERSION,"source_manifest_sha256":sha(Path(args.run_dir)/"frozen_manifest.json"),
       "primary_candidate":manifest["primary_candidate"],"source":audit,"evaluation_minutes":len(ix),
       "evaluation_events":int(np.isin(d.minute_i,ix).sum()),"adapt":bool(transfer and args.adapt),
       "scope":"Previously inspected X/Y is retrospective or transfer benchmark, not independent final validation.",
       "adaptation_note":"Target normal train/validation are identified using supplied labels (oracle benchmark). Adapted and frozen results use same target test windows; no target test fitting." if transfer and args.adapt else None})
    print("EVALUATION_COMPLETE",flush=True)

def selftest():
    a,x=mask_path("/account/Secret123?password=hello","42")
    b,y=mask_path("/account/Secret123?password=other","42")
    assert a==b and x==y and "Secret" not in a and "123" not in a and "hello" not in a
    assert tail([1,2,3],[1,2,3])[0]==0
    assert np.all(np.diff(tail([1,2,3],[1,2,3]))>=0)
    assert not decisions(np.array([1.,2.]),2.).any()
    assert metric([0,0,1,1],[0,1,1,0],[0,1,1,0])["f1"]==.5
    print("SELFTEST_OK",versions(),flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    sub.add_parser("selftest")
    a=sub.add_parser("train");a.add_argument("--archive",type=Path,default=ROOT/"datasets/harici/organization-x.zip")
    a.add_argument("--seeds",type=int,nargs="+",default=SEEDS);a.add_argument("--quick",action="store_true")
    a.add_argument("--out",type=Path,required=True)
    a=sub.add_parser("historical");a.add_argument("--archive",type=Path,default=ROOT/"datasets/harici/organization-x.zip")
    a.add_argument("--run-dir",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a=sub.add_parser("transfer");a.add_argument("--canonical",type=Path,required=True)
    a.add_argument("--run-dir",type=Path,required=True);a.add_argument("--out",type=Path,required=True)
    a.add_argument("--adapt",action="store_true")
    a=p.parse_args()
    with threadpool_limits(1):
        if a.cmd=="selftest":selftest()
        elif a.cmd=="train":
            if len(set(a.seeds))!=len(a.seeds):raise ValueError("Duplicate seeds")
            train(a)
        else:test(a,transfer=a.cmd=="transfer")
if __name__=="__main__":main()
