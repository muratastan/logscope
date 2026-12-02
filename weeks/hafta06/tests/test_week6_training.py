"""End-to-end research pipeline tests using small, explicitly OFFLINE data."""
from __future__ import annotations
from pathlib import Path
import csv
import json
import math
import pytest
from backend.event_contract import valid_event
from backend.research_training import load_events,build_windows,train_and_report,predict_unlabeled,fit
from scripts.week3_generate_dataset import make_offline_events


def test_strict_schema_rejects_nonfinite_and_unknown_version():
    base={'event_uid':'evt-good','occurred_at':'2026-10-28T11:01:01Z','http_method':'GET',
          'route_template':'/catalog/','status_code':200,'duration_ms':12.3,
          'session_ref':'synthetic_1','schema_version':'1.0'}
    assert valid_event(base)
    for broken in ({**base,'duration_ms':float('nan')},{**base,'duration_ms':float('inf')},
                   {**base,'schema_version':'unknown'}, {**base,'ip_address':'192.0.2.2'},
                   {**base,'session_ref':'john.doe@private.test'},
                   {**base,'occurred_at':'2026-10-28T11:01:01'}):
        assert valid_event(broken) is None


def test_jsonl_retraining_evaluates_held_out_only_and_frozen_inference(tmp_path):
    sample=make_offline_events(minutes=160,target_per_minute=40,seed=37,out_dir=tmp_path/'data')
    report_dir=tmp_path/'reports';model_dir=tmp_path/'models'
    report=train_and_report(sample['data_file'],sample['labels_file'],report_dir,model_dir,seed=37)
    assert report['dataset_origin']=='offline_statistical_simulation'
    assert report['data']['events']==sample['total_requests']
    assert report['data']['split_minutes']=={'train':96,'validation':32,'test':32}
    assert report['data']['normal_train_windows']>=15
    assert report['data']['normal_validation_windows']>=8
    assert set(report['results_test_only'])=={'B0','B1','B1+D','B1+S','B2'}
    for metrics in report['results_test_only'].values():
        assert sum(metrics[key] for key in ('tp','fp','tn','fn'))==32
        assert 0<=metrics['f1']<=1 and 0<=metrics['normal_fpr']<=1
        assert len(metrics['bootstrap_exploratory']['f1_95ci'])==2
    assert len(list(csv.DictReader((report_dir/'heldout_predictions.csv').open(encoding='utf-8'))))==32
    stored=report_dir/'model_comparison.json'
    assert json.loads(stored.read_text(encoding='utf-8'))['data']['cross_split_sessions']==0
    model=model_dir/'research_week6.joblib'
    assert model.is_file()
    pred=predict_unlabeled(sample['data_file'],model,tmp_path/'scored.csv')
    assert pred['input_events']==sample['total_requests']
    assert pred['minutes_scored']==160
    inferred=list(csv.DictReader((tmp_path/'scored.csv').open(encoding='utf-8')))
    assert len(inferred)==160
    assert not any(k in inferred[0] for k in ('ground_truth','scenario_code','seed'))


def test_cross_split_session_ids_are_rejected(tmp_path):
    sample=make_offline_events(120,35,seed=11,out_dir=tmp_path)
    jsonl=Path(sample['data_file'])
    lines=jsonl.read_text(encoding='utf-8').splitlines()
    first=json.loads(lines[0]);last=json.loads(lines[-1]);last['session_ref']=first['session_ref']
    lines[-1]=json.dumps(last)
    jsonl.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    with pytest.raises(ValueError,match='cross train/validation/test'):
        load_events(jsonl,sample['labels_file'])


def test_manifest_count_mismatch_rejected(tmp_path):
    sample=make_offline_events(120,35,seed=12,out_dir=tmp_path)
    labels=Path(sample['labels_file'])
    lines=labels.read_text(encoding='utf-8').splitlines()
    fields=lines[1].split(',');fields[5]=str(int(fields[5])+1);lines[1]=','.join(fields)
    labels.write_text('\n'.join(lines)+'\n',encoding='utf-8')
    with pytest.raises(ValueError,match='Manifest/event count mismatch'):
        load_events(sample['data_file'],labels)


def test_no_session_patterns_use_missing_data_policy(tmp_path):
    sample=make_offline_events(120,35,seed=13,out_dir=tmp_path)
    jsonl=Path(sample['data_file'])
    items=[]
    for line in jsonl.open(encoding='utf-8'):
        obj=json.loads(line);obj['session_ref']=None
        items.append(json.dumps(obj))
    jsonl.write_text('\n'.join(items)+'\n',encoding='utf-8')
    buckets,labels,_=load_events(jsonl,sample['labels_file'])
    rows,X,_=build_windows(buckets,labels)
    model,signals=fit(rows,X,random_seed=13)
    assert len(model['patterns'])==0
    assert not signals['m3_available'].any()
    assert (abs(signals['conditions']['B1+S']-signals['conditions']['B1'])<1e-9).all()
    assert math.isfinite(model['thresholds']['B2'])
