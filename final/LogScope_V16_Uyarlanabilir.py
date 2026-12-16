"""LogScope V16 research-only, cohort-local behavior + frozen cross-host transfer.
No application/database/accepted V11 changes. Weak rule labels, historical cohorts.
Input: existing local canonical CSV from prepare_y_v8_cohort.py.
Outputs only aggregate metrics, no raw request targets/client IDs/prediction rows.
"""
from __future__ import annotations
import argparse, csv, hashlib, json, math, sys, tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
import numpy as np
import sklearn, joblib
from sklearn.cluster import KMeans, DBSCAN
from sklearn.ensemble import IsolationForest, HistGradientBoostingClassifier, ExtraTreesClassifier
from sklearn.metrics import average_precision_score, confusion_matrix
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import RobustScaler
from threadpoolctl import threadpool_limits

FEATURES = (
    "log_events", "log_clients", "log_paths", "log_client_path_pairs",
    "clients_per_event", "paths_per_event", "pairs_per_event",
    "top_client_share", "top_path_share", "top_pair_share",
    "repeat_client_event_share", "repeat_path_event_share", "repeat_pair_event_share",
    "client_hhi", "path_hhi", "pair_hhi",
    "log_max_client_events", "log_max_pair_events", "log_max_second_events",
    "active_seconds_fraction", "time_span_seconds", "median_gap_seconds",
    "zero_gap_fraction", "single_event",
    "prior5_observed_count", "prior5_log_event_median", "prior5_log_pair_max_median",
    "prior5_top_pair_share_median", "log_event_delta5", "log_pair_max_delta5",
    "prior15_observed_count", "prior15_log_event_median", "prior15_log_pair_max_median",
    "prior15_top_pair_share_median", "log_event_delta15", "log_pair_max_delta15",
)
BASE_N = 24
FIELDS = {"event_id", "timestamp", "client_id", "request_target", "response_bytes", "is_anomaly"}
DEFAULT_SEEDS = [42, 11, 23, 71, 97]
NORMAL_PRIMARY = "N_hybrid"
SUPERVISED_PRIMARY = "S_ensemble"

def sha(path):
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def token(value):
    return hashlib.blake2b(value.encode("utf-8"), digest_size=16).digest()

def path_token(target):
    # Query/fragment content never enters even the transient path group.
    if target.startswith(("http://", "https://")):
        try:
            path = urlsplit(target).path
        except ValueError:
            path = target.split("?", 1)[0].split("#", 1)[0]
    else:
        path = target.split("?", 1)[0].split("#", 1)[0]
    return token(path or "/")

class Bucket:
    __slots__ = ("clients", "paths", "pairs", "times")
    def __init__(self):
        self.clients = Counter()
        self.paths = Counter()
        self.pairs = Counter()
        self.times = []
    def add(self, client, path, second):
        self.clients[client] += 1
        self.paths[path] += 1
        self.pairs[(client, path)] += 1
        self.times.append(second)
    def features(self):
        n = len(self.times)
        cs, ps, pairs = [np.fromiter(c.values(), dtype=float) for c in
                         (self.clients, self.paths, self.pairs)]
        ts = np.sort(np.array(self.times, dtype=float))
        gaps = np.diff(ts)
        sec = np.bincount(ts.astype(int), minlength=60)
        return [math.log1p(n), math.log1p(len(cs)), math.log1p(len(ps)),
                math.log1p(len(pairs)), len(cs)/n, len(ps)/n, len(pairs)/n,
                cs.max()/n, ps.max()/n, pairs.max()/n,
                cs[cs>1].sum()/n, ps[ps>1].sum()/n, pairs[pairs>1].sum()/n,
                np.square(cs/n).sum(), np.square(ps/n).sum(), np.square(pairs/n).sum(),
                math.log1p(cs.max()), math.log1p(pairs.max()), math.log1p(sec.max()),
                np.count_nonzero(sec)/60, ts[-1]-ts[0],
                float(np.median(gaps)) if len(gaps) else 0.,
                float(np.mean(gaps==0)) if len(gaps) else 0., float(n==1)]

def utc_minute(t):
    return datetime.fromtimestamp(int(t)*60, timezone.utc).isoformat(timespec="minutes")

