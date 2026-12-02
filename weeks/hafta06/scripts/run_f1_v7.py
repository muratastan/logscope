"""Chronological development diagnostics; excludes old X final 20%.
Weak-label request learners and normal-only B2 kept separate.
"""
from __future__ import annotations
import argparse,csv,gzip,json,math,re,sys,zipfile
from collections import Counter,defaultdict,deque
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,unquote
import numpy as np
import pandas as pd
from sklearn.cluster import KMeans,DBSCAN
from sklearn.ensemble import HistGradientBoostingClassifier,IsolationForest
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.linear_model import SGDClassifier
from sklearn.neighbors import NearestNeighbors
from threadpoolctl import threadpool_limits
import joblib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'experiments'/'hafta06'))
import gercek_veri as parser
import hedef_deney as old
from f1_v456 import shape,SHAPE
from f1_v3 import seq_score
SEED=42

def category(s):
    return ''.join('a' if c.isalpha() else 'd' if c.isdigit() else c if c in '/.?&=_-:%+' else 'x' for c in s)

def representation(target,size):
    try:u=urlsplit(target);path=u.path or '/';query=u.query
    except ValueError:path,_,query=target.partition('?')
    p,q=category(path),category(query);seg=[x for x in path.split('/') if x];n=max(1,len(target));decoded=unquote(target)
    extra=[math.log1p(len(target)),math.log1p(len(set(seg))),math.log1p(sum(c in '.-_' for c in path)),math.log1p(sum(a!=b for a,b in zip(p,p[1:]))),math.log1p(sum(a!=b for a,b in zip(q,q[1:]))),math.log1p(len(target)-min(len(target),len(decoded))),sum(c.isupper() for c in target)/n,math.log1p(max((len(m.group()) for m in re.finditer(r'(.)\1*',p)),default=0)),float(path.endswith('/'))]
    return np.array(shape(target,str(size))+extra,float),p[:2048]+'?'+q[:1024],re.sub(r'[0-9]+','0',path.lower())[:2048]+'?'+q[:1024]

FEATURES=SHAPE+['target_len','unique_segments','punct_path','path_transitions','query_transitions','decoding_length_delta','uppercase_ratio','max_shape_run','trailing_slash']

def read_x(archive):
    rows=[];counts=Counter();all_minutes=set()
    with zipfile.ZipFile(archive) as z:
        paths=[n for n in z.namelist() if n.endswith('/ground-truth/organization-x.yaml')];members=[n for n in z.namelist() if parser.ACCESS.search(n)]
        if len(paths)!=1 or not members:raise ValueError('Expected exact Organization X layout')
        rules=[r for r in parser.yaml.safe_load(z.read(paths[0])) if r['id'] not in ('bruteforce_login_server_attempt','unkown_sync')]
        for name in sorted(members):
            blob=z.read(name);blob=gzip.decompress(blob) if name.endswith('.gz') else blob
            for i,line in enumerate(blob.decode('utf-8',errors='replace').splitlines(),1):
                counts['raw_lines']+=1;m=parser.LOG.match(line)
                if not m:counts['parse_failed']+=1;continue
                ip,ts,req,status,size,ref,ua=m.groups();status=int(status);f=req.split(' ');method=f[0] if len(f)>=2 else '';target=' '.join(f[1:-1]) if len(f)>=3 and f[-1].startswith('HTTP/') else ' '.join(f[1:])
                if not method or not target or not 100<=status<=599:counts['invalid_request']+=1;continue
                try:t=datetime.strptime(ts,'%d/%b/%Y:%H:%M:%S %z').astimezone(timezone.utc)
                except ValueError:counts['invalid_timestamp']+=1;continue
                all_minutes.add(old.minute(t));rows.append((t,name,i,parser.digest(ip+'\0'+ua),target,size,method,status,ua,line.lower()))
    minutes=sorted(all_minutes);nall=len(minutes);cut=minutes[int(.8*nall)];rows=[r for r in rows if r[0]<cut];rows.sort(key=lambda r:r[:3]);mdev=minutes[:int(.8*nall)];index={m:i for i,m in enumerate(mdev)}
    xx=[];st=[];lt=[];y=[];mi=[];clients=[];routes=[];times=[]
    for t,name,i,key,target,size,method,status,ua,line in rows:
        label=int(any(parser.matches(r,method,status,ua,line) for r in rules));v,s,l=representation(target,size)
        xx.append(v);st.append(s);lt.append(l);y.append(label);mi.append(index[old.minute(t)]);clients.append(key);routes.append(parser.route_template(target));times.append(t)
    mi=np.asarray(mi);y=np.asarray(y);ym=np.zeros(len(mdev),int);np.maximum.at(ym,mi,y)
    audit={'archive_sha256':old.sha(archive),'raw_counts':dict(counts),'observed_minutes':nall,'development_minutes':len(mdev),'development_events':len(y),'original_test_start_utc':cut.isoformat(),'original_test_labels_evaluated':False,'weak_labels':'same Apache adaptation as previous X experiment; rule-derived, not independent','source_access_logs':len(members),'minute_class_counts':np.bincount(ym,minlength=2).tolist()}
    return np.asarray(xx),st,lt,y,mi,ym,mdev,clients,routes,times,audit

