"""Evidence-only acceptance matrix. Missing tests stay OPEN; no artificial successes."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from backend.v11_registry import accepted_artifact
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/hafta07_10'

def read(path):
    try:return json.loads((OUT/path).read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}

def junit_pass():
    try:
        tree=ET.parse(OUT/'pytest.xml');tests=list(tree.iter('testcase'))
        return bool(tests) and not any(t.find('failure') is not None or t.find('error') is not None for t in tests),len(tests),sum(t.find('skipped') is not None for t in tests)
    except (OSError,ET.ParseError):return False,0,0

def main():
    model=read('v11/acceptance.json');mvp=read('week7_mvp.json');api=read('week9_api.json')
    panel=read('week9_panel.json');privacy=read('week9_privacy.json');worker=read('week8_worker.json')
    pytest_ok,total,skipped=junit_pass()
    def state(ok,evidence):return {'status':'PASS' if ok else 'OPEN_OR_FAILED','evidence':evidence}
    checks={
      'live_data_120k_1200_complete_minutes_5seeds':state(model.get('data_gate',{}).get('passed') is True,'v11/data_gate.json'),
      'independent_controlled_model_f1_fpr':state(accepted_artifact(ROOT) is not None,'v11/acceptance.json + local model digest and version'),
      'mvp_persisted_alarm_and_export':state(mvp.get('passed') is True and mvp.get('model_variant')=='v11_live','week7_mvp.json'),
      'worker':state(worker.get('passed') is True,'week8_worker.json'),
      'api_20_users_600s':state(api.get('passed') is True and api.get('observed_20_users_span_seconds',0)>=600 and api.get('p95_ms',9999)<800 and api.get('fixture_events',0)>=120000,'week9_api.json + Locust CSV'),
      'panel_dom_p95':state(panel.get('passed') is True and panel.get('p95_seconds',9999)<=15,'week9_panel.json'),
      'privacy_isolation':state(privacy.get('passed') is True,'week9_privacy.json'),
      'pytest':state(pytest_ok and skipped==0,f'pytest.xml: {total} tests, {skipped} skipped'),
      'external_live_url':state(False,'Requires separately verified host, TLS/access controls and actual browser evidence.'),
      'owasp_review':state(False,'Manual review still required; selected probes are not a full audit.'),
      'demo_video_and_v1_release':state(False,'Record actual demo and tag after review.')}
    result={'ready_for_final_release':all(x['status']=='PASS' for x in checks.values()),'checks':checks,
            'note':'No missing result is treated as zero or a pass. Controlled HTTP is not external attack ground truth.'}
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'final_acceptance.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
