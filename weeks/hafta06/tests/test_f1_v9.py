import sys
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from run_f1_v9 import nearest

def test_nearest_normal_profile_distances():
    np.testing.assert_allclose(nearest(np.array([0.,1.,3.,4.,7.]),np.array([1.,3.,5.])),[1.,0.,0.,1.,2.])