def read_canonical(path,provenance):
    # Only explicit externally supplied event labels are accepted; no inferred ground truth.
    records=[];seen=set()
    with open(path,encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f);required={'event_id','timestamp','client_id','request_target','response_bytes','is_anomaly'}
        if not required.issubset(rd.fieldnames or []):raise ValueError('Required canonical columns: '+str(sorted(required)))
        for row in rd:
            uid=row['event_id'];label=row['is_anomaly'];size=row['response_bytes'];target=row['request_target'];client=row['client_id']
            if not uid or uid in seen or label not in ('0','1') or not target or not client or (size!='-' and not size.isdigit()):raise ValueError('Invalid or duplicate canonical event; require verified labels and metadata')
            seen.add(uid);records.append((old.stamp(row['timestamp']),uid,parser.digest(client),target,size,int(label)))
    if not records:raise ValueError('Empty source')
    records.sort(key=lambda r:r[:2]);minutes=sorted({old.minute(r[0]) for r in records});index={m:i for i,m in enumerate(minutes)};xx=[];st=[];lt=[];y=[];mi=[];clients=[];routes=[];times=[]
    for t,uid,key,target,size,label in records:
        v,a,b=representation(target,size);xx.append(v);st.append(a);lt.append(b);y.append(label);mi.append(index[old.minute(t)]);clients.append(key);routes.append(parser.route_template(target));times.append(t)
    mi=np.asarray(mi);y=np.asarray(y);ym=np.zeros(len(minutes),int);np.maximum.at(ym,mi,y)
    audit={'archive_sha256':old.sha(path),'source_provenance':provenance,'observed_minutes':len(minutes),'events':len(records),'minute_class_counts':np.bincount(ym,minlength=2).tolist(),'warning':'Source identity, independence and labels must be independently verified. A new hash does not prove a new source.'}
    return np.asarray(xx),st,lt,y,mi,ym,minutes,clients,routes,times,audit

def pool(scores,idx,n):
    a=np.full(n,-np.inf);np.maximum.at(a,idx,scores)
    if not np.isfinite(a).all():raise ValueError('Missing minute')
    return a

def calibrate(score,indices,y,limit=.05):
    v=score[indices];z=y[indices];neg=np.sort(v[z==0]);pos=np.sort(v[z==1]);cand=np.r_[np.nextafter(v.min(),-np.inf),np.unique(v)]
    if len(neg)<20 or not len(pos):raise ValueError('Both classes required for calibration')
    fp=len(neg)-np.searchsorted(neg,cand,side='right');tp=len(pos)-np.searchsorted(pos,cand,side='right');f1=2*tp/(len(pos)+tp+fp);valid=np.flatnonzero(fp/len(neg)<=limit);j=max(valid,key=lambda j:(f1[j],-fp[j],cand[j]));return float(cand[j]),old.metrics(z,v>cand[j],v)

