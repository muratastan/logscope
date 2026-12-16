"""Read-only project audit: isolated Django source JSONL + FastAPI contract.
Run from project root. No live DB, web service, or model modifications.
"""
from __future__ import annotations
import argparse
import json
import os
import sys
import tempfile
import uuid
from pathlib import Path

ROOT=Path(__file__).resolve().parent

def run():
    sys.path.insert(0,str(ROOT/'django_demo'))
    with tempfile.TemporaryDirectory(prefix='logscope_f2_') as tmp:
        p=Path(tmp)
        # Must be a fresh process; never load or mutate the existing application DB.
        os.environ['DJANGO_SETTINGS_MODULE']='logscope_demo.settings'
        os.environ['LOGSCOPE_DJANGO_DB_PATH']=str(p/'audit.sqlite3')
        os.environ['LOGSCOPE_JSONL_PATH']=str(p/'access.jsonl')
        os.environ['LOGSCOPE_ENABLE_ANOMALY_ENDPOINTS']='0'
        import django
        django.setup()
        from django.conf import settings
        from django.test import Client, override_settings
        from events.privacy import FIELDS
        from backend.event_contract import valid_event

        tag=uuid.uuid4().hex
        canary={k:f'QA{tag}{k}' for k in ('query','cookie','header','body','password','unknownpath')}
        ip='192.0.2.123'
        raw_id='987654321'
        session=str(uuid.uuid4())
        log=p/'access.jsonl'
        with override_settings(LOGSCOPE_JSONL_PATH=str(log),
                               LOGSCOPE_ENABLE_ANOMALY_ENDPOINTS=False):
            c=Client(raise_request_exception=True)
            c.cookies['qa_cookie']=canary['cookie']
            headers={'REMOTE_ADDR':ip,'HTTP_AUTHORIZATION':'Bearer '+canary['header'],
                     'HTTP_X_LOGSCOPE_SESSION':session}
            probes=[
                ('GET','/catalog/',{},200,'/catalog/'),
                ('GET','/search/',{'q':canary['query']},200,'/search/'),
                ('GET',f'/items/{raw_id}/',{},404,'/items/{id}/'),
                ('POST','/forms/checkout/',{'private':canary['body'],'password':canary['password']},200,'/forms/checkout/'),
                ('GET','/unknown-'+canary['unknownpath']+'/',{},404,'/'),
                ('GET','/testing/error/',{},404,'/testing/error/'),
            ]
            responses=[]
            for method,url,body,code,route in probes:
                r=(c.get(url,body,**headers) if method=='GET' else c.post(url,body,**headers))
                responses.append(r.status_code==code)
            r=c.get('/catalog/',HTTP_X_LOGSCOPE_SESSION='Bearer '+canary['header'])
            invalid_session_response=r.status_code==200

        raw=log.read_text(encoding='utf-8')
        records=[json.loads(line) for line in raw.splitlines() if line.strip()]
        checks={
            'expected_http_statuses':all(responses) and invalid_session_response,
            'one_log_record_per_request':len(records)==len(probes)+1,
            'allowlisted_fields_only':all(set(r)==set(FIELDS) for r in records),
            'api_contract_accepts_source_records':all(valid_event(r) is not None for r in records),
            'route_templates_not_raw_paths':[r.get('route_template') for r in records]==[x[4] for x in probes]+['/catalog/'],
            'no_canary_value_in_source_jsonl':not any(x in raw for x in [*canary.values(),ip,raw_id]),
            'valid_synthetic_session_preserved':len(records)==len(probes)+1 and all(r.get('session_ref')==session for r in records[:-1]),
            'invalid_session_rejected':bool(records) and records[-1].get('session_ref') is None,
        }
        sample=records[0]
        forbidden=('raw_ip','ip_address','query','body','password','token','cookie','headers','authorization','user_id')
        checks['private_fields_rejected_by_contract']=all(valid_event({**sample,k:'dummy'}) is None for k in forbidden)
        checks['raw_query_rejected_by_contract']=valid_event({**sample,'route_template':'/search/?q=dummy'}) is None
        checks['email_in_route_rejected_by_contract']=valid_event({**sample,'route_template':'/users/dummy@example.test/'}) is None
        # Diagnostic, not an assertion: syntactically valid route strings may
        # still contain identifiers. Never claim upload-side privacy from schema alone.
        limitations={
            'contract_accepts_concrete_numeric_path':valid_event({**sample,'route_template':'/items/987654321/'}) is not None,
            'contract_accepts_arbitrary_alphanumeric_path':valid_event({**sample,'route_template':'/users/privateidentifier/'}) is not None,
        }
        return {
            'passed_source_probes':all(checks.values()),
            'status':'MEASURED_SOURCE_PROBES',
            'django_version':django.get_version(),
            'requests':len(probes)+1,'records':len(records),'checks':checks,
            'remaining_upload_privacy_risks':limitations,
            'note':'Django test client, real URL resolver/middleware, isolated JSONL. Synthetic canaries only. Other access/error logs, arbitrary external sources, production TLS and full OWASP review are not covered. No raw values exported.'
        }

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--out',type=Path,default=Path('reports/urun_testleri/privacy/source_probe.json'))
    a=ap.parse_args()
    if a.out.exists():
        raise SystemExit('Output already exists; choose a new --out')
    a.out.parent.mkdir(parents=True,exist_ok=True)
    try:
        report=run()
    except Exception as exc:
        report={'passed_source_probes':False,'status':'BLOCKED_OR_FAILED','error_type':type(exc).__name__}
        a.out.write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report,indent=2))
        raise
    a.out.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))
    sys.exit(0 if report['passed_source_probes'] else 2)
