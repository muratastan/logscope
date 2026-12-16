"""Regression tests for existing ingestion, frozen inference, tenancy and QA.

They do not claim to be the real 120k Django/Locust acceptance run.
"""
from __future__ import annotations

import json
import secrets
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from backend import fullstack
from backend.research_training import score_persisted_events


def _event(uid, at, route='/catalog/'):
    return {'event_uid': uid, 'occurred_at': at, 'http_method': 'GET',
            'route_template': route, 'status_code': 200, 'duration_ms': 95.0,
            'session_ref': None, 'schema_version': '1.0'}


def _register_new():
    client = TestClient(fullstack.app)
    suffix=secrets.token_hex(6)
    email=f'isolated_{suffix}@example.test'
    response=client.post('/api/register', json={'name':'Isolation Researcher',
        'email':email,'password':'ResearchPwd123!','workspace':'Research Isolation'})
    assert response.status_code==200, response.text
    return client


def _upload(client, name, rows):
    return client.post('/api/ingest', files={'file': (name,
        '\n'.join(json.dumps(row) for row in rows)+'\n','application/x-ndjson')})


def test_workspace_scoped_event_uid_and_repeat_upload():
    a=_register_new()
    b=_register_new()
    uid='same-raw-event-for-different-workspaces'
    event=_event(uid,'2026-10-27T15:00:00Z')
    one=_upload(a,'a.jsonl',[event]);two=_upload(b,'b.jsonl',[event])
    assert one.status_code==200 and one.json()['accepted']==1,one.text
    assert two.status_code==200 and two.json()['accepted']==1,two.text
    repeated=_upload(a,'repeat.jsonl',[event])
    assert repeated.status_code==200 and repeated.json()['accepted']==0
    assert repeated.json()['rejected']==1
    with fullstack.engine.connect() as conn:
        # Stored UID is opaque and does not expose original raw source UID.
        rows=conn.execute(select(fullstack.events.c.uid).where(fullstack.events.c.uid.like('%'+uid+'%'))).all()
        assert not rows
    assert a.get('/api/batches').json()['eventCount']==1
    assert b.get('/api/batches').json()['eventCount']==1


def test_import_after_upgrade_deduplicates_legacy_unhashed_uid():
    client=_register_new()
    user=client.get('/api/session').json()
    # Session returns public user only; query workspace id from membership for this
    # unique user, rather than altering the authentication response.
    with fullstack.engine.begin() as conn:
        wid=conn.execute(select(fullstack.memberships.c.workspace_id).where(
            fullstack.memberships.c.user_id==user['id'])).scalar_one()
        bid=conn.execute(insert(fullstack.batches).values(workspace_id=wid,filename='old.jsonl',
            accepted=1,rejected=0,created_at=fullstack.now())).inserted_primary_key[0]
        raw='old-plain-uid-'+secrets.token_hex(5)
        conn.execute(insert(fullstack.events).values(workspace_id=wid,batch_id=bid,
            uid=raw,occurred_at='2026-10-27T16:00:00Z',method='GET',route='/catalog/',
            status=200,duration_ms=5.,session_ref=None))
    again=_upload(client,'reimport.jsonl',[_event(raw,'2026-10-27T16:00:00Z')])
    assert again.status_code==200,again.text
    assert again.json()['accepted']==0 and again.json()['rejected']==1
    assert client.get('/api/batches').json()['eventCount']==1


def test_batch_scope_is_authorized_and_size_limit_fails_closed(monkeypatch):
    a=_register_new();b=_register_new()
    events=[_event('events-'+secrets.token_hex(8)+str(i),
              f'2026-10-27T16:{i:02d}:00Z') for i in range(6)]
    own=_upload(a,'batch-own.jsonl',events)
    other=_upload(b,'batch-other.jsonl',[events[0]])
    assert own.status_code==200 and own.json()['accepted']==6
    assert other.status_code==200 and other.json()['accepted']==1
    assert b.post(f"/api/ingested/analyze-trained?batch_id={own.json()['batch']}").status_code==404
    monkeypatch.setattr(fullstack,'FROZEN_EVENT_LIMIT',5)
    bad=a.post(f"/api/ingested/analyze-trained?batch_id={own.json()['batch']}")
    assert bad.status_code==413,bad.text
    assert 'sessizce' in bad.json()['detail']
    # Other workspace's independently imported data does not inherit this limit.
    good=b.post(f"/api/ingested/analyze-trained?batch_id={other.json()['batch']}")
    assert good.status_code==200,good.text
    assert good.json()['result']['data']['events']==1
    assert good.json()['result']['batch_filter_id']==other.json()['batch']


