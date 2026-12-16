from datetime import datetime,timezone
import numpy as np
from sklearn.cluster import KMeans,DBSCAN
from sklearn.neighbors import NearestNeighbors
from sklearn.preprocessing import RobustScaler
from backend.research_training import FEATURES
from backend.submission_evidence import profile_summary,alarm_evidence


def test_frozen_profile_and_safe_alarm_evidence():
    X=np.vstack([np.zeros((6,len(FEATURES))), np.ones((6,len(FEATURES)))])
    scaler=RobustScaler().fit(X); z=scaler.transform(X)
    km=KMeans(n_clusters=2,random_state=42,n_init=2).fit(z)
    db=DBSCAN(eps=.5,min_samples=3).fit(z)
    core=NearestNeighbors(n_neighbors=1).fit(z[db.core_sample_indices_])
    model=dict(version='week6-v2',random_seed=42,features=FEATURES,scaler=scaler,kmeans=km,dbscan=db,core_nn=core,
      train_normal_windows=12,dbscan_noise_ratio=0.,dbscan_no_core_fallback=False,thresholds={'B2':.7},
      patterns=[{'sequence':['/','/catalog/'],'support_count':3,'relative_support':.5},
                {'sequence':['/private/example'],'support_count':1,'relative_support':.1}],
      route_transition_reference={('/','/catalog/'):3},train_sequence_groups=6,common_routes=['/','/catalog/','/private/example'])
    summary=profile_summary(model)
    assert sum(c['windows'] for c in summary['kmeans'])==12
    assert sum(c['windows'] for c in summary['dbscan']['clusters'])==12
    assert len(summary['patterns'])==1 and '/private/example' not in summary['common_routes']
    row={'sequences':[('/', '/catalog/', '/search/')], 'minute':'2026-12-08T12:30:00Z'}
    ev={'route':'/catalog/','method':'GET','status':200,'duration_ms':15,'uid':'secret','session_ref':'secret'}
    bucket=[(datetime.now(timezone.utc),ev)]
    for available in [True,False]:
        signals={'m1':[.8],'m2':[.9],'m3':[.7 if available else float('nan')],'m3_available':[available]}
        evidence=alarm_evidence(model,row,X[0],signals,0,bucket)
        expected=(.3*.8+.5*.9+(.2*.7 if available else 0))/(1 if available else .8)
        assert abs(sum(v for v in evidence['weighted_contributions'].values() if v is not None)-expected)<1e-5
        assert evidence['pattern_evidence']['status']==('available' if available else 'no_data')
        assert evidence['pattern_evidence']['unseen_transitions']==[{'sequence':['/catalog/','/search/'],'count':1}]
        assert not {'uid','session_ref'} & set(evidence['safe_event_examples'][0])
        assert evidence['cluster_context']['dbscan_nearest_core_cluster'] is not None


def test_profile_requires_auth_and_accepted_model(monkeypatch):
    import os
    from fastapi.testclient import TestClient
    from backend.fullstack import app
    monkeypatch.setattr('backend.v11_registry.accepted_artifact',lambda root:None)
    with TestClient(app) as c:
        assert c.get('/api/research/v11/profile').status_code==401
        assert c.post('/api/login',json={'email':'demo@logscope.local','password':os.environ['LOGSCOPE_DEMO_PASSWORD']}).status_code==200
        assert c.get('/api/research/v11/profile').status_code==503
