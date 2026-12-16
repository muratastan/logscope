"""Original project F1–F8 / NF1–NF4 matrix. Code or fixture presence is not PASS."""
import json
from pathlib import Path
from backend.v11_registry import accepted_artifact
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/urun_testleri'

def read(p):
    try:return json.loads(p.read_text(encoding='utf-8'))
    except (OSError,ValueError):return {}

def newest(folder,pattern):
    files=sorted(folder.glob(pattern),key=lambda p:p.stat().st_mtime,reverse=True)
    return (read(files[0]),str(files[0].relative_to(ROOT))) if files else ({},'not run')

def main():
    old=ROOT/'reports/hafta07_10';v=read(old/'v11/acceptance.json');cov=read(OUT/'coverage/summary.json')
    r,replay_path=newest(OUT/'replay','*.json');b,backup_path=newest(OUT/'backup','*.json')
    runs=[]
    for f in sorted((OUT/'performance').glob('*/suite.json'),key=lambda p:p.stat().st_mtime):
        d=read(f)
        for entry in d.get('profiles',[]):runs.append((entry,str(f.relative_to(ROOT))))
    load,load_path=next(((a,p) for a,p in reversed(runs) if a.get('profile')=='load' and a.get('status')!='QUICK_ONLY'),({},'not run'))
    priv=read(old/'week9_privacy.json');mvp=read(old/'week7_mvp.json');worker=read(old/'week8_worker.json')
    pgqa=read(OUT/'runtime/qa.json')
    def c(status,detail,evidence):return {'status':status,'detail':detail,'evidence':evidence}
    def ok(condition):return 'PASS' if condition else 'OPEN_OR_FAILED'
    model_pass=accepted_artifact(ROOT) is not None
    checks={
      'F1':c(ok(pgqa.get('passed') is True),'JSONL contract, bad/duplicate counts, resume and concurrent replay','runtime/qa.json'),
      'F2':c('PARTIAL' if priv.get('passed') else 'OPEN','Selected privacy probes; source route sanitization and OWASP manual review required','reports/hafta07_10/week9_privacy.json'),
      'F3':c(ok(pgqa.get('date_and_route_filter') is True and r.get('passed') is True),'Real traffic windows + date/route filtering + paced browser visibility',replay_path),
      'F4':c('PARTIAL','K-Means/DBSCAN summaries available; independent hour/route contextual profile and validation evidence still review','reports/hafta07_10/v11/acceptance.json'),
      'F5':c(ok(model_pass),'Independent controlled HTTP B2, F1 and FPR thresholds; all five conditions in experiment report','reports/hafta07_10/v11/acceptance.json'),
      'F6':c('PARTIAL','PrefixSpan and rare transition signals; verify frequent sub-sequence display, missing-data indication and contextual evidence in browser','manual check + model report'),
      'F7':c('PARTIAL' if mvp.get('passed') else 'OPEN','Frozen-model alarms, evidence, review state; verify link to sanitized example record and UI traceability','reports/hafta07_10/week7_mvp.json'),
      'F8':c('PARTIAL','Authentication, CSV and print-to-PDF; manually test role-specific access, date and route filters, actual PDF output','manual UAT + privacy report'),
      'NF1':c(ok(load.get('formal_load_gate_passed') is True and r.get('passed') is True),'20 users >=600 sec, >=1000 responses, p95 <800 ms; 20-minute window-to-DOM p95 <=15s',load_path+'; '+replay_path),
      'NF2':c(ok(pgqa.get('passed') is True and b.get('passed') is True),'PostgreSQL resume/idempotency and isolated restore drill',backup_path+'; runtime/qa.json'),
      'NF3':c('PARTIAL' if priv.get('passed') else 'OPEN','Selected security checks plus manual OWASP/privacy review, secret rotation, dependency scan','reports/hafta07_10/week9_privacy.json'),
      'NF4':c('PARTIAL' if cov.get('passed') else 'OPEN','Coverage >=70%, seed/threshold/model version, repeatable container deployment; verify live deployment and build','coverage/summary.json'),
      'full_controlled_data':c(ok(v.get('data_gate',{}).get('passed') is True),'120k+ real controlled requests; >=1200 full windows; 8 scenarios, 5 seeds','reports/hafta07_10/v11/acceptance.json'),
      'background_worker':c(ok(worker.get('passed') is True),'PostgreSQL worker processes new batch, no manual scoring','reports/hafta07_10/week8_worker.json'),
      'stress_spike_soak':c('MEASURED' if all(any(x[0].get('profile')==k and x[0].get('status')=='MEASURED' for x in runs) for k in ('stress','spike','soak')) else 'OPEN','Capacity / resilience results; review actual error and recovery behavior','performance/*/suite.json'),
      'release':c('OPEN','External secured live link, manual UAT, full OWASP review, demo video, signed-off user guide and GitHub v1.0','manual final checklist')}
    result={'ready_for_final_release':False,'checks':checks,'note':'Partial code or earlier pilot does not imply final acceptance. Manual sign-off remains necessary.'}
    OUT.mkdir(parents=True,exist_ok=True);(OUT/'acceptance_matrix.json').write_text(json.dumps(result,indent=2,ensure_ascii=False),encoding='utf-8');print(json.dumps(result,indent=2,ensure_ascii=False))
if __name__=='__main__':main()
