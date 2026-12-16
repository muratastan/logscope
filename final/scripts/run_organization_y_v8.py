"""Organization Y HTTP adaptation, frozen X transfer. No fitting or Y threshold tuning."""
from __future__ import annotations
import argparse,csv,hashlib,json,re,zipfile
from collections import Counter,defaultdict,OrderedDict
from datetime import datetime,timezone
from functools import lru_cache
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
import joblib,yaml
from threadpoolctl import threadpool_limits
from run_f1_v7 import ROOT,FEATURES,representation,parser
from dataset_manager import Y_MD5,md5
ACCESS=re.compile(r'/(?:[^/]+\.access_log(?:\.\d{4}_\d{2}_\d{2}(?:\.\d+)?)?|access\.log)$')
NON_HTTP={'bruteforce_login_server_attempt','bruteforce_login_success','ssh_login_success','password_change','make_directory_1','change_permissions_1','change_ownership_1','make_files_1','make_directory_2','change_permissions_2','change_ownership_2','make_files_2','read_file','list_file','restart_service'}
def rules(z):
    raw=yaml.safe_load(z.read('organization-y/ground-truth/organization-y.yaml'))
    strict=[r for r in raw if r['sensitivity']=='strict']
    if len(strict)!=1 or strict[0]['id']!='bruteforce_login_web' or set(strict[0]['filter'])!={'%Mozilla/5.0','%/wp-login.php%','%POST%','%200%'}:raise ValueError('Unexpected strict rule')
    return [(r['id'],tuple(str(p).lower() for p in r['filter'])) for r in raw if r['sensitivity']=='moderate' and r['id'] not in NON_HTTP]
def label(mod,line,method,status,target,ua):
    low=line.lower();hits={rid for rid,parts in mod if all(p in low for p in parts)}
    if method.lower()=='post' and status=='200' and '/wp-login.php' in target.lower() and 'mozilla/5.0' in ua.lower():hits.add('bruteforce_login_web')
    return hits
@lru_cache(maxsize=65536)
def minute(s):return datetime.strptime(s,'%d/%b/%Y:%H:%M %z').astimezone(timezone.utc).isoformat(timespec='minutes')
def parse(line):
    m=parser.LOG.match(line)
    if not m:return None,'parse_failed'
    ip,ts,req,status,size,ref,ua=m.groups();p=req.split(' ')
    if len(p)<3 or not p[-1].startswith('HTTP/') or not 100<=int(status)<=599 or not p[0]:return None,'invalid_request'
    target=' '.join(p[1:-1]);
    if not target:return None,'invalid_request'
    try:k=minute(ts[:17]+ts[20:])
    except ValueError:return None,'invalid_timestamp'
    return (k,ip,ts,p[0],target,status,size,ua),None
def scope(n):return n.split('/')[3] if '/log/home/' in n else 'management_or_server'
def stats(tn,fp,fn,tp):
    tn,fp,fn,tp=map(int,(tn,fp,fn,tp));f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None;fpr=fp/(tn+fp) if tn+fp else None
    return dict(tn=tn,fp=fp,fn=fn,tp=tp,n=tn+fp+fn+tp,f1=f1,fpr=fpr,recall=tp/(tp+fn) if tp+fn else None,precision=tp/(tp+fp) if tp+fp else None,both_targets=bool(f1 is not None and fpr is not None and f1>=.8 and fpr<=.05))
def confusion(rows,th):
    c=[0]*4
    for n,y,s in rows.values():c[2*int(y>0)+int(s>th)]+=1
    return stats(*c)
W={}
def init(archive,model):
    lim=threadpool_limits(1);lim.__enter__();z=zipfile.ZipFile(archive);b=joblib.load(model)
    if b['features']!=FEATURES:raise ValueError('Frozen feature schema mismatch')
    W.update(z=z,b=b,mod=rules(z),cache=OrderedDict(),lim=lim)
def task(name):
    z,b,mod,cache=(W[k] for k in ('z','b','mod','cache'));model=b['model'];th=b['request_threshold'];counts=Counter();rc=Counter();rows=defaultdict(lambda:[0,0,0.]);rq=np.zeros(4,np.int64);batch=[]
    def flush():
        if not batch:return
        miss=dict.fromkeys((t,s) for _,_,t,s in batch if (t,s) not in cache)
        if miss:
            probs=model.predict_proba(np.stack([representation(t,s)[0] for t,s in miss]))[:,1];cache.update(zip(miss,map(float,probs)))
        for k,y,t,s in batch:
            v=cache[(t,s)];a=rows[k];a[0]+=1;a[1]+=y;a[2]=max(a[2],v);rq[2*y+int(v>th)]+=1
        batch.clear()
        while len(cache)>75000:cache.popitem(last=False)
    with z.open(name) as f:
        for raw in f:
            counts['raw_lines']+=1
            try:line=raw.decode('utf-8').rstrip('\r\n')
            except UnicodeDecodeError:counts['invalid_utf8']+=1;continue
            r,e=parse(line)
            if e:counts[e]+=1;continue
            k,ip,ts,m,t,code,s,ua=r;hit=label(mod,line,m,code,t,ua);y=int(bool(hit));rc.update(hit);counts['events']+=1;counts['positive_events']+=y;batch.append((k,y,t,s))
            if len(batch)>=8192:flush()
        flush()
    return name,dict(counts),dict(rc),dict(rows),rq.tolist()
