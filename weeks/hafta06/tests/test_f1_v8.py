import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_organization_y_v8 import parse,label,stats,confusion
from run_y_behavior_v8 import poolmax,fuse,two

def test_timestamp_timezone_and_parse():
    l='1.2.3.4 - - [26/Apr/2025:17:38:06 +0300] "GET / HTTP/2" 200 673 "-" "Example"'
    parsed,e=parse(l);assert e is None;assert parsed[0]=='2025-04-26T14:38+00:00';assert parsed[4]=='/'
    assert parse('invalid')[1]=='parse_failed'

def test_strict_label_requires_all_fields():
    assert 'bruteforce_login_web' in label([], '', 'POST','200','/wp-login.php','Mozilla/5.0')
    assert not label([], '', 'GET','200','/wp-login.php','Mozilla/5.0')
    assert not label([], '', 'POST','403','/wp-login.php','Mozilla/5.0')
    assert not label([], '', 'POST','200','/wp-login.php','Example')
    assert not label([], '', 'POST','200','/other','Mozilla/5.0')

def test_moderate_rule_all_substrings():
    assert label([('x',('one','two'))],'ONE two','GET','200','/','-')=={'x'}
    assert not label([('x',('one','two'))],'one','GET','200','/','-')

def test_metrics_and_minute_pool():
    assert stats(100,5,5,90)['both_targets']
    assert not stats(100,6,5,90)['both_targets']
    assert confusion({'m1':(3,0,.2),'m2':(1,1,.7)},.5)['f1']==1.
    assert np.allclose(poolmax(np.array([.2,.6,.4]),np.array([0,0,2]),3),[.6,0,.4])

def test_missing_sequence_is_renormalized():
    a=np.array([1.,1.]);b=np.array([2.,2.]);s=np.array([3.,np.nan]);assert np.allclose(fuse(a,b,s,(.4,.4,.2),'mean'),[1.8,1.5]);assert np.allclose(two(a,s,.5),[2.,1.])
