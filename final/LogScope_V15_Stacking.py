#!/usr/bin/env python
"""LogScope V15: chronological event + behaviour stacking research.
Additive. Never modifies the running API, database or previous artifacts.
X/Y rule labels are weak; historical X and familiar Y are NOT independent tests.
"""
from __future__ import annotations
import os
for _k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[_k]="1"
import argparse,csv,gzip,hashlib,json,math,subprocess,sys,tempfile,warnings,zipfile
from pathlib import Path
from collections import Counter
from types import SimpleNamespace
import numpy as np
import pandas as pd
import joblib
import optuna
import catboost,lightgbm
from catboost import CatBoostClassifier
from lightgbm import LGBMClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.feature_selection import f_classif
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline
from sklearn.exceptions import InconsistentVersionWarning
from threadpoolctl import threadpool_limits
import LogScope_V13 as v13
import LogScope_V14_Rota_Uzmani as v14
from f1_v456 import shape,SHAPE

ROOT=Path(__file__).resolve().parent
VERSION="v15-temporal-stacking-1"
SEEDS=[42,11,23,71,97]
LIMIT=.05
# Normal reference precedes all base fitting and all out-of-fold windows.
SPECS={
    "M_HGB":("minute","HGB","general"),
    "M_LGBM":("minute","LightGBM","general"),
    "E_HGB":("event","HGB","general"),
    "E_CatBoost":("event","CatBoost","general"),
    "E_LGBM":("event","LightGBM","general"),
    "S_scan":("minute","LightGBM","scan"),
    "S_other":("minute","LightGBM","other"),
}
JOINT=[("size_depth",["bytes","depth"]),("size_path",["bytes","path_len"]),
       ("path_query",["path_len","query_len"]),("structure",["path_entropy","digit_ratio","other_ratio"])]
CONDS=["B0_volume","M_HGB","M_LGBM","M_mean","E_HGB","E_CatBoost","E_LGBM",
       "E_mean","S_scan","S_other","S_max","fixed_all_mean",
       "stack_event_only","stack_minute_only","stack_all_LR","stack_all_HGB"]
def versions():
    return {**v13.versions(),"catboost":catboost.__version__,
            "lightgbm":lightgbm.__version__,"optuna":optuna.__version__}
def sha(path):return v13.sha(path)
def safe_dir(path):return v13.new_dir(path)
def dump(path,x):v13.dump_json(path,x)
def source_hashes():
    paths=[Path(__file__),ROOT/"LogScope_V13.py",ROOT/"LogScope_V14_Rota_Uzmani.py",
           v13.EXP/"f1_v456.py",v13.EXP/"f1_v3.py",v13.EXP/"gercek_veri.py",
           v13.EXP/"hedef_deney.py"]
    return {str(p.relative_to(ROOT)).replace("\\","/"):sha(p) for p in paths}

