from __future__ import annotations
import argparse,csv,gzip,hashlib,json,re,subprocess,sys,zipfile
from collections import Counter,defaultdict
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit,unquote
import yaml
LOG=re.compile(r'^([^ ]+) \S+ \S+ \[([^\]]+)\] "((?:\\.|[^"\\])*)" (\d{3}) (\d+|-) "((?:\\.|[^"\\])*)" "((?:\\.|[^"\\])*)"\s*$')
ACCESS=re.compile(r'/web-access\.log(?:\.\d+(?:\.gz)?)?$')
def digest(v):return hashlib.sha256(v.encode('utf-8')).hexdigest()[:32]
def route_template(target):
    try:path=urlsplit(target).path or '/'
    except ValueError:path=target.split('?',1)[0].split('#',1)[0]
    path=unquote(path).lower();path=re.sub(r'(?<=/)(?:[0-9]+|[0-9a-f]{16,}|[0-9a-f]{8}-[0-9a-f-]{27,})(?=/|$)',':id',path)
    return '/'+digest(path)
def matches(rule,method,status,ua,line):
    # Source rules are for log2timeline. Adapt explicit field tests to Apache.
    for p in rule['filter']:
        low=str(p).lower()
        if low.startswith('code: '):ok=str(status)==low.split(': ',1)[1]
        elif low in ('%get%','%post%','%head%','get','post','head'):ok=method.lower()==low.strip('%')
        elif re.fullmatch(r'%\d{3}%',low):ok=str(status)==low.strip('%')
        elif low.startswith('%mozilla'):ok=low.strip('%') in ua.lower()
        else:ok=low in line
        if not ok:return False
    return True
def main():
    p=argparse.ArgumentParser();p.add_argument('--zip',default='organization-x.zip');p.add_argument('--out',default='gercek_sonuclar');p.add_argument('--prepare-only',action='store_true');a=p.parse_args()
    out=Path(a.out);out.mkdir(parents=True,exist_ok=True);prep=out/'hazir_veri';prep.mkdir(exist_ok=True)
    stats=Counter();files=Counter();labels=Counter();rows=[]
    with zipfile.ZipFile(a.zip) as z:
        members=[n for n in z.namelist() if ACCESS.search(n)];truth=[n for n in z.namelist() if n.endswith('/ground-truth/organization-x.yaml')]
        if not members or len(truth)!=1:raise ValueError('Expected Organization X Apache access logs and YAML')
        rules=yaml.safe_load(z.read(truth[0]));rules=[r for r in rules if r['id'] not in ('bruteforce_login_server_attempt','unkown_sync')]
        for n in sorted(members):
            blob=z.read(n);blob=gzip.decompress(blob) if n.endswith('.gz') else blob
            for i,line in enumerate(blob.decode('utf-8',errors='replace').splitlines(),1):
                stats['raw_lines']+=1;files[n]+=1;m=LOG.match(line)
                if not m:stats['parse_failed']+=1;continue
                ip,ts,req,status,size,ref,ua=m.groups();status=int(status);fields=req.split(' ');method=fields[0] if len(fields)>=2 else '';target=' '.join(fields[1:-1]) if len(fields)>=3 and fields[-1].startswith('HTTP/') else ' '.join(fields[1:])
                if not method or not target or not 100<=status<=599:stats['invalid_request']+=1;continue
                try:t=datetime.strptime(ts,'%d/%b/%Y:%H:%M:%S %z').astimezone(timezone.utc)
                except ValueError:stats['invalid_timestamp']+=1;continue
                hit=sorted({r['ground_truth_label'] for r in rules if matches(r,method,status,ua,line.lower())});labels.update(hit);stats['rule_positive_events']+=bool(hit)
                rows.append((t,n,i,digest(ip+'\0'+ua),route_template(target),status,method,int(bool(hit))))
    rows.sort(key=lambda r:(r[0],r[1],r[2]));sessions={};minute_labels=defaultdict(int);split_counts=Counter()
    with (prep/'events.csv').open('w',encoding='utf-8',newline='') as ef,(prep/'labels.csv').open('w',encoding='utf-8',newline='') as lf:
        ew=csv.writer(ef);lw=csv.writer(lf);ew.writerow(['event_id','timestamp','session_id','route','status','method','duration_ms']);lw.writerow(['event_id','is_anomaly'])
        for t,n,i,key,route,status,method,y in rows:
            last,start,sid=sessions.get(key,(None,None,None))
            if last is None or (t-last).total_seconds()>1800 or (t-start).total_seconds()>=1800: start=t;sid=digest(key+'\0'+t.isoformat())
            sessions[key]=(t,start,sid);uid=digest(n+'\0'+str(i));ew.writerow([uid,t.isoformat(),sid,route,status,method,'']);lw.writerow([uid,y]);minute=t.replace(second=0,microsecond=0);minute_labels[minute]=max(minute_labels[minute],y)
    mins=sorted(minute_labels);a60=int(.6*len(mins));b80=int(.8*len(mins))
    for i,t in enumerate(mins):split_counts[('train' if i<a60 else 'validation' if i<b80 else 'test')+'_'+str(minute_labels[t])]+=1
    with open(a.zip,'rb') as f:archive_hash=hashlib.file_digest(f,'sha256').hexdigest()
    audit={'archive_sha256':archive_hash,'access_log_files':len(members),'file_line_counts':dict(files),'raw_counts':dict(stats),'parsed_events':len(rows),'observed_minutes':len(mins),'start_utc':mins[0].isoformat(),'end_utc':mins[-1].isoformat(),'label_counts_by_rule':dict(labels),'minute_class_counts_before_session_exclusion':dict(split_counts),'caveats':['Weak rule-derived labels; unmatched events are presumed normal, not verified negatives.','Direct Apache adaptation of log2timeline rules, not an exact reproduction.','User-agent and raw payload not model features; HTTP status and route behavior may overlap label rules.','Sessions inferred from hashed IP + user-agent with 30-minute inactivity and maximum 30-minute duration; not authenticated sessions.','No measured request latency; omitted.','Only Apache web access logs; non-web rules excluded.','Hashing is pseudonymization, not guaranteed anonymity; do not publish prepared data without permission.']}
    (out/'veri_denetimi.json').write_text(json.dumps(audit,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:v for k,v in audit.items() if k not in ('file_line_counts','caveats')},indent=2),flush=True)
    if not a.prepare_only:subprocess.run([sys.executable,str(Path(__file__).with_name('hedef_deney.py')),'--mode','external','--events',str(prep/'events.csv'),'--labels',str(prep/'labels.csv'),'--out',str(out/'model')],check=True)
if __name__=='__main__':main()
