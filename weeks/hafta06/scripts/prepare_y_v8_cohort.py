"""Prepare a deterministic complete-vhost cohort for local Y replication.
The output contains raw request targets: local only, excluded from distribution.
No sampling based on label or model outcome. Uses the V8 weak rule adaptation.
"""
from __future__ import annotations
import argparse,csv,json,zipfile
from collections import Counter
from pathlib import Path
from datetime import datetime,timezone
from run_organization_y_v8 import ACCESS,scope,rules,label,parse,ROOT,Y_MD5,md5,parser

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,default=ROOT/'datasets'/'harici'/'organization-y.zip');p.add_argument('--out',type=Path,default=ROOT/'datasets'/'harici'/'organization-y-cohort-local.csv');p.add_argument('--hosts',type=int,default=4);p.add_argument('--skip-hosts',type=int,default=0);a=p.parse_args()
    if md5(a.archive)!=Y_MD5:raise ValueError('Y checksum mismatch')
    a.out.parent.mkdir(parents=True,exist_ok=True);counts=Counter();r_counts=Counter();minutes={}
    with zipfile.ZipFile(a.archive) as z:
        members=[i for i in z.infolist() if not i.is_dir() and ACCESS.search(i.filename) and scope(i.filename)!='management_or_server'];sizes=Counter()
        for i in members:sizes[scope(i.filename)]+=i.file_size
        if not 1<=a.hosts<=len(sizes) or not 0<=a.skip_hosts<=len(sizes)-a.hosts:raise ValueError('Invalid host range')
        selected={h for h,_ in sorted(sizes.items(),key=lambda v:(v[1],v[0]))[a.skip_hosts:a.skip_hosts+a.hosts]};mod=rules(z);temp=a.out.with_suffix('.part')
        with temp.open('w',encoding='utf-8',newline='') as f:
            wr=csv.writer(f);wr.writerow(['event_id','timestamp','client_id','request_target','response_bytes','is_anomaly'])
            for i in sorted(members,key=lambda i:i.filename):
                h=scope(i.filename)
                if h not in selected:continue
                with z.open(i.filename) as src:
                    for n,raw in enumerate(src,1):
                        counts['raw_lines']+=1
                        try:s=raw.decode('utf-8').rstrip('\r\n')
                        except UnicodeDecodeError:counts['invalid_utf8']+=1;continue
                        r,e=parse(s)
                        if e:counts[e]+=1;continue
                        k,ip,ts,m,t,code,size,ua=r;dt=datetime.strptime(ts,'%d/%b/%Y:%H:%M:%S %z').astimezone(timezone.utc);hits=label(mod,s,m,code,t,ua);y=int(bool(hits));r_counts.update(hits);counts['events']+=1;counts['positive_events']+=y;minutes[k]=max(minutes.get(k,0),y);wr.writerow([parser.digest(i.filename+'\0'+str(n)),dt.isoformat(),parser.digest(h+'\0'+ip+'\0'+ua),t,size,y])
        temp.replace(a.out)
    ks=sorted(minutes);n=len(ks);part={}
    for name,a0,b0 in [('train',0,int(.6*n)),('calibration',int(.6*n),int(.8*n)),('test',int(.8*n),n)]:
        part[name]={'minutes':b0-a0,'positive':sum(minutes[k] for k in ks[a0:b0]),'start':ks[a0],'end':ks[b0-1]}
    report={'archive_md5':Y_MD5,'selection':f'complete vhosts by ascending uncompressed bytes, ranks {a.skip_hosts+1} through {a.skip_hosts+a.hosts}, not labels or performance','hosts':sorted(selected),'counts':dict(counts),'label_counts_by_rule':dict(r_counts),'chronological_partitions':part,'limitations':'Weak rule labels; no authenticated sessions, clients pseudonymized by host+IP+UA. Raw local CSV contains URI; do not publish.'}
    a.out.with_suffix('.audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