def joint_x(archive):
    """Same original X archive, chronological windows and exclusions as V13.
    V6 numeric shape is extracted in memory from the same event, never raw text exported.
    """
    archive=Path(archive).resolve()
    if sha(archive)!=v13.SOURCE_SHA:raise ValueError("Original X archive SHA256 mismatch")
    parser=v13.parser;old=v13.old
    with tempfile.TemporaryDirectory(prefix="logscope_v15_x_") as tmp:
        prep=Path(tmp)
        subprocess.run([sys.executable,str(v13.EXP/"gercek_veri.py"),"--zip",str(archive),
                        "--out",str(prep),"--prepare-only"],cwd=ROOT,check=True)
        events=prep/"hazir_veri/events.csv";labels=prep/"hazir_veri/labels.csv"
        g,l,audit=old.read_input(SimpleNamespace(mode="external",events=events,labels=labels))
        mins=[m for m in sorted(g) if l[m]["split"]!="excluded"];mi={m:i for i,m in enumerate(mins)}
        rows=[{"minute":m.isoformat(),"split":l[m]["split"],"label":int(l[m]["label"])} for m in mins]
        with labels.open(encoding="utf-8-sig") as f:truth={r["event_id"]:int(r["is_anomaly"]) for r in csv.DictReader(f)}
        ids={}
        with events.open(encoding="utf-8-sig") as f:
            for order,r in enumerate(csv.DictReader(f)):
                t=old.stamp(r["timestamp"]);m=old.minute(t)
                if m in mi:ids[r["event_id"]]=(t,order,mi[m],r["session_id"],r["route"],truth[r["event_id"]])
        rec=[];raw=[];seen=set()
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
                    sig,num=v13.mask_path(target,size)
                    rec.append([*ids[uid],sig,*num])
                    raw.append([ids[uid][1],*shape(target,size)]);seen.add(uid)
        if seen!=set(ids):raise ValueError("Unmatched archive events")
        d,rows=v13.finalize(rec,rows)
        q=pd.DataFrame(raw,columns=["order",*SHAPE]).set_index("order").reindex(d.order.to_numpy())
        if q.isna().any().any():raise ValueError("V6 event alignment failed")
        for c in SHAPE:d["v6_"+c]=q[c].to_numpy(float)
    audit.update({"archive_sha256":v13.SOURCE_SHA,"retained_events":len(d),"retained_minutes":len(rows),
                  "label_kind":"weak YAML rule labels, not independently confirmed attacks"})
    return d,rows,audit

def joint_target(path):
    # V13 canonical reader verifies event IDs and chronological alignment.
    d,rows,audit=v13.read_target(path,adapt=False)
    q=pd.read_csv(path,usecols=["timestamp","request_target","response_bytes"],
                  dtype=str,keep_default_na=False,encoding="utf-8-sig")
    q["_time"]=[v13.old.stamp(t) for t in q.timestamp]
    q=q.sort_values("_time",kind="stable").reset_index(drop=True)
    if len(q)!=len(d):raise ValueError("Unexpected target exclusion")
    qq=q.iloc[d.order.to_numpy(int)]
    if not np.array_equal(pd.to_datetime(qq["_time"],utc=True).to_numpy(),pd.to_datetime(d.time,utc=True).to_numpy()):
        raise ValueError("Target time alignment mismatch")
    x=np.array([shape(t,s) for t,s in zip(qq.request_target,qq.response_bytes)],float)
    for j,c in enumerate(SHAPE):d["v6_"+c]=x[:,j]
    return d,rows,audit

def v6_event_frame(d,ref=None,normal=None):
    """Rebuild V6's 29 numeric event features using a frozen EARLY normal
    reference rather than frequencies learned from later OOF training windows.
    All per-minute/session aggregates are available at minute close.
    """
    e=d[["minute_i","session","route"]].copy()
    for c in SHAPE:e[c]=d["v6_"+c].to_numpy(float)
    if ref is None:
        assert normal is not None and int(normal.sum())>=100
        ref={"routes":Counter(e.loc[normal,"route"]),"joint":{}}
        for name,fields in JOINT:
            q=np.floor(e[fields].to_numpy()*2).astype("int64")
            ref["joint"][name]=Counter(map(tuple,q[normal]))
    e["route_freq"]=[math.log1p(ref["routes"].get(r,0)) for r in e.route]
    for name,fields in JOINT:
        q=np.floor(e[fields].to_numpy()*2).astype("int64")
        e[name+"_freq"]=[math.log1p(ref["joint"][name].get(tuple(v),0)) for v in q]
    grp=e.groupby(["minute_i","session"],sort=False)
    e["client_count"]=np.log1p(grp.route.transform("size"))
    e["client_unique"]=np.log1p(grp.route.transform("nunique"))
    e["client_rarity_mean"]=grp.route_freq.transform("mean")
    e["client_rarity_min"]=grp.route_freq.transform("min")
    e["client_size_min"]=grp.bytes.transform("min")
    e["client_size_max"]=grp.bytes.transform("max")
    e["client_path_max"]=grp.path_len.transform("max")
    e["minute_count"]=np.log1p(e.groupby("minute_i").route.transform("size"))
    e["minute_unique"]=np.log1p(e.groupby("minute_i").route.transform("nunique"))
    cols=["route_freq",*SHAPE,*[a+"_freq" for a,_ in JOINT],"client_count","client_unique",
          "client_rarity_mean","client_rarity_min","client_size_min","client_size_max",
          "client_path_max","minute_count","minute_unique"]
    assert len(cols)==29
    return e[cols].astype(float),ref

