"""Safety, schema and protocol tests for main/offline and external dataset tools."""
from pathlib import Path
import json
import numpy as np
import pytest
from scripts.build_main_dataset import generate
from scripts.compare_external_datasets import request_features,_raw_http_requests,_biblio_requests,compare_one
from scripts.verify_main_dataset import audit

ROOT=Path(__file__).resolve().parents[1]
MAIN=ROOT/'datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'
LABELS=ROOT/'datasets/ana/logscope_ana_dakika_etiketleri.csv'


def test_main_offline_volume_and_all_seeds(tmp_path):
    # Git tracks source scripts, not necessarily the 30 MB generated JSONL.
    # CI remains valid even when large data artifacts are absent.
    if MAIN.is_file() and LABELS.is_file():
        events, labels = MAIN, LABELS
    else:
        generate(tmp_path, windows=1200, rate=105)
        events = tmp_path/'logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'
        labels = tmp_path/'logscope_ana_dakika_etiketleri.csv'
    report=audit(events,labels)
    assert report['passed_offline_schema_and_volume']
    assert report['simulated_events']>=120000
    assert report['simulated_minute_windows']==1200
    assert report['split_minute_counts']=={'train':720,'validation':240,'test':240}
    assert len(report['seeds'])==5
    assert len(report['scenario_minute_counts'])==8
    assert report['passed_real_django_locust_requirement'] is False


def test_cannot_undercut_declared_dataset_minimum(tmp_path):
    with pytest.raises(ValueError):
        generate(tmp_path,windows=240)
    with pytest.raises(ValueError):
        generate(tmp_path,windows=1200,min_events=90000)


def test_external_features_never_read_query_payload():
    a=request_features('GET','https://example.org/private/path?token=SECRETONE&card=1234')
    b=request_features('GET','https://example.org/private/path?token=ANOTHERSECRET&card=9999')
    np.testing.assert_array_equal(a,b)
    assert len(a)==9


def test_original_csic_http_request_count_not_headers(tmp_path):
    path=tmp_path/'normalTrafficTraining.txt'
    path.write_text('GET http://localhost:8080/tienda1/normal.jsp?x=1 HTTP/1.1\nCookie: secret\n\n'
                    'POST /tienda1/cart.jsp HTTP/1.1\nContent-Length: 11\n\nhello=world\n')
    xs=list(_raw_http_requests(path))
    assert len(xs)==2
    assert xs[0][1]==1 and xs[1][0]==1


def test_biblio_format_parser(tmp_path):
    folder=tmp_path/'ATTACK';folder.mkdir()
    (folder/'one.raw').write_text('[02-18-A001234] GET /2003/padron.html HTTP/1.1" 200 11800\n'
                                   '[02-18-A001235] POST /s/abc HTTP/1.1" 400 1024\n')
    xs=list(_biblio_requests(folder))
    assert len(xs)==2
    assert xs[0][1]==1 and xs[1][0]==1


def test_unified_request_level_comparison_needs_all_partitions():
    with pytest.raises(ValueError):
        compare_one({'train_normal':[], 'validation_normal':[], 'test_normal':[], 'test_anomaly':[]})


def test_report_does_not_fake_external_scores():
    p=ROOT/'reports/harici/dogrulanabilir_istek_duzeyi_karsilastirma.json'
    if not p.is_file():
        pytest.skip('Optional generated offline comparison report is not committed')
    report=json.loads(p.read_text(encoding='utf-8'))
    assert report['datasets']['CSIC_2010']['status']=='NOT_EVALUATED'
    assert report['datasets']['Biblio_US17']['status']=='NOT_EVALUATED'
    assert 'f1' not in report['datasets']['CSIC_2010']
