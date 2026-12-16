"""LogScope V17: causal persistent-client/route behavior and event-to-minute research.
Requires the existing LogScope_V16_Uyarlanabilir.py. No product/DB/model changes.
Inputs are local canonical CSVs with weak rule labels, not verified attack truth.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
import tempfile
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

import joblib
import numpy as np
import sklearn
from sklearn.cluster import DBSCAN, KMeans
from sklearn.ensemble import HistGradientBoostingClassifier, IsolationForest
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import RobustScaler
from threadpoolctl import threadpool_limits
import LogScope_V16_Uyarlanabilir as v16

HORIZONS = (5, 15, 30, 60)
HISTORY_NAMES = tuple(
    f"{kind}_{h}m_{stat}"
    for h in HORIZONS for kind in ("prior",) for stat in ("events", "active")
) + ("last_gap", "last_count", "consecutive_prior", "gap_cv", "gap_available")
GROUPS = ("client", "path", "pair")
EVENT_BEHAVIOR = (
    "minute_log_events", "second_log_events", "second_share",
) + tuple(f"{g}_{k}" for g in GROUPS for k in (
    "now_log_events", "now_share", *HISTORY_NAMES
))
EVENT_META = ("log_response_bytes", "response_bytes_missing",
              "log_path_length", "path_depth", "mean_segment_length",
              "path_digit_fraction", "path_punctuation_fraction",
              "path_has_extension")
EVENT_FEATURES = EVENT_BEHAVIOR + EVENT_META
MINUTE_FEATURES = v16.FEATURES + tuple(
    f"{stat}_{name}" for name in EVENT_FEATURES for stat in ("max", "mean")
)
B = len(EVENT_BEHAVIOR)
SEEDS = [42, 11, 23, 71, 97]
NORMAL_NAMES = ("N_robust", "N_IF", "N_KMeans", "N_DBSCAN")

def safe_path(t):
    if t.startswith(("http://", "https://")):
        try:
            return urlsplit(t).path or "/"
        except ValueError:
            pass
    return t.split("?", 1)[0].split("#", 1)[0] or "/"

def shape(path):
    p = path[:8192]
    n = max(1, len(p))
    parts = [x for x in p.split("/") if x]
    return [math.log1p(len(p)), float(len(parts)),
            sum(map(len, parts))/max(1, len(parts)),
            sum(c.isdigit() for c in p)/n,
            sum(not c.isalnum() and c not in "/_-" for c in p)/n,
            float(bool(parts and "." in parts[-1]))]

class History:
    def __init__(self):
        self.data = {}
        self.timeline = deque()

    def expire(self, t):
        while self.timeline and self.timeline[0][0] < t - 60:
            old_t, keys = self.timeline.popleft()
            for k in keys:
                q = self.data.get(k)
                if q is not None:
                    if q and q[0][0] == old_t:
                        q.popleft()
                    if not q:
                        del self.data[k]

    def prior(self, key, t):
        q = self.data.get(key, ())
        if not q:
            return [0.]*8 + [61., 0., 0., 0., 0.]
        out = []
        for h in HORIZONS:
            c = [n for when, n in reversed(q) if t-h <= when < t]
            out.extend((math.log1p(sum(c)), float(len(c))))
        when, n = q[-1]
        run = 0
        for past, _ in reversed(q):
            if past == t-1-run:
                run += 1
            else:
                break
        times = np.fromiter((p for p, _ in q), dtype=float)
        gaps = np.diff(times)
        has_gap = len(gaps) >= 2
        cv = float(gaps.std()/max(1e-9, gaps.mean())) if has_gap else 0.
        return out + [float(min(61, t-when)), math.log1p(n), float(run), cv, float(has_gap)]

    def group(self, keys, t):
        self.expire(t)
        u, inv, count = np.unique(keys, return_inverse=True, return_counts=True)
        a = np.array([[math.log1p(int(n)), float(n/len(keys)),
                       *self.prior(int(k), t)] for k,n in zip(u,count)], dtype=np.float32)
        # Query strictly earlier minutes; current minute is appended only after all queries.
        for k,n in zip(u,count):
            self.data.setdefault(int(k), deque()).append((t,int(n)))
        self.timeline.append((t, u.copy()))
        return a[inv]

def read_cohort(path):
    d = v16.read_cohort(path)
    n = d["audit"]["events"]
    mins = np.empty(n, dtype=np.int64)
    secs = np.empty(n, dtype=np.int8)
    clients = np.empty(n, dtype=np.int32)
    paths = np.empty(n, dtype=np.int32)
    pairs = np.empty(n, dtype=np.int32)
    labels = np.empty(n, dtype=np.int8)
    meta = np.empty((n, len(EVENT_META)), dtype=np.float32)
    cs, ps, pp = {}, {}, {}
    with Path(path).open(encoding="utf-8-sig", newline="") as f:
        for i,r in enumerate(csv.DictReader(f)):
            if i >= n:
                raise ValueError("Input changed")
            t = datetime.fromisoformat(r["timestamp"].replace("Z", "+00:00")).timestamp()
            m = math.floor(t/60)
            p = safe_path(r["request_target"])
            ct = v16.token(r["client_id"])
            pt = v16.token(p)
            c = cs.setdefault(ct, len(cs))
            k = ps.setdefault(pt, len(ps))
            pair = pp.setdefault((c,k), len(pp))
            bs = r["response_bytes"]
            missing = bs in ("", "-")
            if not missing and not bs.isdigit():
                raise ValueError(f"Invalid response_bytes at row {i+2}")
            meta[i] = [math.log1p(int(bs)) if not missing else 0.,
                       float(missing), *shape(p)]
            mins[i], secs[i], clients[i], paths[i], pairs[i], labels[i] = (
                m, int(t-m*60), c,k,pair,int(r["is_anomaly"]))
    if i+1 != n or v16.sha(path) != d["audit"]["sha256"]:
        raise ValueError("Input changed during second scan")
    del cs, ps, pp
    order = np.argsort(mins, kind="stable")
    mins, secs, clients, paths, pairs, labels, meta = (
        x[order] for x in (mins, secs, clients, paths, pairs, labels, meta))
    del order
    times, start, count = np.unique(mins, return_index=True, return_counts=True)
    end = start + count
    if not np.array_equal(times, d["times"]):
        raise ValueError("Minute alignment mismatch")
    if not np.array_equal(np.maximum.reduceat(labels, start), d["y"]):
        raise ValueError("Label alignment mismatch")
    if int(labels.sum()) != d["audit"]["positive_rule_events"]:
        raise ValueError("Event label alignment mismatch")
    xe = np.empty((n, len(EVENT_FEATURES)), dtype=np.float32)
    xm = np.empty((len(times), len(MINUTE_FEATURES)), dtype=np.float32)
    xm[:, :len(v16.FEATURES)] = d["x"]
    hs = [History() for _ in GROUPS]
    for j, t in enumerate(times):
        lo, hi = start[j], end[j]
        s = secs[lo:hi]
        sec_count = np.bincount(s, minlength=60)[s]
        core = np.column_stack((np.full(hi-lo, math.log1p(hi-lo)),
                                 np.log1p(sec_count), sec_count/(hi-lo)))
        feat = np.column_stack((core,
            *(h.group(arr[lo:hi], int(t)) for h, arr in zip(hs, (clients, paths, pairs))),
            meta[lo:hi]))
        xe[lo:hi] = feat
        xm[j, len(v16.FEATURES):] = np.column_stack(
            (feat.max(axis=0), feat.mean(axis=0))).ravel()
        if (j+1)%10000 == 0:
            print(path.name, "V17 windows", j+1, "/", len(times), flush=True)
    if not np.isfinite(xe).all() or not np.isfinite(xm).all():
        raise ValueError("Nonfinite features")
    d.update(x=xm, event_x=xe, event_y=labels, start=start, end=end)
    d["audit"]["response_bytes_missing_events"] = int(meta[:,1].sum())
    d["audit"]["event_features"] = len(EVENT_FEATURES)
    d["audit"]["minute_features"] = len(MINUTE_FEATURES)
    return d

def fit_normal(d, tr, seed):
    n = d["x"][tr][d["y"][tr]==0]
    scaler = RobustScaler(quantile_range=(10,90)).fit(n)
    z = np.clip(scaler.transform(n), -20,20)
    rng = np.random.default_rng(seed)
    sample = z[rng.choice(len(z), min(3000,len(z)), replace=False)]
    k = min(8, len(sample))
    nn = NearestNeighbors(n_neighbors=min(10,len(sample))).fit(sample)
    eps = max(float(np.quantile(nn.kneighbors(sample)[0][:,-1], .90)), 1e-6)
    db = DBSCAN(eps=eps,min_samples=min(10,len(sample)),n_jobs=1).fit(sample)
    if not len(db.components_):
        raise ValueError("No DBSCAN core samples")
    bundle = {"scaler": scaler,
              "iforest": IsolationForest(n_estimators=140,random_state=seed,n_jobs=1).fit(z),
              "kmeans": KMeans(n_clusters=k,n_init=10,random_state=seed).fit(z),
              "db_core_nn": NearestNeighbors(n_neighbors=1).fit(db.components_),
              "dbscan": {"sample":len(sample),"eps":eps,"core":len(db.components_)}}
    raw = v16.raw_normal_scores(bundle,n)
    bundle["reference"] = {k:np.sort(v) for k,v in raw.items()}
    return bundle

def normal_scores(b, x):
    raw = v16.raw_normal_scores(b,x)
    raw["N_hybrid"] = np.mean(np.column_stack([
        v16.ecdf(b["reference"][k],raw[k]) for k in NORMAL_NAMES]),axis=1)
    return raw

def event_slice(d, idx):
    if len(idx)==0 or not np.array_equal(idx,np.arange(idx[0],idx[-1]+1)):
        raise ValueError("Expected contiguous chronological minute slice")
    lo = int(d["start"][idx[0]])
    hi = int(d["end"][idx[-1]])
    return slice(lo,hi), d["start"][idx]-lo

def classifier(seed):
    return HistGradientBoostingClassifier(max_iter=100,max_leaf_nodes=23,
        max_bins=63,min_samples_leaf=30,learning_rate=.08,l2_regularization=2.,
        class_weight="balanced",early_stopping=False,random_state=seed)

def fit_supervised(d,tr,seed):
    sl,_ = event_slice(d,tr)
    ey = d["event_y"][sl]
    if np.min(np.bincount(ey,minlength=2)) < 10:
        raise ValueError("Insufficient event-level training labels")
    print("  fit minute classifier", flush=True)
    m = classifier(seed).fit(d["x"][tr],d["y"][tr])
    print("  fit behavior-only event classifier", flush=True)
    b = classifier(seed).fit(d["event_x"][sl,:B],ey)
    print("  fit behavior+metadata event classifier", flush=True)
    a = classifier(seed).fit(d["event_x"][sl],ey)
    return {"minute":m,"event_behavior":b,"event_all":a}

def supervised_scores(b,d,idx):
    sl,starts = event_slice(d,idx)
    m = b["minute"].predict_proba(d["x"][idx])[:,1]
    eb = b["event_behavior"].predict_proba(d["event_x"][sl,:B])[:,1]
    ea = b["event_all"].predict_proba(d["event_x"][sl])[:,1]
    pb = np.maximum.reduceat(eb,starts)
    pa = np.maximum.reduceat(ea,starts)
    return {"S_minute":m,"S_event_behavior":pb,"S_event_all":pa,
            "S_combined":(m+pa)/2}

def all_scores(b,d,idx):
    return {**normal_scores(b["normal"],d["x"][idx]),
            **supervised_scores(b["supervised"],d,idx)}

def experiment(name,src,tgt,tr,va,te,seed,out,rows):
    print(name, "seed",seed, flush=True)
    b = {"normal":fit_normal(src,tr,seed),
         "supervised":fit_supervised(src,tr,seed)}
    vs = all_scores(b,src,va)
    vy = src["y"][va]
    thresholds = {k:(v16.supervised_threshold(s,vy) if k.startswith("S_")
                     else v16.normal_threshold(s,vy)) for k,s in vs.items()}
    val = {k:v16.metrics(vy,s,thresholds[k]) for k,s in vs.items()}
    # Primary supervised choice is made only from calibration; no test labels.
    chosen = max((k for k in vs if k.startswith("S_")),
        key=lambda k:(val[k]["f1"],-val[k]["fpr"],k))
    meta = {"experiment":name,"seed":seed,"supervised_primary":chosen,
        "source_sha256":src["audit"]["sha256"],"target_sha256":tgt["audit"]["sha256"],
        "train":v16.describe(src,tr),"calibration":v16.describe(src,va),
        "test_start":v16.utc_minute(tgt["times"][te[0]]),
        "test_end":v16.utc_minute(tgt["times"][te[-1]])}
    artifact = out/f"{name}_seed_{seed}.joblib"
    joblib.dump({"model":b,"thresholds":thresholds,"metadata":meta,
        "event_features":EVENT_FEATURES,"minute_features":MINUTE_FEATURES},
        artifact,compress=3)
    meta["artifact_sha256"] = v16.sha(artifact)
    # No model/threshold changes after this point.
    ts = all_scores(b,tgt,te)
    yy = tgt["y"][te]
    if np.min(np.bincount(yy,minlength=2))<10:
        raise ValueError("Both test classes required")
    meta["test"]=v16.describe(tgt,te)
    for k,s in ts.items():
        r = {"experiment":name,"seed":seed,"model":k,
             "family":"supervised_weak_label" if k.startswith("S_") else "normal_only",
             "primary":k in ("N_hybrid",chosen),
             "calibration_f1":val[k]["f1"],"calibration_fpr":val[k]["fpr"],
             **v16.metrics(yy,s,thresholds[k])}
        rows.append(r)
        print(" ",k, "F1",round(r["f1"],4),"FPR",round(r["fpr"],4),
            "cal_F1",round(r["calibration_f1"],4),"primary",r["primary"],flush=True)
    return meta

def run(a):
    if len(set(a.seeds))!=len(a.seeds):
        raise ValueError("Duplicate seeds")
    if a.cross and not a.replica:
        raise ValueError("--cross requires --replica")
    out=Path(a.out)
    out.mkdir(parents=True,exist_ok=True)
    if any(out.iterdir()):
        raise ValueError("Output directory not empty; choose a new directory")
    (out/"manifest.json").write_text('{"status":"STARTED_NOT_VERIFIED"}')
    d={"reference":read_cohort(a.reference)}
    if a.replica:
        d["replica"]=read_cohort(a.replica)
        if d["reference"]["audit"]["sha256"]==d["replica"]["audit"]["sha256"]:
            raise ValueError("Identical cohorts")
    splits={k:v16.partitions(v) for k,v in d.items()}
    rows=[]; runs=[]
    for seed in a.seeds:
        for k,x in d.items():
            runs.append(experiment(k+"_local",x,x,*splits[k],seed,out,rows))
        if a.cross:
            for s,t in (("reference","replica"),("replica","reference")):
                te=splits[t][2]
                cutoff=d[t]["times"][te[0]]
                tr,va,_=v16.partitions(d[s],cutoff=cutoff)
                assert d[s]["times"][va[-1]]<cutoff
                runs.append(experiment(s+"_to_"+t,d[s],d[t],tr,va,te,seed,out,rows))
    v16.write_csv(out/"metrics.csv",rows)
    summary=[]
    for name in sorted(set(r["experiment"] for r in rows)):
        for group in ("normal_only","supervised_weak_label"):
            rr=[r for r in rows if r["experiment"]==name and r["family"]==group and r["primary"]]
            f=np.array([r["f1"] for r in rr]);p=np.array([r["fpr"] for r in rr])
            summary.append({"experiment":name,"family":group,"runs":len(rr),
                "mean_f1":float(f.mean()),"std_f1":float(f.std(ddof=1)) if len(f)>1 else None,
                "mean_fpr":float(p.mean()),"max_fpr":float(p.max()),
                "both_targets_runs":sum(r["both_targets"] for r in rr),
                "chosen_models":";".join(r["model"] for r in rr)})
    v16.write_csv(out/"primary_summary.csv",summary)
    manifest={"status":"MEASURED_HISTORICAL_WEAK_LABELS",
        "cohorts":{k:v["audit"] for k,v in d.items()},"seeds":a.seeds,
        "event_features":EVENT_FEATURES,"minute_features":MINUTE_FEATURES,
        "source_sha256":v16.sha(__file__),"v16_sha256":v16.sha(v16.__file__),
        "versions":{"python":sys.version.split()[0],"sklearn":sklearn.__version__,
                    "numpy":np.__version__,"joblib":joblib.__version__},
        "runs":runs,"threshold_protocol":"Strict >; normal-only 95% normal calibration; supervised best calibration F1 at FPR<=5%; primary selected on calibration only.",
        "limitations":["Previously inspected Y cohorts; exploratory, not independent confirmation.",
            "Weak YAML rule labels, unmatched is not verified benign.",
            "Observed minutes; max event label is minute target. Event models use weak event labels.",
            "No raw route/IP/UA/query text, exact rule fields, or future history in features. Path-shape and size can correlate with labeling rules; behavior-only event ablation included.",
            "Features available at minute close, not immediate request-time decisions.",
            "Client pseudonym, not verified session. Histories use only earlier observed minutes; gaps not fabricated.",
            "No verified latency or true session metadata; not original B2/V11.",
            "Cross-host tests within one organization, not cross-organization. Model seeds are not independent datasets.",
            "No deployment or automatic model replacement. Keep artifacts local."]}
    (out/"manifest.json").write_text(json.dumps(manifest,indent=2),encoding="utf-8")
    print("V17_COMPLETE",out,flush=True)
    for r in summary:
        print(r["experiment"],r["family"],r["chosen_models"],"F1",round(r["mean_f1"],4),
              "FPR",round(r["mean_fpr"],4),"both",r["both_targets_runs"],"/",r["runs"],flush=True)

def selftest():
    h=History()
    a=h.group(np.array([1,1,2]),100)
    assert a[0,2]==0
    b=h.group(np.array([1,1]),101)
    assert np.isclose(b[0,2],math.log1p(2)) and b[0,3]==1
    c=h.group(np.array([1]),162)
    assert c[0,2]==0
    assert safe_path("/a?secret=1")==safe_path("/a?secret=2")
    with tempfile.TemporaryDirectory() as tmp:
        p=Path(tmp)
        for j in (0,1):
            with (p/f"c{j}.csv").open("w",newline="",encoding="utf-8") as f:
                w=csv.writer(f)
                w.writerow(["event_id","timestamp","client_id","request_target","response_bytes","is_anomaly"])
                for m in range(300):
                    y=int(m%3==0)
                    for i in range(10 if y else 4):
                        w.writerow([f"{j}-{m}-{i}",datetime.fromtimestamp((1000000+m)*60+i,timezone.utc).isoformat(),
                            "persistent" if y else f"c-{m}-{i}","/a" if y else f"/b/{i}",
                            100 if y else 1000,y])
        d=read_cohort(p/"c0.csv")
        assert d["event_x"].shape[1]==len(EVENT_FEATURES)
        assert d["x"].shape[1]==len(MINUTE_FEATURES)
        # Label permutation cannot change feature extraction.
        with (p/"c0.csv").open(newline="",encoding="utf-8") as f:
            rr=list(csv.reader(f))
        with (p/"flip.csv").open("w",newline="",encoding="utf-8") as f:
            w=csv.writer(f);w.writerow(rr[0])
            for r in rr[1:]:
                r[-1]=str(1-int(r[-1]));w.writerow(r)
        other=read_cohort(p/"flip.csv")
        assert np.array_equal(d["event_x"],other["event_x"])
        assert np.array_equal(d["x"],other["x"])
        run(argparse.Namespace(reference=p/"c0.csv",replica=p/"c1.csv",out=p/"out",seeds=[42],cross=True))
        with (p/"out"/"metrics.csv").open() as f:
            metrics=list(csv.DictReader(f))
        assert len(metrics)==40
        assert all(float(r["calibration_fpr"])<=.05+1e-12 for r in metrics)
    print("V17_SELFTEST_OK (synthetic mechanics only)")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference",type=Path)
    p.add_argument("--replica",type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--seeds",type=int,nargs="+",default=[42])
    p.add_argument("--cross",action="store_true")
    p.add_argument("--selftest",action="store_true")
    a=p.parse_args()
    with threadpool_limits(1):
        if a.selftest:selftest()
        elif a.reference and a.out:run(a)
        else:p.error("--reference and --out required")