def design(d,rows,part,refs=None):
    mi=d.minute_i.to_numpy(int);y=np.array([r["label"] for r in rows],int)
    if refs is None:
        norm=np.flatnonzero((part=="reference")&(y==0))
        rv=v14.fit_reference(d,mi,norm)
        ev,re=v6_event_frame(d,normal=np.isin(mi,norm))
        refs={"v14":rv,"v6":re}
    else:ev,_=v6_event_frame(d,refs["v6"])
    mv=v14.exploration(d,rows,part,refs["v14"])
    # Group IDs used only to pool scores at the closed minute. Never model input.
    groups=pd.factorize(pd.MultiIndex.from_arrays([d.minute_i,d.session]),sort=False)[0]
    gmi=np.full(int(groups.max())+1,-1,int);gmi[groups]=mi
    cnt=np.bincount(mi,minlength=len(rows))
    data={"m":mv.to_numpy(float),"e":ev.to_numpy(float),"mi":mi,"g":groups,"gmi":gmi,
          "count":cnt,"y":y,"ey":d.label.to_numpy(int),"mnames":list(mv.columns),"enames":list(ev.columns)}
    if not all(np.isfinite(data[k]).all() for k in ["m","e"]):raise ValueError("Nonfinite design")
    return data,refs

def metric(y,s,t):return v14.stats(y,s,t)
def threshold(y,s,limit=LIMIT):return v14.choose_threshold(y,s,limit)
def features_for(data,kind,rows,target,selection):
    names=data["mnames"] if kind=="minute" else data["enames"]
    x=data["m"] if kind=="minute" else data["e"]
    if selection=="all":return np.arange(x.shape[1])
    if selection=="behaviour":
        ix=np.array([i for i,n in enumerate(names) if n.startswith("session_") or n.startswith("log_") or any(k in n for k in ("rarity","novel","rare","distinct","routes_per"))])
        if not len(ix):raise ValueError("No behaviour columns")
        return ix
    if selection=="shape":
        ix=np.array([i for i,n in enumerate(names) if n in SHAPE])
        if not len(ix):raise ValueError("No shape columns")
        return ix
    k=int(selection[3:])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        f,_=f_classif(x[rows],target)
    rank=np.argsort(-np.nan_to_num(f,nan=-1,posinf=1e30),kind="stable")
    return np.sort(rank[:min(k,len(rank))])

def default_config(spec):
    k,family,target=spec
    return {"iter":100,"leaves":31,"depth":6,"lr":.07,"reg":3.,"weight":"sqrt","features":"all"}

def config_trial(tr,spec):
    k,family,_=spec
    return {"iter":tr.suggest_categorical("iter",[80,140,220]),
            "leaves":tr.suggest_categorical("leaves",[15,31,63]),
            "depth":tr.suggest_int("depth",4,7),
            "lr":tr.suggest_float("lr",.035,.12,log=True),
            "reg":tr.suggest_float("reg",1.,10.,log=True),
            "weight":tr.suggest_categorical("weight",["none","sqrt"]),
            "features":tr.suggest_categorical("features",["all","top64","behaviour"] if k=="minute" else ["all","shape"])}