def test_frozen_scoring_does_not_drop_alerts_after_first_100():
    trained=fullstack.ROOT/'models'/'ana_veri_model'/'research_week6.joblib'
    assert trained.is_file()
    at=datetime(2026,10,29,17,0,tzinfo=timezone.utc)
    rows=[{'uid':f'one-event-{j}','occurred_at':(at+timedelta(minutes=j)).isoformat(),
           'method':'GET','route':'/admin/export/','status':200,
           'duration_ms':92.,'session_ref':None}
          for j in range(140)]
    result=score_persisted_events(rows,trained)
    assert result['windows_scored']==140
    assert result['total_alerts']==len(result['alarms'])
    assert result['total_alerts']>100
    assert result['alarms'][0]['uncommon_route_templates']==['/admin/export/']
    assert result['alarms'][0]['session_sequence_count']==0
    assert not result['alarms'][0]['m3_available']
    assert result['note'] and result['shift_warning']


def test_cross_minute_session_transitions_are_opt_in_and_do_not_cross_splits():
    from backend.research_training import build_windows
    from collections import defaultdict
    t=datetime(2026,10,28,14,0,tzinfo=timezone.utc)
    e1={'route':'/catalog/','duration_ms':80.,'status':200,'session_ref':'controlled-same-id'}
    e2={'route':'/admin/export/','duration_ms':90.,'status':200,'session_ref':'controlled-same-id'}
    buckets={t:[(t,e1)],t+timedelta(minutes=1):[(t+timedelta(minutes=1),e2)]}
    old,_,_=build_windows(buckets,common_routes={'/catalog/'},use_session_history=False)
    modern,_,_=build_windows(buckets,common_routes={'/catalog/'},use_session_history=True)
    assert old[1]['sequences']==[]
    assert modern[1]['sequences']==[('/catalog/','/admin/export/')]
    labels={t:{'split':'train','seed':11,'ground_truth':'normal','scenario_code':'normal_steady'},
            t+timedelta(minutes=1):{'split':'test','seed':97,'ground_truth':'anomaly','scenario_code':'anomaly_rare_route'}}
    isolated,_,_=build_windows(buckets,labels,common_routes={'/catalog/'},use_session_history=True)
    assert isolated[1]['sequences']==[]


def test_transition_novelty_learns_only_train_normal_route_pairs():
    from backend.research_training import _transition_reference,_transition_novelty
    train={'sequences':[('/','/catalog/'),('/catalog/','/items/{id}/')]}
    different={'sequences':[('/','/admin/export/')]}
    rows=[train,different]
    reference=_transition_reference(rows,[0])
    assert ('/','/admin/export/') not in reference
    scores=_transition_novelty(rows,reference)
    assert scores[0]==0
    assert scores[1]==1


def test_experimental_transition_candidate_has_separate_model_artifact(tmp_path):
    import joblib
    from scripts.week3_generate_dataset import make_offline_events
    from backend.research_training import train_and_report,predict_unlabeled
    sample=make_offline_events(minutes=160,target_per_minute=40,seed=79,
                               out_dir=tmp_path/'input')
    base_model=tmp_path/'baseline'/'research_week6.joblib'
    candidate_folder=tmp_path/'candidate'
    r=train_and_report(sample['data_file'],sample['labels_file'],tmp_path/'evaluation',
                       candidate_folder,seed=79,transition_candidate=True)
    assert r['model_variant']=='experimental_transition_novelty_v2'
    assert r['models']['transition_pairs_learned']>0
    model=joblib.load(candidate_folder/'research_week6.joblib')
    assert model['version']=='week6-v2'
    assert not base_model.exists()
    inference=predict_unlabeled(sample['data_file'],candidate_folder/'research_week6.joblib',
                                tmp_path/'candidate_scores.csv')
    assert inference['minutes_scored']==160