def read_cohort(path):
    buckets = defaultdict(Bucket)
    label = {}
    ids = set()
    count = positives = 0
    before_hash = sha(path)
    with open(path, encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        if not FIELDS.issubset(reader.fieldnames or []):
            raise ValueError("Canonical schema missing required fields")
        for i, row in enumerate(reader, 2):
            try:
                if not row["event_id"] or not row["client_id"] or not row["request_target"]:
                    raise ValueError("Missing ID/target")
                e = token(row["event_id"])
                if e in ids:
                    raise ValueError("Duplicate event_id")
                ids.add(e)
                if row["is_anomaly"] not in ("0", "1"):
                    raise ValueError("Nonbinary label")
                dt = datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if dt.utcoffset() is None:
                    raise ValueError("Timezone required")
                ts = dt.timestamp()
                minute = math.floor(ts/60)
                # Feature extractor has no label argument.
                buckets[minute].add(token(row["client_id"]), path_token(row["request_target"]),
                                    ts - minute*60)
                y = int(row["is_anomaly"])
                label[minute] = max(label.get(minute, 0), y)
                count += 1
                positives += y
            except (ValueError, TypeError, OverflowError, KeyError) as err:
                raise ValueError(f"Invalid canonical row {i}: {type(err).__name__}") from None
            if count % 100000 == 0:
                print(f"{path.name}: {count:,} events", flush=True)
    if before_hash != sha(path):
        raise ValueError("Input changed during reading")
    if not buckets:
        raise ValueError("Empty cohort")
    times = np.array(sorted(buckets), dtype=np.int64)
    base = np.array([buckets.pop(k).features() for k in times], dtype=float)
    yy = np.array([label[k] for k in times], dtype=np.int8)
    del buckets, label, ids
    # Causal context: only strictly earlier observed minutes. Gaps are not
    # fabricated as normal zero-traffic minutes. No state is fitted to labels.
    x = np.empty((len(times), len(FEATURES)), dtype=float)
    x[:, :BASE_N] = base
    for i,t in enumerate(times):
        j = BASE_N
        for span in (5,15):
            lo = int(np.searchsorted(times, t-span, side="left"))
            hist = base[lo:i]
            if len(hist):
                v = np.median(hist[:, [0,17,9]], axis=0)
            else:
                # Explicit availability count=0; no past observations.
                v = np.zeros(3)
            x[i,j:j+6] = [len(hist), *v, base[i,0]-v[0] if len(hist) else 0.,
                           base[i,17]-v[1] if len(hist) else 0.]
            j += 6
    if not np.isfinite(x).all():
        raise ValueError("Nonfinite feature")
    return {"times":times, "x":x, "y":yy, "audit":{
        "sha256":before_hash, "events":count, "positive_rule_events":positives,
        "minutes":len(times), "positive_rule_minutes":int(yy.sum()),
        "start":utc_minute(times[0]), "end":utc_minute(times[-1])}}

def partitions(data, cutoff=None):
    n = len(data["y"])
    a,b = int(.60*n),int(.80*n)
    tr,va,te = np.arange(a),np.arange(a,b),np.arange(b,n)
    if cutoff is not None:
        tr = tr[data["times"][tr] < cutoff]
        va = va[data["times"][va] < cutoff]
    for idx in (tr,va):
        if len(idx)<20 or np.min(np.bincount(data["y"][idx], minlength=2))<10:
            raise ValueError("Insufficient both-class train/calibration windows")
    if len(te)<20:
        raise ValueError("Insufficient chronological test windows")
    return tr,va,te

def describe(data, idx):
    y=data["y"][idx]
    return {"minutes":len(idx),"normal_rule_negative":int((y==0).sum()),
            "positive_rule_minutes":int(y.sum()),"start":utc_minute(data["times"][idx[0]]),
            "end":utc_minute(data["times"][idx[-1]])}

def ecdf(reference, values):
    return np.searchsorted(reference,values,side="right")/len(reference)

def raw_normal_scores(bundle,x):
    z=np.clip(bundle["scaler"].transform(x),-20,20)
    zdist=np.abs(z)
    return {"B0_volume":np.abs(z[:,0]),
            "N_robust":np.mean(np.sort(zdist,axis=1)[:,-5:],axis=1),
            "N_IF":-bundle["iforest"].score_samples(z),
            "N_KMeans":np.min(bundle["kmeans"].transform(z),axis=1),
            "N_DBSCAN":bundle["db_core_nn"].kneighbors(z,return_distance=True)[0][:,0]}

def scores(bundle,x):
    rs=raw_normal_scores(bundle,x)
    n_parts=["N_robust","N_IF","N_KMeans","N_DBSCAN"]
    ranks=np.column_stack([ecdf(bundle["reference"][k],rs[k]) for k in n_parts])
    # Fixed hybrid, not chosen based on test; incorporates all four signals.
    rs[NORMAL_PRIMARY]=np.mean(ranks,axis=1)
    # Scores are from supervised comparison only, not the normal-only family.
    rs["S_HGB"]=bundle["hgb"].predict_proba(x)[:,1]
    rs["S_ExtraTrees"]=bundle["extra"].predict_proba(x)[:,1]
    rs[SUPERVISED_PRIMARY]=(rs["S_HGB"]+rs["S_ExtraTrees"])/2
    return rs

def fit(data,tr,seed):
    x,y=data["x"][tr],data["y"][tr]
    normal=x[y==0]
    scaler=RobustScaler(quantile_range=(10,90)).fit(normal)
    z=np.clip(scaler.transform(normal),-20,20)
    rng=np.random.default_rng(seed)
    # Fixed seed-based cap prevents DBSCAN neighborhood-memory explosion.
    sample=z[rng.choice(len(z),min(len(z),4000),replace=False)]
    k=min(8,len(sample))
    nn=NearestNeighbors(n_neighbors=min(10,len(sample))).fit(sample)
    d=nn.kneighbors(sample,return_distance=True)[0][:,-1]
    eps=max(float(np.quantile(d,.9)),1e-6)
    db=DBSCAN(eps=eps,min_samples=min(10,len(sample)),n_jobs=1).fit(sample)
    if not len(db.components_):
        raise ValueError("No DBSCAN core samples; do not fabricate score")
    b={"scaler":scaler,
       "iforest":IsolationForest(n_estimators=160,random_state=seed,n_jobs=1).fit(z),
       "kmeans":KMeans(n_clusters=k,n_init=10,random_state=seed).fit(z),
       "db_core_nn":NearestNeighbors(n_neighbors=1).fit(db.components_),
       "hgb":HistGradientBoostingClassifier(max_iter=150,max_leaf_nodes=15,
                      learning_rate=.08,l2_regularization=2.,class_weight="balanced",
                      early_stopping=False,random_state=seed).fit(x,y),
       "extra":ExtraTreesClassifier(n_estimators=120,min_samples_leaf=10,max_features=.7,
                      class_weight="balanced",n_jobs=1,random_state=seed).fit(x,y),
       "dbscan_audit":{"sample_size":len(sample),"eps":eps,
                       "core_samples":len(db.components_),
                       "clusters":int(len(set(db.labels_)-{-1}))}}
    b["reference"]={k:np.sort(v) for k,v in raw_normal_scores(b,normal).items()}
    return b

def normal_threshold(s,y):
    v=np.sort(s[y==0])
    # Strict '>' decision; ties cannot increase empirical calibration FPR.
    return float(v[len(v)-1-int(math.floor(.05*len(v)))])

def supervised_threshold(s,y):
    order=np.argsort(s,kind="stable")
    a,b=s[order],y[order]
    vals,first,counts=np.unique(a,return_index=True,return_counts=True)
    end=first+counts-1
    tp=b.sum()-np.cumsum(b,dtype=np.int64)[end]
    fp=(b==0).sum()-np.cumsum(b==0,dtype=np.int64)[end]
    fpr=fp/(b==0).sum()
    f1=2*tp/np.maximum(1,tp+b.sum()+fp)
    good=np.flatnonzero(fpr<=.05)
    # Tie break: lower FPR then higher threshold; no test data.
    best=max(good,key=lambda i:(f1[i],-fpr[i],vals[i]))
    return float(vals[best])

def metrics(y,s,threshold):
    p=s>threshold
    tn,fp,fn,tp=map(int,confusion_matrix(y,p,labels=[0,1]).ravel())
    f1=2*tp/max(1,2*tp+fp+fn)
    fpr=fp/max(1,fp+tn)
    return {"tn":tn,"fp":fp,"fn":fn,"tp":tp,"f1":f1,"fpr":fpr,
            "precision":tp/max(1,tp+fp),"recall":tp/max(1,tp+fn),
            "average_precision":float(average_precision_score(y,s)),
            "threshold":float(threshold),"both_targets":bool(f1>=.85 and fpr<=.05)}

def save_model(path,bundle,thresholds,metadata):
    joblib.dump({"features":FEATURES,"bundle":bundle,"thresholds":thresholds,
                 "metadata":metadata},path,compress=3)
    return sha(path)

def experiment(name,source,target,tr,va,te,seed,out,rows):
    b=fit(source,tr,seed)
    vs=scores(b,source["x"][va])
    vy=source["y"][va]
    thresholds={k:(supervised_threshold(s,vy) if k.startswith("S_")
                   else normal_threshold(s,vy)) for k,s in vs.items()}
    model_meta={"experiment":name,"seed":seed,"train":describe(source,tr),
                 "calibration":describe(source,va),
                "test_start":utc_minute(target["times"][te[0]]),
                "test_end":utc_minute(target["times"][te[-1]]),
                "source_sha256":source["audit"]["sha256"],
                "dbscan":b["dbscan_audit"]}
    artifact=out/f"{name}_seed_{seed}.joblib"
    model_meta["artifact_sha256"]=save_model(artifact,b,thresholds,model_meta)
    # Model and thresholds frozen before evaluating historical test.
    ts=scores(b,target["x"][te])
    model_meta["test"]=describe(target,te)
    if np.min(np.bincount(target["y"][te], minlength=2))<10:
        raise ValueError("Insufficient both-class test windows")
    for k,s in vs.items():
        cal=metrics(vy,s,thresholds[k])
        test=metrics(target["y"][te],ts[k],thresholds[k])
        row={"experiment":name,"seed":seed,"model":k,
             "family":"supervised_weak_label" if k.startswith("S_") else "normal_only",
             "primary":k in (NORMAL_PRIMARY,SUPERVISED_PRIMARY),
             "calibration_f1":cal["f1"],"calibration_fpr":cal["fpr"],**test}
        rows.append(row)
    print(name,seed,[(r["model"],round(r["f1"],4),round(r["fpr"],4))
          for r in rows if r["experiment"]==name and r["seed"]==seed and r["primary"]],flush=True)
    return model_meta

def write_csv(path,rows):
    with open(path,"w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

def run(a):
    if len(set(a.seeds))!=len(a.seeds):
        raise ValueError("Duplicate model seeds")
    out=Path(a.out)
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Output not empty; use a new directory")
    (out/"manifest.json").write_text(json.dumps({"status":"STARTED_NOT_VERIFIED"}))
    data={k:read_cohort(Path(p)) for k,p in (("reference",a.reference),("replica",a.replica))}
    if data["reference"]["audit"]["sha256"]==data["replica"]["audit"]["sha256"]:
        raise ValueError("Same cohort file supplied twice")
    splits={k:partitions(d) for k,d in data.items()}
    rows=[]; model_meta=[]
    for seed in a.seeds:
        for k,d in data.items():
            tr,va,te=splits[k]
            model_meta.append(experiment(k+"_local",d,d,tr,va,te,seed,out,rows))
        if a.cross:
            for s,t in (("reference","replica"),("replica","reference")):
                te=splits[t][2]
                cutoff=data[t]["times"][te[0]]
                tr,va,_=partitions(data[s],cutoff=cutoff)
                assert data[s]["times"][va[-1]]<cutoff
                model_meta.append(experiment(s+"_to_"+t,data[s],data[t],tr,va,te,seed,out,rows))
    summary=[]
    for name,k in sorted(set((r["experiment"],r["model"]) for r in rows)):
        rr=[r for r in rows if r["experiment"]==name and r["model"]==k]
        f=np.array([r["f1"] for r in rr]);p=np.array([r["fpr"] for r in rr])
        summary.append({"experiment":name,"model":k,"family":rr[0]["family"],
                        "primary":rr[0]["primary"],"runs":len(rr),
                        "mean_f1":float(f.mean()),"std_f1":float(f.std(ddof=1)) if len(f)>1 else None,
                        "mean_fpr":float(p.mean()),"max_fpr":float(p.max()),
                        "mean_recall":float(np.mean([r["recall"] for r in rr])),
                        "mean_average_precision":float(np.mean([r["average_precision"] for r in rr])),
                        "both_targets_runs":sum(r["both_targets"] for r in rr)})
    write_csv(out/"metrics.csv",rows);write_csv(out/"summary.csv",summary)
    manifest={"status":"MEASURED_HISTORICAL_WEAK_LABELS","cohorts":{k:d["audit"] for k,d in data.items()},
              "features":FEATURES,"seeds":a.seeds,"cross":a.cross,"model_runs":model_meta,
              "versions":{"python":sys.version.split()[0],"numpy":np.__version__,
                          "sklearn":sklearn.__version__,"joblib":joblib.__version__},
              "source_sha256":sha(__file__),
              "primary_models":{"normal_only":NORMAL_PRIMARY,"supervised_weak_label":SUPERVISED_PRIMARY},
              "threshold_protocol":"normal-only: normal calibration, strict >, <=5% FPR; supervised: calibration F1 under <=5% FPR",
              "limitations":["Historical Y cohorts already inspected; not independent confirmation.",
                "Weak rule labels: unmatched does not establish benign ground truth.",
                "Same organization; cross-host transfer not cross-organization.",
                "Observed minutes only; one positive rule event makes a positive minute.",
                "Client ID is a host/IP/UA-derived pseudonym, not authenticated session.",
                "Canonical IDs detect repeated IDs, not raw log-rotation duplicates.",
                "No raw target/query/label/time identity feature. Path and client tokens only used to aggregate behavior.",
                "Causal past context may include earlier split observations; no future or label input.",
                "Same splits across seeds; model variability, not independent replications.",
                "Not original B2/V11, no latency/actual session/PrefixSpan; no product deployment.",
                "Supervised results separate from normal-only family; no test-driven winner selection."]}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print("V16_COMPLETE",out,flush=True)
    for r in summary:
        if r["primary"]:
            print(r["experiment"],r["model"],"mean_F1",round(r["mean_f1"],4),
                  "mean_FPR",round(r["mean_fpr"],4),"both",r["both_targets_runs"],"/",r["runs"],flush=True)

def selftest():
    # Verify mechanics, not external model efficacy.
    with tempfile.TemporaryDirectory() as tmp:
        root=Path(tmp)
        for j in (0,1):
            with (root/f"c{j}.csv").open("w",newline="",encoding="utf-8") as f:
                w=csv.writer(f);w.writerow(["event_id","timestamp","client_id","request_target","response_bytes","is_anomaly"])
                for m in range(300):
                    y=int(m%3==0)
                    for i in range(12 if y else 3+(m%4)):
                        w.writerow([f"{j}-{m}-{i}",datetime.fromtimestamp((1000000+m)*60+i%60,timezone.utc).isoformat(),
                                    "same" if y else f"client-{i}", "/repeated" if y else f"/page/{i}?private=x",100,y])
        a=argparse.Namespace(reference=root/"c0.csv",replica=root/"c1.csv",out=root/"out",seeds=[42],cross=True)
        run(a)
        result=json.loads((a.out/"manifest.json").read_text())
        assert result["status"]=="MEASURED_HISTORICAL_WEAK_LABELS"
        with (a.out/"metrics.csv").open() as f:
            rr=list(csv.DictReader(f))
        assert len(rr)==36
        assert all(float(r["calibration_fpr"])<=.05+1e-12 for r in rr)
        assert all(int(r["tn"])+int(r["fp"])+int(r["fn"])+int(r["tp"])==60 for r in rr)
        assert path_token("/a?x=1")==path_token("/a?x=2")
        assert "private=x" not in (a.out/"manifest.json").read_text()
    print("V16_SELFTEST_OK (synthetic mechanics only)")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path)
    p.add_argument("--replica",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--seeds",type=int,nargs="+",default=DEFAULT_SEEDS)
    p.add_argument("--cross",action="store_true",help="Frozen source-to-other-cohort tests with chronology guard")
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    with threadpool_limits(1):
        if a.selftest:selftest()
        else:
            if not all((a.reference,a.replica,a.out)):p.error("--reference --replica --out required")
            run(a)