def fit_one(data,fit_m,spec,cfg,seed):
    kind,family,target=spec
    if kind=="event":
        ids=np.flatnonzero(np.isin(data["mi"],fit_m));yy=data["ey"][ids];x=data["e"]
        w=1/np.sqrt(data["count"][data["mi"][ids]])
    else:
        yt=data[target] if target!="general" else data["y"]
        ids=fit_m if target=="general" else fit_m[(data["y"][fit_m]==0)|(yt[fit_m]==1)]
        yy=yt[ids];x=data["m"];w=np.ones(len(ids))
    n0=int((yy==0).sum());n1=int((yy==1).sum())
    if min(n0,n1)<5:raise ValueError(f"Insufficient class support for {spec}: {n0}/{n1}")
    if cfg["weight"]=="sqrt":w=w*np.where(yy==1,min(12.,math.sqrt(n0/n1)),1.)
    w=w/w.mean()
    ix=features_for(data,kind,ids,yy,cfg["features"])
    if family=="HGB":
        model=HistGradientBoostingClassifier(max_iter=cfg["iter"],max_leaf_nodes=cfg["leaves"],
              learning_rate=cfg["lr"],l2_regularization=cfg["reg"],max_depth=cfg["depth"],
              min_samples_leaf=20,random_state=seed,early_stopping=False)
    elif family=="CatBoost":
        model=CatBoostClassifier(iterations=cfg["iter"],depth=cfg["depth"],
              learning_rate=cfg["lr"],l2_leaf_reg=cfg["reg"],random_seed=seed,
              thread_count=1,verbose=False,allow_writing_files=False)
    else:
        model=LGBMClassifier(n_estimators=cfg["iter"],num_leaves=cfg["leaves"],
              max_depth=cfg["depth"],learning_rate=cfg["lr"],reg_lambda=cfg["reg"],
              min_child_samples=25,random_state=seed,n_jobs=1,verbosity=-1)
    model.fit(x[ids][:,ix],yy,sample_weight=w)
    return {"model":model,"columns":ix,"spec":spec,"config":cfg}

def event_pool(s,mi,groups,n):
    # max, mean, top-three mean, fraction high, mean client-peak, max client-mean.
    q=pd.DataFrame({"m":mi,"g":groups,"s":s})
    gr=q.groupby("m",sort=True).s
    a=gr.agg(["max","mean"])
    # Top-k average without Python per-group loops.
    top=q.sort_values(["m","s"],ascending=[True,False],kind="stable").groupby("m",sort=False).head(3)
    a["top3"]=top.groupby("m").s.mean()
    a["fraction_high"]=q.assign(high=(q.s>.5).astype(float)).groupby("m").high.mean()
    g=q.groupby(["m","g"]).s.agg(["max","mean"])
    a["client_peak_mean"]=g["max"].groupby(level=0).mean()
    a["client_mean_max"]=g["mean"].groupby(level=0).max()
    a=a.reindex(range(n))
    return a.to_numpy(float),list(a.columns)

def score_one(data,obj,eval_m):
    kind,_,_=obj["spec"];model=obj["model"];cols=obj["columns"]
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore",message="X does not have valid feature names")
        if kind=="minute":
            a=model.predict_proba(data["m"][eval_m][:,cols])[:,1]
            return a[:,None],["prob"]
        ids=np.flatnonzero(np.isin(data["mi"],eval_m))
        s=model.predict_proba(data["e"][ids][:,cols])[:,1]
    a,names=event_pool(s,data["mi"][ids],data["g"][ids],len(data["y"]))
    return a[eval_m],names

def make_meta(data,objects,eval_m):
    xs=[];ns=[]
    for name,obj in objects.items():
        x,names=score_one(data,obj,eval_m);xs.append(x);ns.extend([name+"_"+n for n in names])
    z=np.column_stack(xs)
    if not np.isfinite(z).all():raise ValueError("Invalid OOF scores")
    return z,ns

