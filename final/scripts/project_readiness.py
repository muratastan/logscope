"""Conservative milestone/acceptance report, grounded in inspectable artifacts.

Static source presence is never treated as proof of runtime integration.
Do not mark real traffic, PostgreSQL or React build PASS without evidence.
"""
from __future__ import annotations
import argparse
import json
import xml.etree.ElementTree as ET
from pathlib import Path
from scripts.verify_week3_acceptance import check
from scripts.verify_live_runs import verify

ROOT=Path(__file__).resolve().parents[1]


def inspect(root=ROOT):
    root=Path(root)
    main=root/'datasets/ana/ANA_VERI_SETI_KABUL_RAPORU.json'
    data=json.loads(main.read_text(encoding='utf-8')) if main.is_file() else {}
    report=root/'reports/ana_veri_model/model_comparison.json'
    trained=json.loads(report.read_text(encoding='utf-8')) if report.is_file() else {}
    rolling=root/'reports/rolling_backtest/rolling_backtest_report.json'
    rolling_result=json.loads(rolling.read_text(encoding='utf-8')) if rolling.is_file() else {}
    accepted_manifest=root/'reports/hafta3/live_locust_prepared/scenario_manifest.csv'
    locust_manifest=root/'reports/hafta3/live_locust/locust_runs_manifest.csv'
    live={'passed':False}
    original={'passed':False}
    if accepted_manifest.is_file():
        try:live=check(accepted_manifest)
        except (ValueError,TypeError,OSError,KeyError) as exc:live={'passed':False,'error':str(exc)}
    if locust_manifest.is_file():
        try:original=verify(locust_manifest)
        except (ValueError,TypeError,OSError,KeyError) as exc:original={'passed':False,'error':str(exc)}
    junit=root/'reports/validation/pytest_results.xml'
    frozen_test_passed=False
    if junit.is_file():
        try:
            xml=ET.parse(junit).getroot()
            for tc in xml.iter('testcase'):
                if tc.get('name')=='test_frozen_model_end_to_end_records_real_db_alarms_without_retraining':
                    frozen_test_passed=not any(tc.find(tag) is not None for tag in ('failure','error','skipped'))
                    break
        except (ET.ParseError,OSError):
            pass
    states={
      'offline_main_dataset_120k_1200min_5seeds':('PASS' if data.get('passed_offline_schema_and_volume') else 'OPEN',
           'Simulated records, NOT real HTTP'),
      'five_conditions_on_heldout_test':('PASS' if trained.get('scenario_breakdown_test_only') and len(trained.get('results_test_only',{}))==5 else 'OPEN',
           'Actual fitted local pipeline; scores apply ONLY to this simulated sample'),
      'rolling_origin_3_time_folds':('PASS' if rolling_result.get('num_folds')==3 else 'OPEN',
           'Exploratory historical folds, not independent 5-run confirmation'),
      'django_locust_120000_actual_http_and_1200_windows':('PASS' if live.get('passed') and original.get('passed') else 'OPEN',
           'Requires paired live JSONL, 40 original capture files, SHA256 and original Locust performance CSV'),
      'postgresql_27_tables_live_migrations_and_CRUD':('OPEN','Docker/PostgreSQL integration must pass on a running database; source SQL alone is not proof'),
      'react_19_routes_static':('SOURCE_PRESENT' if (root/'frontend/src/App.jsx').is_file() else 'OPEN','JSX/route checks must run separately; file existence is not a build test'),
      'react_npm_production_build':('PASS' if (root/'frontend/dist/index.html').is_file() else 'OPEN',
           'Requires npm install and successful npm run build'),
      'django_test_suite_runtime':('OPEN','Django dependency not available in this execution environment'),
      'frozen_model_sqlite_api_alarm_flow':('PASS' if frozen_test_passed else 'OPEN',
           'Only PASS when the specific API/SQLite/model/alarm pytest case passed in the JUnit evidence file'),
      'api_p95_20users_under_800ms':('OPEN','Independent timed 20-user HTTP load testing required'),
      'panel_p95_under_15sec':('OPEN','Live UI update latency measurement required'),
      'external_CSIC_and_Biblio_comparison':('OPEN','Original external datasets and valid method/path baseline results required'),
    }
    metrics=trained.get('results_test_only',{}).get('B2',{})
    result={'project':'LogScope','integrity_note':'PASS for static/experimental artifacts does not mean production readiness',
        'source_of_truth':'Existing repository files and explicitly validated reports',
        'checks':{name:{'status':status,'qualification':note} for name,(status,note) in states.items()},
        'ready_for_final_submission':False,
        'offline_B2_test_F1':metrics.get('f1'),
        'offline_B2_test_normal_FPR':metrics.get('normal_fpr'),
        'real_capture_verification':{'paired_manifest':live.get('passed',False),'original_run_files':original.get('passed',False)},
        'next_blockers':['Run 40 localhost Locust trials, verify source artifacts and 120k/1200 acceptance',
                         'Run Django tests and Docker/PostgreSQL migrations with live local services',
                         'Install React dependencies, production-build and validate 19 screens in browser',
                         'Run service p95 and dashboard p95 performance gates',
                         'Download licensed academic external corpus files and run separate request-level comparison'],
    }
    return result


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',default='reports/PROJE_KABUL_DURUMU.json')
    opts=parser.parse_args()
    result=inspect()
    dest=Path(opts.out);dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'ready_for_submission':result['ready_for_final_submission'],
        'status':{name:x['status'] for name,x in result['checks'].items()},
        'report':str(dest)},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
