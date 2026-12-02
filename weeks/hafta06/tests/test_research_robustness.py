"""Robustness and leakage-safety checks for held-out scenarios and time folds."""
from datetime import datetime,timedelta,timezone
import pytest
from backend.research_training import scenario_breakdown
from scripts.rolling_backtest import rolling_partitions


def test_scenario_breakdown_has_distinct_one_class_rates():
    predictions=[
        {'scenario_code':'normal_campaign','ground_truth':0,'B1_alert':1,'B2_alert':0,'m3_available':True},
        {'scenario_code':'normal_campaign','ground_truth':0,'B1_alert':0,'B2_alert':0,'m3_available':False},
        {'scenario_code':'anomaly_5xx','ground_truth':1,'B1_alert':1,'B2_alert':1,'m3_available':True},
        {'scenario_code':'anomaly_5xx','ground_truth':1,'B1_alert':0,'B2_alert':1,'m3_available':True},
    ]
    for row in predictions:
        for model in ('B0','B1+D','B1+S'):
            row[model+'_alert']=0
    details=scenario_breakdown(predictions)
    assert details['normal_campaign']['conditions']['B1']['false_alarm_rate']==.5
    assert details['anomaly_5xx']['conditions']['B2']['detection_rate']==1.0
    assert 'f1' not in details['anomaly_5xx']['conditions']['B2']
    predictions[0]['ground_truth']=1
    with pytest.raises(ValueError,match='conflict'):
        scenario_breakdown(predictions)


def test_expanding_seed_folds_do_not_use_future_data():
    start=datetime(2026,10,1,tzinfo=timezone.utc)
    labels={start+timedelta(minutes=15*i):{'seed':seed,'split':'train','ground_truth':'normal','scenario_code':'normal_steady','ambiguous':False}
            for i,seed in enumerate((11,23,42,71,97))}
    all_folds=list(rolling_partitions(labels))
    assert [fold[0] for fold in all_folds]==[42,71,97]
    assert [fold[2]['validation_seed'] for fold in all_folds]==[23,42,71]
    assert all_folds[0][1][start+timedelta(minutes=15*4)]['split']=='excluded'
    assert all_folds[2][2]['train_seeds']==[11,23,42]