def opt_configs(data,train,seed,trials,out):
    """Inner chronological holdout entirely before OOF. No tuning/cal/test leakage."""
    warm=train[:int(.48*len(train))]
    cut=int(.70*len(warm));fit=warm[:cut];val=warm[cut:]
    if not (len(fit) and len(val) and fit.max()<val.min()):raise ValueError("Inner split")
    cfgs={};records=[]
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    for name,spec in SPECS.items():
        base=default_config(spec)
        def evaluate(cfg):
            obj=fit_one(data,fit,spec,cfg,seed)
            s,_=score_one(data,obj,val)
            t,m=threshold(data["y"][val],s[:,0])
            return m,t
        # Include fixed baseline configuration; trials only improve inner validation.
        m,t=evaluate(base)
        candidates=[((m["f1"],-m["fpr"]),base)]
        records.append(dict(base=name,trial="default",threshold=t,config=json.dumps(base),**m))
        study=optuna.create_study(direction="maximize",sampler=optuna.samplers.TPESampler(seed=seed))
        def objective(tr):
            cfg=config_trial(tr,spec)
            m,t=evaluate(cfg)
            records.append(dict(base=name,trial=str(tr.number),threshold=t,config=json.dumps(cfg),**m))
            candidates.append(((m["f1"],-m["fpr"]),cfg))
            return m["f1"]
        if trials:study.optimize(objective,n_trials=trials,show_progress_bar=False)
        key,cfg=max(candidates,key=lambda a:a[0]);cfgs[name]=cfg
        print("INNER_SELECTED",name,round(key[0],4),cfg,flush=True)
        pd.DataFrame(records).to_csv(out/"optuna_trials.csv",index=False)
    dump(out/"inner_selection.json",{"seed":seed,"fit_minutes":len(fit),"inner_validation_minutes":len(val),
                                     "warmup_minutes":len(warm),"configs":cfgs})
    return cfgs,warm

def fit_objects(data,fit,cfgs,seed):
    return {name:fit_one(data,fit,spec,cfgs[name],seed) for name,spec in SPECS.items()}

def fit_stack(z,names,y,seed):
    e=np.array([i for i,n in enumerate(names) if n.startswith("E_")])
    m=np.array([i for i,n in enumerate(names) if n.startswith(("M_","S_"))])
    all_ix=np.arange(len(names))
    models={}
    for name,ix in [("stack_event_only",e),("stack_minute_only",m),("stack_all_LR",all_ix)]:
        clf=make_pipeline(StandardScaler(),LogisticRegression(C=.5,max_iter=1000,random_state=seed,
                          class_weight="balanced"))
        clf.fit(z[:,ix],y);models[name]={"model":clf,"columns":ix}
    clf=HistGradientBoostingClassifier(max_iter=90,max_leaf_nodes=15,max_depth=3,
                         learning_rate=.06,l2_regularization=5.,min_samples_leaf=30,
                         random_state=seed,early_stopping=False)
    clf.fit(z,y);models["stack_all_HGB"]={"model":clf,"columns":all_ix}
    return models

def conditions(z,names,stack,volume):
    ix={n:i for i,n in enumerate(names)}
    scores={"B0_volume":volume}
    for name in SPECS:
        scores[name]=z[:,ix[name+("_max" if name.startswith("E_") else "_prob")]]
    scores["M_mean"]=.5*(scores["M_HGB"]+scores["M_LGBM"])
    scores["E_mean"]=np.mean([scores[x] for x in ("E_HGB","E_CatBoost","E_LGBM")],axis=0)
    scores["S_max"]=np.maximum(scores["S_scan"],scores["S_other"])
    scores["fixed_all_mean"]=(scores["M_mean"]+scores["E_mean"]+scores["S_max"])/3
    for name,obj in stack.items():
        scores[name]=obj["model"].predict_proba(z[:,obj["columns"]])[:,1]
    if set(scores)!=set(CONDS):raise ValueError("Conditions mismatch")
    return scores

def summarize(records,path):
    m=pd.DataFrame(records)
    m.to_csv(path/"metrics.csv",index=False)
    a=m.groupby(["scope","model"]).agg(runs=("seed","nunique"),mean_f1=("f1","mean"),
          mean_fpr=("fpr","mean"),mean_precision=("precision","mean"),mean_recall=("recall","mean"),
          min_f1=("f1","min"),max_fpr=("fpr","max"),both_targets=("both_targets","sum"))
    a=a.sort_values(["mean_f1"],ascending=False);a.to_csv(path/"summary.csv")
    print(a.round(4).to_string(),flush=True)