def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,default=ROOT/'datasets'/'harici'/'organization-y.zip');p.add_argument('--model',type=Path,default=ROOT/'reports'/'hafta06_v7'/'reference'/'frozen_portable_hgb.joblib');p.add_argument('--out',type=Path,default=ROOT/'reports'/'hafta06_v8'/'transfer');p.add_argument('--workers',type=int,default=4);p.add_argument('--smallest-hosts',type=int,default=0,help='0=all access logs; otherwise select complete smallest virtual hosts by uncompressed bytes, without labels');a=p.parse_args()
    if md5(a.archive)!=Y_MD5:raise ValueError('Y checksum mismatch')
    with zipfile.ZipFile(a.archive) as z:members=[i for i in z.infolist() if not i.is_dir() and ACCESS.search(i.filename)];mod=rules(z)
    sizes=Counter()
    for i in members:
        if scope(i.filename)!='management_or_server':sizes[scope(i.filename)]+=i.file_size
    if a.smallest_hosts:
        selected={h for h,_ in sorted(sizes.items(),key=lambda v:(v[1],v[0]))[:a.smallest_hosts]};members=[i for i in members if scope(i.filename) in selected]
    b=joblib.load(a.model);th=b['minute_threshold'];a.out.mkdir(parents=True,exist_ok=True)
    total=Counter();rc=Counter();hostrows=defaultdict(dict);requests=defaultdict(lambda:np.zeros(4,np.int64));files=[]
    with ProcessPoolExecutor(max_workers=a.workers,initializer=init,initargs=(str(a.archive),str(a.model))) as ex:
        futures=[ex.submit(task,i.filename) for i in sorted(members,key=lambda i:-i.file_size)]
        for j,fut in enumerate(as_completed(futures),1):
            name,c,r,rows,rq=fut.result();h=scope(name);total.update(c);rc.update(r);requests[h]+=rq;files.append({'member':name,**c});dest=hostrows[h]
            for k,(n,y,s) in rows.items():
                prev=dest.setdefault(k,[0,0,0.]);prev[0]+=n;prev[1]+=y;prev[2]=max(prev[2],s)
            if j%10==0 or j==len(futures):print('files',j,'/',len(futures),'events',total['events'],'positive',total['positive_events'],flush=True)
    byhost={};allrows={};vrows={};vrq=np.zeros(4,np.int64);arq=np.zeros(4,np.int64)
    with (a.out/'host_minute_predictions.csv').open('w',newline='',encoding='utf-8') as f:
        wr=csv.writer(f);wr.writerow(['scope','minute_utc','events','rule_positive_events','label','risk','pred'])
        for h,rows in sorted(hostrows.items()):
            byhost[h]={'minutes':confusion(rows,th),'requests':stats(*requests[h])};arq+=requests[h]
            if h!='management_or_server':vrq+=requests[h]
            for k,(n,y,s) in sorted(rows.items()):
                wr.writerow([h,k,n,y,int(y>0),s,int(s>th)])
                for dest in [allrows]+([vrows] if h!='management_or_server' else []):
                    prev=dest.setdefault(k,[0,0,0.]);prev[0]+=n;prev[1]+=y;prev[2]=max(prev[2],s)
    def result(name,rows,rq):
        if not rows:return None
        with (a.out/f'{name}_minute_predictions.csv').open('w',newline='',encoding='utf-8') as f:
            wr=csv.writer(f);wr.writerow(['minute_utc','events','rule_positive_events','label','risk','pred'])
            for k,(n,y,s) in sorted(rows.items()):wr.writerow([k,n,y,int(y>0),s,int(s>th)])
        return {'minutes':confusion(rows,th),'requests':stats(*rq),'start':min(rows),'end':max(rows)}
    with a.archive.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
    with a.model.open('rb') as f:msha=hashlib.file_digest(f,'sha256').hexdigest()
    report={'archive_md5':Y_MD5,'archive_sha256':sha,'model_sha256':msha,'model':'X V7 frozen portable HGB (not B2)','thresholds':{'minute':th,'request':b['request_threshold']},'selected_members':len(members),'smallest_hosts':a.smallest_hosts,'selected_uncompressed_bytes':sum(i.file_size for i in members),'counts':dict(total),'label_counts_by_rule':dict(rc),'vhosts':result('vhosts',vrows,vrq),'all_access':result('all_access',allrows,arq),'by_host':byhost,'excluded_non_http_rules':sorted(NON_HTTP),'limitations':['Direct HTTP adaptation of source log2timeline rules: moderate raw-line literal matches, strict explicit HTTP fields; unmatched = rule-negative, not verified benign.','No Y fit or threshold tuning; frozen X HGB is supervised comparator, not B2.','Observed minutes only; management/server combined separately from virtual hosts. Invalid rows counted and excluded. No exact deduplication across log rotations.','No raw identifiers or request targets exported.']}
    (a.out/'report.json').write_text(json.dumps(report,indent=2),encoding='utf-8');(a.out/'file_counts.json').write_text(json.dumps(files,indent=2),encoding='utf-8');print(json.dumps({k:report[k] for k in ('counts','vhosts','all_access')},indent=2),flush=True)
if __name__=='__main__':main()
