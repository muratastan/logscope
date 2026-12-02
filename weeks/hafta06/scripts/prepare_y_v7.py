"""Strict conversion of reviewed, line-level external ground truth to canonical CSV.
Real Organization Y layout is NOT verified. Inspect before selecting files.
Never infer benign labels for missing ground truth; never execute archive content.
"""
from pathlib import Path
import argparse,csv,gzip,hashlib,json,re,zipfile
from datetime import datetime,timezone
from contextlib import contextmanager
from run_f1_v7 import ROOT,parser
from dataset_manager import Y_MD5,md5
COMMON=re.compile(r'^([^ ]+) \S+ \S+ \[([^\]]+)\] "((?:\\.|[^"\\])*)" (\d{3}) (\d+|-)\s*$')
@contextmanager
def lines(z,name):
    with z.open(name) as raw:
        if name.endswith('.gz'):
            with gzip.GzipFile(fileobj=raw) as data:yield data
        else:yield raw

def parse_line(line):
    m=parser.LOG.match(line)
    if m:ip,ts,req,status,size,ref,ua=m.groups()
    else:
        m=COMMON.match(line)
        if not m:raise ValueError('Not recognized Apache-style common or combined format')
        ip,ts,req,status,size=m.groups();ua=''
    ts=datetime.strptime(ts,'%d/%b/%Y:%H:%M:%S %z').astimezone(timezone.utc);parts=req.split(' ')
    if len(parts)<3 or not parts[-1].startswith('HTTP/') or not 100<=int(status)<=599:raise ValueError('Unrecognized HTTP request')
    target=' '.join(parts[1:-1]);
    if not target:raise ValueError('Empty target')
    return ts,parser.digest(ip+'\0'+ua),target,size

def inspect(archive,out):
    rows=[]
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist():
            if i.is_dir():continue
            row={'name':i.filename,'bytes':i.file_size}
            if re.search(r'access[^/]*log|access\.log|access_log',i.filename,re.I):
                ok=bad=0
                with lines(z,i.filename) as f:
                    for j,b in enumerate(f):
                        if j>=100:break
                        try:parse_line(b.decode('utf-8',errors='strict').rstrip('\r\n'));ok+=1
                        except (ValueError,UnicodeError):bad+=1
                row.update({'sample_recognized':ok,'sample_unrecognized':bad,'candidate_access_file':True})
            rows.append(row)
    report={'archive_md5':md5(archive),'members':rows,'warning':'Only schema sample; no labels or model result. Review actual source rules and selected log files before conversion.'};out.parent.mkdir(parents=True,exist_ok=True);out.write_text(json.dumps(report,indent=2));print(out)

def convert(archive,selected,labels,out):
    manifest=json.loads(selected.read_text(encoding='utf-8'))
    if not isinstance(manifest,list) or not manifest or len(set(manifest))!=len(manifest) or not all(isinstance(v,str) for v in manifest):raise ValueError('Member JSON must be nonempty unique string list')
    names=set(manifest);truth={}
    with labels.open(encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f)
        if not {'member','line','is_anomaly'}.issubset(rd.fieldnames or []):raise ValueError('Label manifest columns: member,line,is_anomaly')
        for r in rd:
            k=(r['member'],int(r['line']));label=r['is_anomaly']
            if k[0] not in names or k[1]<1 or k in truth or label not in ('0','1'):raise ValueError('Invalid or duplicate label key')
            truth[k]=label
    out.parent.mkdir(parents=True,exist_ok=True);temp=out.with_suffix('.part');count=pos=0
    try:
        with zipfile.ZipFile(archive) as z,temp.open('w',encoding='utf-8',newline='') as f:
            if not names.issubset(z.namelist()):raise ValueError('Selected member missing')
            wr=csv.writer(f);wr.writerow(['event_id','timestamp','client_id','request_target','response_bytes','is_anomaly'])
            for name in sorted(names):
                with lines(z,name) as src:
                    for j,b in enumerate(src,1):
                        k=(name,j)
                        if k not in truth:raise ValueError(f'Missing reviewed label for selected member line {j}')
                        ts,c,target,size=parse_line(b.decode('utf-8',errors='strict').rstrip('\r\n'));y=truth.pop(k);wr.writerow([parser.digest(name+'\0'+str(j)),ts.isoformat(),c,target,size,y]);count+=1;pos+=int(y)
            if truth:raise ValueError('Label manifest includes unseen rows')
        if not count or pos in (0,count):raise ValueError('Both classes required')
        temp.replace(out)
    except BaseException:
        temp.unlink(missing_ok=True);raise
    with out.open('rb') as f:digest=hashlib.file_digest(f,'sha256').hexdigest()
    print(json.dumps({'events':count,'positive':pos,'archive_md5':md5(archive),'canonical_sha256':digest,'warning':'Labels supplied by reviewed manifest; converter does not authenticate them.'},indent=2))

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=['inspect','convert']);p.add_argument('--archive',type=Path,default=ROOT/'datasets'/'harici'/'organization-y.zip');p.add_argument('--out',type=Path);p.add_argument('--selected-members',type=Path);p.add_argument('--labels',type=Path);a=p.parse_args()
    if md5(a.archive)!=Y_MD5:raise ValueError('Official Organization Y archive MD5 mismatch')
    if a.action=='inspect':inspect(a.archive,a.out or ROOT/'datasets'/'harici'/'organization-y-schema.json')
    else:
        if not a.selected_members or not a.labels:p.error('convert requires --selected-members and --labels from reviewed ground truth')
        convert(a.archive,a.selected_members,a.labels,a.out or ROOT/'datasets'/'harici'/'organization-y-canonical.csv')
if __name__=='__main__':main()