def run_train(a):
    out=safe_dir(a.out)
    d,rows,audit=joint_x(a.archive);part=v14.phases(rows)
    data,refs=design(d,rows,part);y=data["y"]
    cats,scan=v14.family_labels(a.archive,rows,d,part)
    data["scan"]=scan.astype(int);data["other"]=((y==1)&~scan).astype(int)
    train=np.flatnonzero(part=="train");tune=np.flatnonzero(part=="tune");cal=np.flatnonzero(part=="calibration")
    normal=np.flatnonzero((part=="reference")&(y==0))
    assert normal.max()<train.min()<train.max()<tune.min()<tune.max()<cal.min()
    print("FEATURES_READY",len(d),len(rows),data["e"].shape[1],data["m"].shape[1],flush=True)
    cfgs,warm=opt_configs(data,train,a.seeds[0],a.trials,out)
    folds=[v for v in np.array_split(train[len(warm):],a.folds) if len(v)]
    vix=data["mnames"].index("log_requests")
    med=float(np.median(data["m"][normal,vix]));mad=max(float(np.median(abs(data["m"][normal,vix]-med))*1.4826),1e-6)
    rec=[];pred=[];category=[];manifest=[];foldlog=[]
    for seed in a.seeds:
        zs=[];ys=[];names=None;seen=[]
        for k,ev in enumerate(folds):
            fit=train[train<ev.min()]
            assert len(fit) and fit.max()<ev.min() and not np.intersect1d(fit,ev).size
            objects=fit_objects(data,fit,cfgs,seed)
            z,n=make_meta(data,objects,ev)
            if names is None:names=n
            assert names==n
            zs.append(z);ys.append(y[ev]);seen.extend(ev.tolist())
            foldlog.append({"seed":seed,"fold":k,"fit":len(fit),"heldout":len(ev),
                           "fit_last":rows[int(fit.max())]["minute"],"heldout_first":rows[int(ev.min())]["minute"],
                           "heldout_last":rows[int(ev.max())]["minute"]})
            print("OOF_COMPLETE",seed,k,len(fit),len(ev),flush=True)
        assert len(seen)==len(set(seen)) and seen==train[len(warm):].tolist()
        z=np.vstack(zs);yt=np.concatenate(ys);stack=fit_stack(z,names,yt,seed)
        # Final bases refit on training only. Meta model never fit on in-sample base predictions.
        objects=fit_objects(data,train,cfgs,seed)
        ev=np.r_[tune,cal]
        z,n=make_meta(data,objects,ev);assert names==n
        ss=conditions(z,names,stack,abs(data["m"][ev,vix]-med)/mad)
        cuts={};tune_metrics={}
        for name,s in ss.items():
            th,mt=threshold(y[tune],s[:len(tune)])
            cuts[name]=th;tune_metrics[name]=mt
        # Tune is used once for primary/thresholds. Calibration only evaluated AFTER.
        primary=max(CONDS,key=lambda name:(tune_metrics[name]["f1"],-tune_metrics[name]["fpr"],name))
        for name,s in ss.items():
            th=cuts[name];mc=metric(y[cal],s[len(tune):],th);mt=tune_metrics[name]
            rec.append(dict(seed=seed,scope="source_calibration",model=name,threshold=th,
                       tune_f1=mt["f1"],tune_fpr=mt["fpr"],selected=(name==primary),
                       both_targets=(mc["f1"]>=.85 and mc["fpr"]<=.05),**mc))
            pp=s[len(tune):]>th
            pred.extend(dict(seed=seed,model=name,minute=rows[int(i)]["minute"],
                        label=int(y[i]),prediction=int(p),score=float(sc))
                        for i,p,sc in zip(cal,pp,s[len(tune):]))
            for c in sorted({c for i in cal for c in cats[int(i)]}):
                mask=np.array([c in cats[int(i)] for i in cal]);hits=int((mask&pp).sum())
                category.append(dict(seed=seed,model=name,rule_label=c,positive_windows=int(mask.sum()),
                                     detected=hits,recall=hits/int(mask.sum())))
        artifact=out/f"seed_{seed}.joblib"
        joblib.dump({"version":VERSION,"versions":versions(),"refs":refs,"objects":objects,"stack":stack,
                     "meta_names":names,"mnames":data["mnames"],"enames":data["enames"],
                     "cuts":cuts,"primary":primary,"volume_median":med,"volume_mad":mad},artifact,compress=3)
        manifest.append({"seed":seed,"file":artifact.name,"sha256":sha(artifact),"primary":primary,
                         "primary_tune_f1":tune_metrics[primary]["f1"],"primary_tune_fpr":tune_metrics[primary]["fpr"]})
        print("SEED_COMPLETE",seed,primary,flush=True)
        pd.DataFrame(pred).to_csv(out/"predictions.csv",index=False)
        pd.DataFrame(category).to_csv(out/"category_recall.csv",index=False)
        pd.DataFrame(foldlog).to_csv(out/"oof_folds.csv",index=False)
        summarize(rec,out)
    dump(out/"manifest.json",{"status":"COMPLETE","version":VERSION,"versions":versions(),
         "source":audit,"source_code_sha256":source_hashes(),"seeds":a.seeds,"trials_per_base":a.trials,
         "conditions":CONDS,"models":manifest,"feature_counts":{"event":len(data["enames"]),"minute":len(data["mnames"])},
         "event_features":data["enames"],"minute_features":data["mnames"],
         "split_counts":{str(k):int((part==k).sum()) for k in np.unique(part)},
         "scope":"X weak-label development calibration; repeated source, not independent.",
         "protocol":"Early normal reference frozen. Inner warmup chronological Optuna tuning; expanding past-only OOF stack; final bases train only; primary and threshold tune only; calibration descriptive only.",
         "limitations":["V6 numeric structural aggregates include length/entropy of query, not literal query values; private raw data and pseudonymous reference artifacts must remain local.",
                        "Supervised weak-label specialist models, not original normal-only B2.",
                        "Same X source previously examined. Five model seeds are not independent datasets or live traffic seeds.",
                        "No production deployment. No historical test metrics in train command.",
                        "Per-minute closed-window event aggregates, not instant request blocking."]})
    print("V15_COMPLETE",out,flush=True)

