from pathlib import Path
from datetime import datetime,timedelta,timezone
import csv,io,json,sys,tarfile,zipfile
import numpy as np
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
import run_f1_v7 as v7
import run_external_v7 as ext
import prepare_y_v7 as yprep

def test_threshold_and_causal_pool():
    score=np.r_[np.zeros(30),np.ones(2)];y=np.r_[np.zeros(30,dtype=int),np.ones(2,dtype=int)]
    th,m=v7.calibrate(score,np.arange(len(y)),y);assert th==0 and m['f1']==1 and m['fpr']==0
    ts=[datetime(2025,1,1,tzinfo=timezone.utc)+timedelta(minutes=i) for i in range(4)]
    assert np.array_equal(v7.past(np.array([9.,0.,1.,0.]),ts,[0,1,1,1],3),[9.,0.,1.,1.])

def test_structural_mask_and_valid_shape():
    a,s,l=v7.representation('/abc/123?q=hello','120');b,t,m=v7.representation('/xyz/456?q=world','120')
    assert len(a)==len(v7.FEATURES)==24 and np.isfinite(a).all();assert s==t;assert 'hello' not in l and '123' not in l

def simple_model():
    a=np.array([v7.representation('/a','10')[0]]*40+[v7.representation('/abc/12345?x=abc','5000')[0]]*40)
    return HistGradientBoostingClassifier(min_samples_leaf=2,max_iter=10,random_state=42).fit(a,np.r_[np.zeros(40),np.ones(40)])

def test_external_minutes_and_labels(tmp_path):
    p=tmp_path/'external.csv';cols=['event_id','timestamp','client_id','request_target','response_bytes','is_anomaly']
    rows=[['a','2025-01-01T00:00:10+00:00','p','/a','10','0'],['b','2025-01-01T00:01:01+00:00','p','/abc/12345?x=abc','5000','1']]
    with p.open('w',newline='') as f:w=csv.writer(f);w.writerow(cols);w.writerows(rows)
    data=v7.read_canonical(p,'synthetic fixture only');assert len(data[0])==2 and data[5].tolist()==[0,1]
    m,stats=ext.minute_eval(p,simple_model(),.5);assert m['records']==2 and m['tp']==1 and m['tn']==1
    with p.open('a',newline='') as f:csv.writer(f).writerow(rows[0])
    with pytest.raises(ValueError,match='duplicate'):ext.minute_eval(p,simple_model(),.5)

def test_biblio_frozen_synthetic_fixture(tmp_path):
    archive=tmp_path/'fixture.tar.gz'
    with tarfile.open(archive,'w:gz') as z:
        for day in range(1,7):
            for kind,label in [('cl',0),('att',1)]:
                text=f'[01-{day:02d}-A{label:06d}]\tGET\t'+('/a' if not label else '/abc/12345?x=abc')+'\tHTTP/1.1\t200\t'+('10' if not label else '5000')+'\n';b=text.encode();m=tarfile.TarInfo(f'{kind}/biblio-2017-01-{day:02d}.{kind}');m.size=len(b);z.addfile(m,io.BytesIO(b))
    r,d=ext.biblio_eval(archive,simple_model(),.5,0);assert r['tp']==6 and r['tn']==6 and d['days']==6

def test_y_reviewed_labels_required(tmp_path):
    zpath=tmp_path/'fixture.zip';member='log/access.log';a='192.0.2.1 - - [01/Jan/2025:00:00:01 +0000] "GET /a HTTP/1.1" 200 10';b='192.0.2.1 - - [01/Jan/2025:00:01:01 +0000] "GET /b HTTP/1.1" 404 20 "-" "test"'
    with zipfile.ZipFile(zpath,'w') as z:z.writestr(member,a+'\n'+b+'\n')
    selected=tmp_path/'members.json';selected.write_text(json.dumps([member]));lab=tmp_path/'labels.csv';out=tmp_path/'canonical.csv'
    lab.write_text('member,line,is_anomaly\n'+member+',1,0\n');
    with pytest.raises(ValueError,match='Missing reviewed label'):yprep.convert(zpath,selected,lab,out)
    assert not out.exists();lab.write_text('member,line,is_anomaly\n'+member+',1,0\n'+member+',2,1\n');yprep.convert(zpath,selected,lab,out);assert out.is_file()
