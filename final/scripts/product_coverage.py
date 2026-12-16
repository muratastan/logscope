"""Run pytest in its isolated test DB. Report core-module line/branch coverage.
The denominator is predeclared; no silently omitted difficult source modules.
"""
import json,subprocess,sys
from pathlib import Path
from datetime import datetime,timezone
ROOT=Path(__file__).resolve().parents[1]
MODULES=['backend.event_contract','backend.analysis','backend.research_training','backend.fullstack','backend.resumable','backend.v11_registry','scripts.analysis_worker']
def main():
    out=ROOT/'reports/urun_testleri/coverage';out.mkdir(parents=True,exist_ok=True)
    report=out/'summary.json';report.write_text(json.dumps({'passed':False,'status':'STARTED'}))
    cmd=[sys.executable,'-m','pytest','-q','tests','--cov-branch',*['--cov='+x for x in MODULES], '--cov-report=term-missing','--cov-report=json:'+str(out/'coverage.json'),'--cov-report=html:'+str(out/'html'),'--junitxml='+str(out/'pytest.xml'),'--cov-fail-under=70']
    import os
    env=os.environ.copy();env.pop('LOGSCOPE_ALLOW_EXTERNAL_TEST_DB',None);env.pop('LOGSCOPE_AUTO_ANALYZE',None)
    code=subprocess.run(cmd,cwd=ROOT,env=env,check=False).returncode
    data={}
    try:data=json.loads((out/'coverage.json').read_text())
    except (OSError,ValueError):pass
    files=data.get('files',{});tot=data.get('totals',{});line=100*tot.get('covered_lines',0)/max(1,tot.get('num_statements',0))
    included={m:any(str(k).replace('\\','/').endswith(m.replace('.','/')+'.py') for k in files) for m in MODULES}
    import xml.etree.ElementTree as ET
    skipped=None;total=None
    try:
        tests=list(ET.parse(out/'pytest.xml').iter('testcase'));total=len(tests);skipped=sum(x.find('skipped') is not None for x in tests)
    except (OSError,ET.ParseError):pass
    result={'passed':bool(code==0 and line>=70 and all(included.values()) and total and skipped==0),'status':'MEASURED','modules':MODULES,'module_presence':included,'core_line_coverage_pct':line,'combined_line_branch_coverage_pct':tot.get('percent_covered'),'pytest_exit_code':code,'tests':total,'skipped':skipped,'measured_at':datetime.now(timezone.utc).isoformat()}
    report.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2));return 0 if result['passed'] else 2
if __name__=='__main__':raise SystemExit(main())
