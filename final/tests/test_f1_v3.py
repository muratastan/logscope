"""Focused checks for causal features and timestamp ties in V3."""
import sys
import unittest
from pathlib import Path
from datetime import datetime, timezone, timedelta
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'experiments'/'hafta06'))
from f1_v3 import build_features

class V3FeatureTests(unittest.TestCase):
    def fixture(self):
        start=datetime(2025,1,1,tzinfo=timezone.utc)
        g={};l={}
        for i,sp in enumerate(('train','validation','test')):
            t=start+timedelta(minutes=i)
            # Three events, two timestamp groups; tied routes must be one item.
            g[t]=[(t,str(i),'/a',200,None,'GET'),(t,str(i),'/b',200,None,'GET'),(t+timedelta(seconds=1),str(i),'/a',200,None,'GET')]
            l[t]={'split':sp,'label':0,'scenario':'fixture'}
        return g,l
    def test_equal_timestamps_do_not_invent_order(self):
        g,l=self.fixture();_,x,n,s=build_features(g,l)
        self.assertEqual([len(q[0]) for q in s],[2,2,2])
        for m in g:g[m][0],g[m][1]=g[m][1],g[m][0]
        _,xx,nn,ss=build_features(g,l)
        self.assertEqual(s,ss);self.assertEqual(n,nn);np.testing.assert_allclose(x,xx)
    def test_validation_test_labels_do_not_change_features(self):
        g,l=self.fixture();_,x,_,s=build_features(g,l)
        for r in l.values():
            if r['split']!='train':r['label']=1
        _,xx,_,ss=build_features(g,l)
        np.testing.assert_allclose(x,xx);self.assertEqual(s,ss)

if __name__=='__main__':unittest.main()