def past(s,minutes,phase,w):
    out=np.empty_like(s);q=deque()
    for i,t in enumerate(minutes):
        if i and phase[i]!=phase[i-1]:q.clear()
        while q and (t-minutes[q[0]]).total_seconds()>=60*w:q.popleft()
        q.append(i);out[i]=max(s[j] for j in q)
    return out

def rare_score(matrix,normal):
    freq=np.asarray((matrix[normal]>0).sum(axis=0)).ravel();cost=-np.log((freq+1)/(len(normal)+1));return np.asarray(matrix@cost).ravel()/np.maximum(1e-8,np.asarray(matrix.sum(axis=1)).ravel())

def normal_tail(s,normal):
    ref=s[normal];ref=ref[np.isfinite(ref)];med,q=np.quantile(ref,[.5,.99]);return np.log1p(np.maximum(0,(s-med)/max(q-med,np.std(ref)*.1,1e-8)))

def behavioral(mi,clients,routes,times,phase,normal_mask,n):
    by=defaultdict(list);ref=Counter(r for i,r in enumerate(routes) if normal_mask[mi[i]])
    for i,m in enumerate(mi):by[m].append(i)
    history={};seqs=[];features=[]
    for m in range(n):
        items=by[m];r=[routes[i] for i in items];c=defaultdict(list)
        for i in items:c[clients[i]].append(i)
        features.append([math.log1p(len(items)),math.log1p(len(set(r))),math.log1p(max(map(len,c.values()))),math.log1p(max(len({routes[i] for i in ix}) for ix in c.values())),math.log1p(sum(ref[p]==0 for p in r)),math.log1p(sum(ref[p]<10 for p in r)),sum(ref[p]==0 for p in r)/len(r)])
        sequences=[]
        for k,ix in c.items():
            hist=history.setdefault((int(phase[m]),k),deque());t=times[ix[-1]]
            while hist and (t-times[hist[0]]).total_seconds()>300:hist.popleft()
            hist.extend(ix);bytime=defaultdict(set)
            for i in hist:bytime[times[i]].add(routes[i])
            tok=tuple(str(min(4,len(ps)))+':'+','.join(map(str,sorted({min(4,int(math.log10(ref[p]+1))) for p in ps}))) for _,ps in sorted(bytime.items()))[-32:]
            if len(tok)>=2:sequences.append(tok)
        seqs.append(sequences)
    return np.asarray(features),seqs

def density(z,normal):
    km=KMeans(n_clusters=4,n_init=5,random_state=SEED).fit(z[normal]);kd=np.min(np.linalg.norm(z[:,None]-km.cluster_centers_[None,:],axis=2),axis=1)
    sample=z[normal];sample=sample[np.linspace(0,len(sample)-1,min(2500,len(sample)),dtype=int)]
    nr=NearestNeighbors(n_neighbors=5).fit(sample).kneighbors(sample)[0][:,-1];db=DBSCAN(eps=max(1e-6,float(np.quantile(nr,.8))),min_samples=5).fit(sample)
    if not len(db.core_sample_indices_):raise ValueError('No DBSCAN core samples')
    dd=NearestNeighbors(n_neighbors=1).fit(sample[db.core_sample_indices_]).kneighbors(z)[0][:,0]
    return .5*normal_tail(kd,normal)+.5*normal_tail(dd,normal)

