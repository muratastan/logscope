"""Frozen X-to-external HGB comparator. No fitting, threshold selection or B2 claim.
Y input must have verified event labels from a reviewed adapter.
Biblio input uses source-provided CLEAN/ATTACK file classes, request grain only.
"""
from __future__ import annotations
import argparse,csv,hashlib,json,tarfile
from collections import Counter,defaultdict
from pathlib import Path
import joblib,numpy as np
from threadpoolctl import threadpool_limits
from run_f1_v7 import ROOT,FEATURES,representation,old
from run_biblio_requests import PAT,RID,inventory

def filehash(p):
    with open(p,'rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def get_features(target,size):
    if not target or (str(size)!='-' and not str(size).isdigit()):raise ValueError('Invalid target/size')
    return representation(target,size)[0]

def metrics(c):
    tn,fp,fn,tp=[int(c[k]) for k in ('tn','fp','fn','tp')];n=tn+fp+fn+tp
    if not tn+fp or not tp+fn:raise ValueError('Both ground-truth classes required')
    return {'tn':tn,'fp':fp,'fn':fn,'tp':tp,'records':n,'f1':2*tp/max(1,2*tp+fp+fn),'fpr':fp/(tn+fp),'recall':tp/(tp+fn),'precision':tp/max(1,tp+fp),'both_targets':2*tp/max(1,2*tp+fp+fn)>=.8 and fp/(tn+fp)<=.05}

def add(c,y,p):
    c['tn']+=int(np.sum((y==0)&(~p)));c['fp']+=int(np.sum((y==0)&p));c['fn']+=int(np.sum((y==1)&(~p)));c['tp']+=int(np.sum((y==1)&p))

def minute_eval(path,model,th):
    # Require externally supplied labels, never inferred from model or scores.
    grouped={};counts=Counter();xx=[];keys=[];ys=[];seen=set()
    def flush():
        if not xx:return
        risk=model.predict_proba(np.asarray(xx))[:,1]
        for k,y,s in zip(keys,ys,risk):
            prev=grouped.get(k,(0,0.));grouped[k]=(max(prev[0],y),max(prev[1],float(s)))
        xx.clear();keys.clear();ys.clear()
    with open(path,encoding='utf-8-sig',newline='') as f:
        rd=csv.DictReader(f);required={'event_id','timestamp','request_target','response_bytes','is_anomaly'}
        if not required.issubset(rd.fieldnames or []):raise ValueError('Required columns: '+str(sorted(required)))
        for row in rd:
            if row['is_anomaly'] not in ('0','1'):raise ValueError('Labels must be 0/1')
            uid=row['event_id']
            if not uid or uid in seen:raise ValueError('Missing or duplicate event ID')
            seen.add(uid)
            key=old.minute(old.stamp(row['timestamp']));xx.append(get_features(row['request_target'],row['response_bytes']));ys.append(int(row['is_anomaly']));keys.append(key);counts['events']+=1
            if len(xx)>=16384:flush()
        flush()
    if not grouped:raise ValueError('Empty input')
    yy=np.array([v[0] for v in grouped.values()]);pp=np.array([v[1] for v in grouped.values()])>th;c=Counter();add(c,yy,pp);return metrics(c),{'events':counts['events'],'minutes':len(grouped),'start':min(grouped).isoformat(),'end':max(grouped).isoformat()}

def biblio_eval(path,model,th,cap):
    days,members=inventory(path);c=Counter();xx=[];yy=[];file_counts=Counter();by_day=defaultdict(Counter)
    def flush(day):
        if xx:
            p=model.predict_proba(np.asarray(xx))[:,1]>th;y=np.asarray(yy);add(c,y,p);add(by_day[day],y,p);xx.clear();yy.clear()
    with tarfile.open(path,'r|*') as tar:
        for m in tar:
            mat=PAT.search(m.name)
            if not m.isfile() or not mat:continue
            day,kind=mat[1],mat[2].lower();label=int(kind=='att');n=0
            for line in tar.extractfile(m):
                if not line.strip():continue
                if cap and n>=cap:break
                fields=line.decode('utf-8',errors='strict').rstrip('\r\n').split('\t')
                if len(fields)!=6 or not RID.match(fields[0]):raise ValueError('Unexpected Biblio format; inspect original README')
                if fields[0][1:6]!=day:raise ValueError('RID date differs from filename')
                xx.append(get_features(fields[2],fields[5].strip()));yy.append(label);n+=1
                if len(xx)>=16384:flush(day)
            flush(day);file_counts[kind]+=n
    return metrics(c),{'days':len(days),'start_day':days[0],'end_day':days[-1],'source_counts':dict(file_counts),'cap_per_day_class_file':cap,'per_day_confusion':{k:dict(v) for k,v in sorted(by_day.items())}}

def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['minute','biblio'],required=True);p.add_argument('--input',type=Path,required=True);p.add_argument('--model',type=Path,default=ROOT/'reports'/'hafta06_v7'/'reference'/'frozen_portable_hgb.joblib');p.add_argument('--out',type=Path,required=True);p.add_argument('--provenance',required=True,help='Dataset citation and verified label provenance');p.add_argument('--cap-per-file',type=int,default=0);a=p.parse_args()
    if a.cap_per_file<0 or (a.mode=='minute' and a.cap_per_file):raise ValueError('Invalid cap')
    if not a.input.is_file():raise FileNotFoundError('External data not available: '+str(a.input))
    if not a.model.is_file():raise FileNotFoundError('Run scripts/run_f1_v7.py first')
    # Load only the local, trusted model generated by this project. Pickles from arbitrary sources are unsafe.
    bundle=joblib.load(a.model)
    if bundle['features']!=FEATURES:raise ValueError('Frozen model feature schema mismatch')
    source_hash=filehash(a.input)
    if source_hash==bundle['source_sha256']:raise ValueError('Original X archive cannot be external validation')
    with threadpool_limits(1):
        if a.mode=='minute':th=bundle['minute_threshold'];r,stats=minute_eval(a.input,bundle['model'],th)
        else:th=bundle['request_threshold'];r,stats=biblio_eval(a.input,bundle['model'],th,a.cap_per_file)
    report={'mode':a.mode,'provenance_user_supplied':a.provenance,'source_sha256':source_hash,'model_sha256':filehash(a.model),'model':'frozen X HGB comparator, NOT original B2','trained_on_source_sha256':bundle['source_sha256'],'threshold':th,'threshold_selection':'X calibration only; no external fitting or tuning','evaluation':r,'data':stats,'limitations':['External label validity and origin must be verified independently. Hash difference alone does not establish independence.','Minute mode uses any positive request as positive minute; Biblio mode is request-level CLEAN/ATTACK subset, not minute B2.','No exact timestamps or sessions in Biblio; cap > 0 is diagnostic only.','A high score cannot establish independent B2 success.']}
    a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
