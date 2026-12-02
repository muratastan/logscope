"""API integration: Week 6 reports are read-only and require a session."""
from fastapi.testclient import TestClient
from backend.fullstack import app


def test_model_report_requires_auth_and_preserves_source_label():
    c=TestClient(app)
    assert c.get('/api/research/week6').status_code==401
    response=c.post('/api/login',json={'email':'demo@logscope.local','password':'Demo2026!'})
    assert response.status_code==200
    data=c.get('/api/research/week6').json()
    assert 'ready' in data
    if data['ready']:
        assert data['dataset_origin']=='offline_statistical_simulation'
        assert data['data']['events']>=120000
        assert set(data['results_test_only'])=={'B0','B1','B1+D','B1+S','B2'}
        assert data['report_kind'] in ('offline_main_5seed','offline_previous_1seed','local_locust_declared')
        assert 0 <= data['results_test_only']['B2']['f1'] <= 1
        assert data['report_kind']=='offline_main_5seed'
        assert 'anomaly_5xx' in data['scenario_breakdown_test_only']


def test_rolling_backtest_report_is_authenticated():
    c=TestClient(app)
    assert c.get('/api/research/rolling-backtest').status_code==401
    assert c.post('/api/login',json={'email':'demo@logscope.local','password':'Demo2026!'}).status_code==200
    response=c.get('/api/research/rolling-backtest')
    assert response.status_code==200
    result=response.json()
    if result['ready']:
        assert result['num_folds']==3
        assert result['heldout_seeds']==[42,71,97]
        assert set(result['summaries'])=={'B0','B1','B1+D','B1+S','B2'}
        assert result['primary_protocol_replaced'] is False
