"""Model robustness tests: equivalent event representations must score equally.

No training is performed, no F1 is claimed, and no held-out labels are read.
"""
from __future__ import annotations
from copy import deepcopy
from datetime import datetime,timedelta,timezone

from backend import fullstack as fs
from backend.research_training import explain_feature_deviations,score_persisted_events
import joblib
import numpy as np

MODEL=fs.ROOT/'models/ana_veri_model/research_week6.joblib'


def dataset():
    origin=datetime(2026,10,28,17,0,tzinfo=timezone.utc)
    items=[]
    for minute in range(4):
        for j in range(8):
            at=origin+timedelta(minutes=minute,seconds=5*j)
            items.append({'uid':f'unit-{minute}-{j}','occurred_at':at.isoformat(),
                          'method':'GET','route':['/catalog/','/search/','/items/{id}/'][j%3],
                          'status':200,'duration_ms':56.0+j*3,
                          'session_ref':f'synthetic-{minute}-{j%2}'})
    return items


def observed(records):
    report=score_persisted_events(records,MODEL)
    return report['score_distribution'],report['total_alerts']


def test_record_shuffle_and_uid_pseudonym_preserve_anomaly_scores():
    baseline=dataset()
    shuffled=list(reversed(baseline))
    renamed=deepcopy(baseline)
    for j,row in enumerate(renamed):
        row['uid']=f'new-id-{j}'
        row['session_ref']='renamed-'+row['session_ref']
    assert observed(baseline)==observed(shuffled)==observed(renamed)


def test_equivalent_timezone_rendering_preserves_scores():
    records=dataset()
    alternative=deepcopy(records)
    offset=timezone(timedelta(hours=3))
    for row in alternative:
        row['occurred_at']=datetime.fromisoformat(row['occurred_at']).astimezone(offset).isoformat()
    assert observed(records)==observed(alternative)


def test_feature_deviation_explanations_are_finite_and_not_probabilities():
    model=joblib.load(MODEL)  # trusted local training artifact
    x=np.asarray(model['scaler'].center_,dtype=float).copy()
    x[0]+=3.0
    explanations=explain_feature_deviations(model,x)
    assert len(explanations)==3
    assert explanations[0]['feature']=='log_request_count'
    assert explanations[0]['distance_in_robust_scale_units']>=0
    assert explanations[0]['observed']>explanations[0]['normal_train_reference']
    assert all(np.isfinite(v['distance_in_robust_scale_units']) for v in explanations)


def test_compose_mounts_frozen_models_read_only():
    docker=(fs.ROOT/'docker-compose.yml').read_text(encoding='utf-8')
    assert './models:/app/models:ro' in docker