def run(archive,out,canonical=False,provenance=None):
    out.mkdir(parents=True,exist_ok=True);x,st,lt,y,mi,ym,minutes,clients,routes,times,audit=read_canonical(archive,provenance) if canonical else read_x(archive);n=len(minutes);nall=audit['observed_minutes'];print('V7 events',len(x),'minutes',n,flush=True)
    vector=HashingVectorizer(analyzer='char',ngram_range=(2,5),n_features=2**17,alternate_sign=False,norm='l2',lowercase=False)
    hs=vector.transform(st);hl=vector.transform(lt);del st,lt
    metrics=[];pred=[];trials=[];audits=[]
    for fold,(a,b,c) in enumerate(((.60,.80,1.0),) if canonical else ((.40,.50,.60),(.60,.70,.80)),1):
        t0,t1,t2=int(a*nall),int(b*nall),int(c*nall);tr=np.arange(t0);val=np.arange(t0,t1);ev=np.arange(t1,t2);normal=tr[ym[tr]==0];normal_mask=np.isin(np.arange(n),normal);itr=np.flatnonzero(mi<t0);inormal=np.flatnonzero(normal_mask[mi]);phase=np.digitize(np.arange(n),[t0,t1,t2]);print('fold',fold,'train',t0,'calibration',len(val),'evaluation',len(ev),flush=True)
        novelty=rare_score(hs,inormal);minute_nov=pool(novelty,mi,n);bf,seqs=behavioral(mi,clients,routes,times,phase,normal_mask,n);sr,patterns=seq_score(seqs,normal);ss=np.nan_to_num(normal_tail(sr,normal),nan=0.)
        groups={'traffic':bf,'traffic_shape':np.c_[bf,minute_nov,pool(x[:,0],mi,n),pool(x[:,1],mi,n),pool(x[:,3],mi,n),pool(x[:,7],mi,n)]};opts=defaultdict(list)
        b0=np.abs(bf[:,0]-np.median(bf[normal,0]))/max(.1,1.4826*np.median(np.abs(bf[normal,0]-np.median(bf[normal,0]))));opts['B0_volume']=[('original',b0)];opts['N_shape_novelty']=[('normal_structural_ngram',minute_nov)]
        for gn,arr in groups.items():
            med=np.median(arr[normal],axis=0);den=np.maximum(np.quantile(np.abs(arr[normal]-med),.95,axis=0),.05);z=(arr-med)/den;ds=density(z,normal)
            for ms in (128,512):
                iso=normal_tail(-IsolationForest(n_estimators=100,max_samples=ms,random_state=SEED,n_jobs=1).fit(z[normal]).score_samples(z),normal);base=f'{gn}:{ms}';opts['B1_V7'].append((base,iso))
                for wi,wd,ws in ((.6,.3,.1),(.4,.4,.2),(.2,.6,.2)):
                    opts['B1+D_V7'].append((base+str(wi),wi*iso+(1-wi)*ds));opts['B1+S_V7'].append((base+str(wi),wi*iso+(1-wi)*ss));opts['B2_V7'].append((base+str((wi,wd,ws)),wi*iso+wd*ds+ws*ss));opts['B2_V7'].append((base+'max'+str((wi,wd,ws)),np.maximum.reduce([wi*iso,wd*ds,ws*ss])))
        clf=HistGradientBoostingClassifier(max_iter=160,max_leaf_nodes=31,learning_rate=.08,l2_regularization=2,early_stopping=False,random_state=SEED).fit(x[itr],y[itr]);hp=clf.predict_proba(x)[:,1]
        struct=SGDClassifier(loss='log_loss',alpha=1e-5,max_iter=30,tol=1e-4,class_weight='balanced',random_state=SEED).fit(hs[itr],y[itr]);sp=struct.predict_proba(hs)[:,1]
        lex=SGDClassifier(loss='log_loss',alpha=1e-5,max_iter=30,tol=1e-4,class_weight='balanced',random_state=SEED).fit(hl[itr],y[itr]);lp=lex.predict_proba(hl)[:,1]
        hp_m=pool(hp,mi,n);sp_m=pool(sp,mi,n);lp_m=pool(lp,mi,n)
        for model,score in [('L_portable_shape',hp_m),('L_structural_ngram',sp_m),('L_masked_path_ngram',lp_m)]:
            for w in (1,3,5):opts[model].append((f'trailing{w}',past(score,minutes,phase,w)))
        for w in (.25,.5,.75):
            for kind,q in [('structural',sp_m),('masked_path',lp_m)]:
                for k in (1,3):opts['L_fusion_'+kind].append((f'HGBweight{w}:trailing{k}',past(w*hp_m+(1-w)*q,minutes,phase,k)))
        for model,candidates in opts.items():
            best=None
            for desc,s in candidates:
                th,vm=calibrate(s,val,ym);trials.append({'fold':fold,'model':model,'config':desc,'threshold':th,**vm});key=(vm['f1'],-vm['fpr'],desc)
                if best is None or key>best[0]:best=(key,desc,s,th,vm)
            _,desc,s,th,vm=best;pr=s[ev]>th;em=old.metrics(ym[ev],pr,s[ev]);metrics.append({'fold':fold,'seed':SEED,'model':model,'config':desc,'threshold':th,'calibration_f1':vm['f1'],'calibration_fpr':vm['fpr'],**em,'both_targets':em['f1']>=.8 and em['fpr']<=.05});pred.extend({'fold':fold,'model':model,'minute':minutes[i].isoformat(),'label':int(ym[i]),'pred':int(p),'score':float(sc)} for i,p,sc in zip(ev,pr,s[ev]));print('fold',fold,model,'cal',round(vm['f1'],4),'diag',round(em['f1'],4),'fpr',round(em['fpr'],4),flush=True)
        audits.append({'fold':fold,'ranges':{'train':[minutes[0].isoformat(),minutes[t0-1].isoformat()],'calibration':[minutes[t0].isoformat(),minutes[t1-1].isoformat()],'diagnostic':[minutes[t1].isoformat(),minutes[t2-1].isoformat()]},'positive_minutes':{k:int(ym[ii].sum()) for k,ii in [('train',tr),('calibration',val),('diagnostic',ev)]},'patterns':patterns,'sequence_coverage':float(np.isfinite(sr[ev]).mean())})
        if fold==2 and not canonical:
            eth,erm=calibrate(hp,np.flatnonzero((mi>=t0)&(mi<t1)),y);mth,mrm=calibrate(hp_m,val,ym)
            joblib.dump({'model':clf,'features':FEATURES,'request_threshold':eth,'minute_threshold':mth,'source_sha256':audit['archive_sha256'],'training_end':minutes[t0-1].isoformat(),'calibration_end':minutes[t1-1].isoformat(),'scope':'X-only frozen HGB, request shape; no B2'},out/'frozen_portable_hgb.joblib')
            (out/'frozen_thresholds.json').write_text(json.dumps({'request_threshold':eth,'minute_threshold':mth,'request_calibration':erm,'minute_calibration':mrm,'note':'Frozen for new-source evaluation; no Y or Biblio tuning.'},indent=2))
        pd.DataFrame(metrics).to_csv(out/'metrics.csv',index=False);pd.DataFrame(pred).to_csv(out/'predictions.csv',index=False);pd.DataFrame(trials).to_csv(out/'calibration_trials.csv',index=False)
    df=pd.DataFrame(metrics);summary=df.groupby('model').agg(mean_f1=('f1','mean'),mean_fpr=('fpr','mean'),mean_recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),folds=('fold','count'),both_targets=('both_targets','sum'));summary.to_csv(out/'summary.csv');audit.update({'folds':audits,'feature_names':FEATURES,'seed':SEED,'limitations':['External chronological evaluation conditional on verified input provenance and labels.' if canonical else 'Both diagnostics are within previously used X development data; not new independent holdouts.','Calibration selects candidate and threshold separately in each fold. Original X final 20% not evaluated.','Normal branch uses weak normal-minute labels, inferred client histories split-isolated; shared client identities across periods are not features.','L models are weak-label supervised comparators; masked path model may learn source-rule correlations; not original B2.','No exact source rule strings, method, status, raw user-agent or identifier features.']});(out/'audit.json').write_text(json.dumps(audit,indent=2));print(summary.to_string(),flush=True)

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,default=ROOT/'datasets'/'harici'/'organization-x.zip');p.add_argument('--out',type=Path,default=None);p.add_argument('--canonical',type=Path,help='Reviewed externally labeled CSV, independent chronological 60/20/20 replication');p.add_argument('--provenance');a=p.parse_args()
    if a.canonical and not a.provenance:p.error('--canonical requires --provenance')
    out=a.out or ROOT/'reports'/'hafta06_v7'/('external_replication' if a.canonical else 'reproduction')
    with threadpool_limits(1):run(a.canonical or a.archive,out,bool(a.canonical),a.provenance)
if __name__=='__main__':main()
