from pathlib import Path
import sys
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'experiments'/'hafta06'))
from f1_v456 import shape,SHAPE,trailing
from f1_event_v6 import pool
from hedef_deney import calibrate

def test_shape_is_numeric_and_no_raw_identity():
    x=shape('/example/123?a=word','1234')
    assert len(x)==len(SHAPE) and np.isfinite(x).all()
    assert x[2]==2 and x[4]==1
    assert shape('/example','-')[-1]==1

def test_trailing_is_causal_and_never_crosses_split():
    rows=[{'minute':f'2025-01-01T00:0{i}:00+00:00','split':sp} for i,sp in enumerate(['train','train','validation','validation'])]
    assert np.array_equal(trailing(np.array([1.,9.,2.,3.]),rows,3),[1.,9.,2.,3.])
    assert np.array_equal(trailing(np.array([1.,9.,2.,0.]),rows,3),[1.,9.,2.,2.])

def test_pool_and_guardrail():
    assert np.array_equal(pool([.2,.9,.1],np.array([0,0,1]),2),[.9,.1])
    y=np.r_[np.zeros(100,dtype=int),np.ones(20,dtype=int)];s=np.r_[np.linspace(0,.9,100),np.linspace(.8,1,20)];t,m=calibrate(s,np.arange(len(y)),y)
    assert m['fpr']<=.05 and np.array_equal(s>t,s>float(t))