def load_manifest(run):
    run=Path(run)
    man=json.loads((run/"manifest.json").read_text(encoding="utf-8"))
    if man.get("status")!="COMPLETE" or man.get("version")!=VERSION:raise ValueError("Incomplete or wrong training manifest")
    now=versions()
    for k in ("sklearn","numpy","scipy","pandas","joblib","catboost","lightgbm","optuna"):
        if now[k]!=man["versions"][k]:raise ValueError("Version mismatch: "+k)
    if man["source_code_sha256"]!=source_hashes():raise ValueError("Source code changed since training")
    return man

def run_eval(a):
    run=Path(a.run_dir);man=load_manifest(run);out=safe_dir(a.out)
    if a.cmd=="historical":
        d,rows,audit=joint_x(a.archive);part=v14.phases(rows);ev=np.flatnonzero(part=="test")
        if audit["archive_sha256"]!=man["source"]["archive_sha256"] or audit["input_sha256"]!=man["source"]["input_sha256"]:
            raise ValueError("Training data/split differs")
        scope="historical_X_previously_seen"
    else:
        d,rows,audit=joint_target(a.canonical);part=np.array(["target"]*len(rows));ev=np.arange(len(rows))
        scope="frozen_external_provenance_not_verified"
    rec=[];pred=[]
    for item in man["models"]:
        f=run/item["file"]
        if f.parent.resolve()!=run.resolve() or sha(f)!=item["sha256"]:raise ValueError("Artifact hash mismatch")
        # Only trusted local model files; pickle is unsafe for arbitrary uploads.
        with warnings.catch_warnings():
            warnings.simplefilter("error",InconsistentVersionWarning);obj=joblib.load(f)
        data,_=design(d,rows,part,obj["refs"])
        if data["mnames"]!=obj["mnames"] or data["enames"]!=obj["enames"]:raise ValueError("Feature schema mismatch")
        z,n=make_meta(data,obj["objects"],ev)
        if n!=obj["meta_names"]:raise ValueError("Meta schema mismatch")
        v=data["m"][:,data["mnames"].index("log_requests")]
        ss=conditions(z,n,obj["stack"],abs(v[ev]-obj["volume_median"])/obj["volume_mad"])
        y=data["y"][ev]
        if len(np.unique(y))!=2:raise ValueError("Evaluation requires both classes")
        for name,s in ss.items():
            th=obj["cuts"][name];m=metric(y,s,th)
            rec.append(dict(seed=item["seed"],scope=scope,model=name,threshold=th,
                            selected=name==obj["primary"],both_targets=m["f1"]>=.85 and m["fpr"]<=.05,**m))
            pred.extend(dict(seed=item["seed"],model=name,minute=rows[int(i)]["minute"],
                 label=int(t),prediction=int(p),score=float(v)) for i,t,p,v in zip(ev,y,s>th,s))
    pd.DataFrame(pred).to_csv(out/"predictions.csv",index=False);summarize(rec,out)
    dump(out/"evaluation_manifest.json",{"status":"COMPLETE","scope":scope,"source":audit,
         "train_manifest_sha256":sha(run/"manifest.json"),"versions":versions(),
         "models":man["models"],"notes":"All coefficients, references, selected model and thresholds frozen. Target labels only for metrics; independent status requires verified provenance."})
    print("V15_EVAL_COMPLETE",out,flush=True)

