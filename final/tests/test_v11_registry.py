import hashlib,json,joblib,numpy,sklearn
from backend.v11_registry import accepted_artifact

def test_gate_rejects_missing_failed_and_modified_artifact(tmp_path):
    assert accepted_artifact(tmp_path) is None
    m=tmp_path/'models/hafta7_v11/research_week6.joblib';m.parent.mkdir(parents=True);m.write_bytes(b'gate test; not deserialized')
    r=tmp_path/'reports/hafta07_10/v11/acceptance.json';r.parent.mkdir(parents=True)
    d={'status':'PASS_CONTROLLED_HTTP','data_gate':{'passed':True,'events_verified_in_jsonl':120000,'usable_windows':1200,'seeds':list(range(5)),'scenarios':list(range(8))},
       'test_metrics':{'tp':80,'fp':1,'fn':20,'tn':99},'v10_comparison':{'status':'COMPLETE'},
       'runtime':{'scikit_learn':sklearn.__version__,'numpy':numpy.__version__,'joblib':joblib.__version__},
       'artifact_sha256':hashlib.sha256(m.read_bytes()).hexdigest()}
    r.write_text(json.dumps(d));assert accepted_artifact(tmp_path)==m
    d['test_metrics']['fp']=15;r.write_text(json.dumps(d));assert accepted_artifact(tmp_path) is None
    d['test_metrics']['fp']=1;d['data_gate']['usable_windows']=8;r.write_text(json.dumps(d));assert accepted_artifact(tmp_path) is None
    d['data_gate']['usable_windows']=1200;r.write_text(json.dumps(d));m.write_bytes(b'changed');assert accepted_artifact(tmp_path) is None