def test_candidate_requires_explicit_selection_and_keeps_reference_available():
    client=_register_new()
    at=datetime(2026,10,28,18,0,tzinfo=timezone.utc)
    items=[_event(f'candidate-{secrets.token_hex(6)}-{i}',
                  (at+timedelta(minutes=i,seconds=3)).isoformat(),'/admin/export/')
           for i in range(10)]
    imported=_upload(client,'comparison.jsonl',items)
    assert imported.status_code==200,imported.text
    bid=imported.json()['batch']
    reference=client.post(f'/api/ingested/analyze-trained?batch_id={bid}')
    assert reference.status_code==200,reference.text
    assert reference.json()['result']['model_origin']=='offline_main_5seed'
    experimental=client.post(f'/api/ingested/analyze-trained?batch_id={bid}&model_variant=route_candidate')
    assert experimental.status_code==200,experimental.text
    candidate=experimental.json()['result']
    assert candidate['model_origin']=='experimental_route_candidate_offline'
    assert candidate['model_variant']=='route_candidate'
    assert candidate['model_artifact_version']=='week6-v2'
    assert 'EXPERIMENTAL' in candidate['note']
    assert candidate['batch_filter_id']==bid
    assert client.post('/api/ingested/analyze-trained?model_variant=unknown').status_code==422


def test_changed_evidence_same_minute_creates_new_alarm_not_stale_id():
    client=_register_new()
    stamp='2026-10-27T19:00:00Z'
    one=_upload(client,'minute-a.jsonl',[_event('A-'+secrets.token_hex(8),stamp,'/admin/export/')])
    assert one.status_code==200 and one.json()['accepted']==1
    result_a=client.post('/api/ingested/analyze-trained?batch_id='+str(one.json()['batch']))
    assert result_a.status_code==200,result_a.text
    assert result_a.json()['new_alarms']==1
    other=_upload(client,'minute-b.jsonl',[_event('B-'+secrets.token_hex(8),stamp,'/admin/export/')])
    assert other.status_code==200 and other.json()['accepted']==1
    result_b=client.post('/api/ingested/analyze-trained?batch_id='+str(other.json()['batch']))
    assert result_b.status_code==200,result_b.text
    assert result_b.json()['new_alarms']==1
    again=client.post('/api/ingested/analyze-trained?batch_id='+str(other.json()['batch']))
    assert again.status_code==200
    assert again.json()['new_alarms']==0
    with fullstack.engine.connect() as conn:
        ws=client.get('/api/session').json()['id']
        workspace=conn.execute(select(fullstack.memberships.c.workspace_id).where(
            fullstack.memberships.c.user_id==ws)).scalar_one()
        saved=list(conn.execute(select(fullstack.alarms.c.id,fullstack.alarms.c.evidence).where(
            fullstack.alarms.c.workspace_id==workspace)).mappings())
    assert len(saved)==2
    assert saved[0]['id']!=saved[1]['id']
    assert json.loads(saved[0]['evidence'])['input_sha256']!=json.loads(saved[1]['evidence'])['input_sha256']


def test_experimental_model_comparison_api_requires_login_and_declares_limit():
    anonymous=TestClient(fullstack.app)
    assert anonymous.get('/api/research/route-candidate').status_code==401
    signed=_register_new()
    response=signed.get('/api/research/route-candidate')
    assert response.status_code==200,response.text
    body=response.json()
    assert body['ready'] is True
    assert body['independent_final_validation'] is False
    assert body['dataset_origin']=='offline_statistical_simulation'
    original=json.loads((fullstack.ROOT/'reports/ana_veri_model/model_comparison.json').read_text())
    alternative=json.loads((fullstack.ROOT/'reports/mevcut_asama_rota_adayi/model_comparison.json').read_text())
    assert body['reference']['b2_f1']==original['results_test_only']['B2']['f1']
    assert body['candidate']['b2_f1']==alternative['results_test_only']['B2']['f1']
    assert body['source_identity_verified'] is False
    assert 'bağımsız' in body['note'].lower() or 'bagimsiz' in body['note'].lower() or 'bağımsız' in body['note']
