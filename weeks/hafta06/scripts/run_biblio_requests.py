"""Optional Biblio-US17 request-grain baseline. Never equate with minute B2.
Streams official CLEAN (.cl) and ATTACK (.att) files, splits whole calendar days,
fits only train, calibrates quantized probability threshold on validation.
Real archive unavailable during authoring; documented-format fixture tested.
"""
from pathlib import Path
import argparse,tarfile,re,json,sys,math
import numpy as np
from sklearn.naive_bayes import GaussianNB
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'experiments'/'hafta06'))
from f1_v456 import shape,SHAPE
PAT=re.compile(r'(?:^|/)biblio-2017-(\d{2}-\d{2})\.(cl|att)$',re.I)
RID=re.compile(r'^\[\d{2}-\d{2}-[AS]\d+\]$')
BINS=10001

def inventory(path):
    days=set();members=set()
    with tarfile.open(path,'r|*') as tar:
        for m in tar:
            mat=PAT.search(m.name)
            if m.isfile() and mat:
                k=(mat[1],mat[2].lower())
                if k in members:raise ValueError('Duplicate day/class file: '+str(k))
                members.add(k);days.add(k[0])
    if len(days)<5 or len({b for a,b in members})!=2:raise ValueError('Expected documented .cl and .att files over at least five days')
    return sorted(days),members

def parse(line):
    fields=line.rstrip('\r\n').split('\t')
    if len(fields)!=6 or not RID.match(fields[0]):raise ValueError('Unexpected Biblio record format; inspect original README')
    size=fields[5].strip();target=fields[2]
    if not target or (size!='-' and not size.isdigit()):raise ValueError('Invalid request metadata')
    # Do not use exact request IDs, URI text, labels, status or method as features.
    return shape(target,size)

def batches(path,days,cap=0,batch=16384):
    days=set(days);xx=[];yy=[]
    with tarfile.open(path,'r|*') as tar:
        for m in tar:
            mat=PAT.search(m.name)
            if not m.isfile() or not mat or mat[1] not in days:continue
            f=tar.extractfile(m);n=0;label=int(mat[2].lower()=='att')
            for line in f:
                if not line.strip():continue
                if cap and n>=cap:break
                xx.append(parse(line.decode('utf-8',errors='strict')));yy.append(label);n+=1
                if len(xx)>=batch:yield np.asarray(xx,float),np.asarray(yy,int);xx=[];yy=[]
    if xx:yield np.asarray(xx,float),np.asarray(yy,int)

def hist(model,path,days,cap):
    h=np.zeros((2,BINS),dtype=np.int64)
    for x,y in batches(path,days,cap):
        s=np.floor(np.clip(model.predict_proba(x)[:,1],0,1)*(BINS-1)).astype(int)
        for k in (0,1):h[k]+=np.bincount(s[y==k],minlength=BINS)
    if not (h.sum(axis=1)>0).all():raise ValueError('Both classes required')
    return h

def metrics(h,t):
    tn=int(h[0,:t+1].sum());fp=int(h[0,t+1:].sum());fn=int(h[1,:t+1].sum());tp=int(h[1,t+1:].sum());return {'tn':tn,'fp':fp,'fn':fn,'tp':tp,'f1':2*tp/max(1,2*tp+fp+fn),'fpr':fp/(tn+fp),'recall':tp/(tp+fn),'precision':tp/max(1,tp+fp)}

def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,default=ROOT/'datasets'/'harici'/'Biblio-US17.tar.gz');p.add_argument('--out',type=Path,default=ROOT/'reports'/'hafta06_biblio'/'report.json');p.add_argument('--cap-per-file',type=int,default=0,help='0 = full CLEAN/ATTACK sets; >0 = first N records per day/class, diagnostic only');a=p.parse_args();assert a.cap_per_file>=0;days,mem=inventory(a.archive);k=int(.6*len(days));j=int(.8*len(days));train,val,test=days[:k],days[k:j],days[j:];model=GaussianNB(var_smoothing=1e-8);counts=np.zeros(2,dtype=np.int64)
    for x,y in batches(a.archive,train,a.cap_per_file):model.partial_fit(x,y,classes=np.array([0,1]));counts+=np.bincount(y,minlength=2)
    if not (counts>0).all():raise ValueError('Both training classes required')
    hv=hist(model,a.archive,val,a.cap_per_file);fp=np.cumsum(hv[0,::-1])[::-1]-hv[0];tp=np.cumsum(hv[1,::-1])[::-1]-hv[1];f1=2*tp/(hv[1].sum()+tp+fp);allowed=np.flatnonzero(fp/hv[0].sum()<=.05);t=max(allowed,key=lambda i:(f1[i],-fp[i],i));ht=hist(model,a.archive,test,a.cap_per_file)
    report={'source':'Biblio-US17 original CLEAN/ATTACK sets (source-provided labels)','evaluation_grain':'HTTP request, NOT LogScope minute B2','features':SHAPE,'model':'streaming GaussianNB comparator','cap_per_day_class_file':a.cap_per_file,'scope':'full .cl/.att records' if a.cap_per_file==0 else 'diagnostic first N records per day/class file','split_days':{'train':train,'validation':val,'test':test},'train_counts':counts.tolist(),'quantized_threshold':int(t),'validation':metrics(hv,t),'test':metrics(ht,t),'limitations':['No exact time/session fields; no PrefixSpan or minute metrics.','Source CLEAN/ATTACK selection is not all RAW traffic; source label quality/overlap is not independently verified.','Do not compare request F1 to minute F1 or publish derived records.']};a.out.parent.mkdir(parents=True,exist_ok=True);a.out.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