def selftest():
    v14.selftest()
    # Tiny synthetic fixture checks code mechanics only, not research performance.
    mi=np.array([0,0,1,1,1]);g=np.array([0,1,2,2,3]);s=np.array([.1,.8,.2,.9,.4])
    a,n=event_pool(s,mi,g,2)
    assert np.allclose(a[:,0],[.8,.9]) and np.allclose(a[:,1],[.45,.5])
    assert np.allclose(a[:,2],[.45,.5])
    assert np.allclose(a[:,4],[.45,.65])
    assert np.allclose(a[:,5],[.8,.55])
    y=np.r_[np.zeros(40,int),np.ones(10,int)]
    score=np.r_[np.zeros(40),np.ones(10)]
    th,m=threshold(y,score);assert m["f1"]==1 and m["fpr"]==0
    # Verify event feature schema and that future records cannot change early scores.
    d=pd.DataFrame({"minute_i":[0,0,1,1,2,2],"session":["s","s","s","s","t","t"],
                    "route":["r","r","b","c","d","r"]})
    for k in SHAPE:d["v6_"+k]=1.
    ref={"routes":Counter({"r":10}),"joint":{name:Counter({tuple([2]*len(fields)):10}) for name,fields in JOINT}}
    f,_=v6_event_frame(d,ref)
    short,_=v6_event_frame(d[d.minute_i<2],ref)
    pd.testing.assert_frame_equal(f.iloc[:4],short)
    assert len(f.columns)==29
    print("V15_SELFTEST_OK",versions(),flush=True)

def main():
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest="cmd",required=True)
    sub.add_parser("selftest")
    t=sub.add_parser("train");t.add_argument("--archive",type=Path,default=ROOT/"datasets/harici/organization-x.zip")
    t.add_argument("--out",type=Path,required=True);t.add_argument("--seeds",nargs="+",type=int,default=[42])
    t.add_argument("--trials",type=int,default=3,help="Optuna trials per base, plus fixed default")
    t.add_argument("--folds",type=int,default=3)
    h=sub.add_parser("historical");h.add_argument("--archive",type=Path,default=ROOT/"datasets/harici/organization-x.zip")
    h.add_argument("--run-dir",type=Path,required=True);h.add_argument("--out",type=Path,required=True)
    x=sub.add_parser("transfer");x.add_argument("--canonical",type=Path,required=True)
    x.add_argument("--run-dir",type=Path,required=True);x.add_argument("--out",type=Path,required=True)
    a=parser.parse_args()
    with threadpool_limits(1):
        if a.cmd=="selftest":selftest()
        elif a.cmd=="train":
            if not (0<=a.trials<=100 and 2<=a.folds<=8 and len(a.seeds)==len(set(a.seeds))):
                raise ValueError("Invalid trials/folds/seeds")
            run_train(a)
        else:run_eval(a)

if __name__=="__main__":main()
