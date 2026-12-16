"""LogScope F2 route policy: guarded local patch, fixture compatibility, runtime QA.
No production data edits, no DB migration, no model replacement. New QA workspace
only in --runtime mode. No raw route values or credentials are exported.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
import secrets
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

APPROVED = ('/', '/catalog/', '/search/', '/items/{id}/', '/forms/checkout/', '/auth/login/', '/admin/export/', '/testing/error/', '/testing/slow/')
BAD_ROUTES = (
    "/items/987654321/", "/users/privateidentifier/",
    "/unknown-QA_PRIVATE_ROUTE/", "/search/?q=qa_private",
    "/users/dummy@example.test/", "/items/{name}/", "/items/{{id}}/",
    "/items/%31/", "//catalog/", "/catalog/extra/", "/catalog",
    "/private123/", "/user-data/QA-Token-123/", "/nonexistent/",
    "/catalog/../", "/items/12345678-1234-1234-1234-123456789abc/",
    "/items/abc_def/", "/items/42", "", None, 42,
)
OLD_SHA = '82000d478a8097d94d3abf43ad5faf445e1b22465c1c7838abb4bbd6b4039fd9'
NEW_SOURCE = '"""Pure privacy allowlist validation. No database side effects."""\nimport re\nimport math\nfrom datetime import datetime\nALLOWED_EVENT_KEYS={\'event_uid\',\'occurred_at\',\'http_method\',\'route_template\',\'status_code\',\'duration_ms\',\'session_ref\',\'schema_version\'}\n\n# Approved templates from the controlled Django URL configuration. No user-controlled\n# path segments, client IDs or arbitrary literal routes are accepted. To add a\n# route, review the source resolver and privacy implications before changing this set.\nALLOWED_ROUTE_TEMPLATES = frozenset((\'/\', \'/catalog/\', \'/search/\', \'/items/{id}/\', \'/forms/checkout/\', \'/auth/login/\', \'/admin/export/\', \'/testing/error/\', \'/testing/slow/\'))\n\ndef valid_event(d):\n    if not isinstance(d,dict) or set(d)-ALLOWED_EVENT_KEYS:return None\n    try:\n        uid,stamp,method,route,status,duration=(d[v] for v in [\'event_uid\',\'occurred_at\',\'http_method\',\'route_template\',\'status_code\',\'duration_ms\'])\n        if not isinstance(uid,str) or not re.fullmatch(r\'[A-Za-z0-9._-]{1,96}\',uid):return None\n        if not isinstance(stamp,str) or not re.fullmatch(r\'\\d{4}-\\d\\d-\\d\\dT\\d\\d:\\d\\d:\\d\\d(?:\\.\\d+)?(?:Z|[+-]\\d\\d:\\d\\d)\',stamp):return None\n        parsed_stamp=datetime.fromisoformat(stamp.replace(\'Z\',\'+00:00\'))\n        if parsed_stamp.utcoffset() is None:return None\n        if d.get(\'schema_version\')!=\'1.0\':return None\n        if method not in (\'GET\',\'POST\',\'PUT\',\'PATCH\',\'DELETE\',\'HEAD\',\'OPTIONS\') or not isinstance(route,str) or route not in ALLOWED_ROUTE_TEMPLATES:return None\n        if type(status)!=int or not 100<=status<=599 or not isinstance(duration,(int,float)) or type(duration)==bool or not math.isfinite(duration) or not 0<=duration<=1e7:return None\n        ref=d.get(\'session_ref\')\n        if ref is not None and (not isinstance(ref,str) or not re.fullmatch(r\'[A-Za-z0-9_-]{1,80}\',ref)):return None\n        return {\'uid\':uid,\'occurred_at\':stamp,\'method\':method,\'route\':route,\'status\':status,\'duration_ms\':float(duration),\'session_ref\':ref}\n    except (ValueError,TypeError,KeyError):return None\n'
TEST_SOURCE = '"""F2 route contract and both ingestion paths, using isolated test DB."""\nimport json\nimport secrets\nimport pytest\nfrom backend.event_contract import ALLOWED_ROUTE_TEMPLATES, valid_event\nfrom LogScope_F2_Rota_Koruma import api_probe, APPROVED, BAD_ROUTES, event\n\ndef test_policy_matches_controlled_source():\n    assert ALLOWED_ROUTE_TEMPLATES == frozenset(APPROVED)\n\n@pytest.mark.parametrize("route", APPROVED)\ndef test_approved_templates(route):\n    assert valid_event(event("qa-valid", route))["route"] == route\n\n@pytest.mark.parametrize("route", BAD_ROUTES)\ndef test_unapproved_routes_rejected(route):\n    assert valid_event(event("qa-invalid", route)) is None\n\ndef test_both_upload_paths_no_raw_route_persisted():\n    from fastapi.testclient import TestClient\n    from sqlalchemy import select\n    from backend import fullstack as f\n    with TestClient(f.app) as client:\n        report = api_probe(client, expected_storage="sqlite")\n    assert report["passed"]\n    with f.engine.connect() as conn:\n        stored = list(conn.execute(select(f.events.c.route).where(\n            f.events.c.batch_id.in_(report["qa_batch_ids"]))).scalars())\n    assert len(stored) == 4\n    assert set(stored) == {"/catalog/", "/items/{id}/"}\n'
FIXTURES = (
    "datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl",
    "reports/hafta07_10/v11/prepared/locust_labeled_events.jsonl",
)
REPORT_DIR = Path("reports/urun_testleri/privacy")

def require(condition, message):
    if not condition:
        raise RuntimeError(message)

def normalized(path):
    return path.read_text(encoding="utf-8-sig").strip()+"\n"

def text_sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()

def write_atomic(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n",
                                     dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
        f.write(value)
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)

def fixture_compatibility(project):
    # Streaming allowlist check; never prints unknown raw values.
    counts = []
    approved = frozenset(APPROVED)
    for name in FIXTURES:
        p = project/name
        require(p.is_file(), "Required known input missing: "+name)
        events = bad = 0
        with p.open(encoding="utf-8-sig") as f:
            for line in f:
                if not line.strip():
                    continue
                events += 1
                try:
                    obj = json.loads(line)
                    route = obj.get("route_template") if isinstance(obj, dict) else None
                    if not isinstance(route,str) or route not in approved:
                        bad += 1
                except (ValueError,TypeError):
                    bad += 1
        counts.append({"file":name,"events":events,"unapproved_or_invalid":bad})
        print(json.dumps(counts[-1]),flush=True)
        require(events>0 and bad==0, "Fixture would be rejected; no patch applied")
    return counts

def patch(project, apply=False):
    contract = project/"backend/event_contract.py"
    test = project/"tests/test_f2_route_privacy.py"
    backup = contract.with_name("event_contract.py.pre_f2_route_policy.bak")
    require(contract.is_file() and (project/"tests/conftest.py").is_file(),
            "Run in the LogScope project root")
    existing=normalized(contract)
    is_old=text_sha(existing)==OLD_SHA
    is_new=existing==NEW_SOURCE
    require(is_old or is_new, "Contract differs from reviewed version; no files changed")
    if test.exists():
        require(normalized(test)==TEST_SOURCE,"Existing test differs; no files changed")
    if backup.exists():
        require(text_sha(normalized(backup))==OLD_SHA,"Backup differs; no files changed")
    compile(NEW_SOURCE,str(contract),"exec")
    compile(TEST_SOURCE,str(test),"exec")
    counts=fixture_compatibility(project)
    if apply:
        if is_old and not backup.exists():
            # Exclusive creation prevents overwriting previous backup.
            with backup.open("xb") as f:
                f.write(contract.read_bytes())
        if not test.exists():
            write_atomic(test,TEST_SOURCE)
        if is_old:
            write_atomic(contract,NEW_SOURCE)
        require(normalized(contract)==NEW_SOURCE,"Contract write verification failed")
        result="F2_ROUTE_PATCH_APPLIED"
    else:
        result="F2_ROUTE_PREFLIGHT_OK"
    print(result,flush=True)
    print(json.dumps({"status":result,"policy":"exact reviewed template allowlist",
                      "approved_templates":len(APPROVED),"fixtures":counts,
                      "already_applied":is_new,"contract_sha256_normalized":text_sha(NEW_SOURCE)},
                     indent=2),flush=True)

def event(uid, route):
    return {"event_uid":uid,"occurred_at":"2026-10-28T14:00:01Z",
            "http_method":"GET","route_template":route,"status_code":200,
            "duration_ms":25.0,"session_ref":"synthetic-qa",
            "schema_version":"1.0"}

def api_probe(c, expected_storage):
    """Same test used on isolated SQLite TestClient and local PostgreSQL HTTP."""
    h=c.get("/api/health")
    require(h.status_code==200 and h.json().get("storage")==expected_storage,
            "Unexpected API storage or unavailable API")
    tag=secrets.token_hex(12)
    r=c.post("/api/register",json={"name":"F2 route QA",
        "email":f"qa-route-{tag}@example.test","password":secrets.token_hex(24),
        "workspace":"QA route privacy "+tag})
    require(r.status_code==200 and c.cookies.get("logscope_mvp_session"),
            "QA registration/session failed")
    # Two approved routes + several valid-looking but unapproved raw paths.
    bad = ["/items/987654321/", "/users/privateidentifier/",
           f"/unknown-QA-{tag}/", "/search/?q=qa_private",
           "/items/{name}/", "/items/%31/", "/catalog/extra/"]
    def raw(suffix):
        rows=[event(f"qa-{tag}-{suffix}-{i}", route)
              for i,route in enumerate(["/catalog/","/items/{id}/",*bad])]
        return ("".join(json.dumps(x)+"\n" for x in rows)).encode()
    checks={}
    first=raw("direct")
    r=c.post("/api/ingest",files={"file":("qa-route.jsonl",first,"application/x-ndjson")})
    require(r.status_code==200,"Direct upload HTTP failure")
    d=r.json()
    checks["direct_accept_reject_counts"]=d["accepted"]==2 and d["rejected"]==len(bad)
    ids=[int(d["batch"])]
    second=raw("resume")
    digest=hashlib.sha256(second).hexdigest()
    r=c.post("/api/resumable/start",json={"filename":"qa-route-chunk.jsonl",
        "source_sha256_claim":digest,"total_chunks":1,"total_bytes":len(second),
        "total_lines":second.count(b"\n")})
    require(r.status_code==200,"Resumable start failed")
    a=r.json()
    uid=a["upload_id"]
    ids.append(int(a["batch_id"]))
    r=c.post(f"/api/resumable/{uid}/chunks/0",files={"file":("qa.jsonl",second,"application/x-ndjson")},
             headers={"X-Chunk-SHA256":digest})
    require(r.status_code==200,"Resumable chunk failed")
    d=r.json()
    checks["resumable_accept_reject_counts"]=d["accepted"]==2 and d["rejected"]==len(bad)
    r=c.post(f"/api/resumable/{uid}/finalize")
    require(r.status_code==200,"Resumable finalize failed")
    d=r.json()
    checks["resumable_finalized"]=d["status"]=="complete" and d["accepted"]==2 and d["rejected"]==len(bad)
    for name,bid in zip(("direct","resumable"),ids):
        r=c.get("/api/traffic/windows",params={"batch_id":bid})
        require(r.status_code==200,"Batch traffic read failed")
        d=r.json()
        checks[name+"_stored_routes"]=set(d["routes"])=={"/catalog/","/items/{id}/"}
        checks[name+"_stored_events"]=d["total_events"]==2
        checks[name+"_no_raw_route_in_response"]=not any(route in r.text for route in bad)
    return {"passed":all(checks.values()),"status":"MEASURED_ROUTE_UPLOAD_PROBES",
            "storage":expected_storage,"checks":checks,"qa_batch_ids":ids,
            "accepted_events_expected":4,"rejected_events_expected":2*len(bad),
            "note":"Dedicated QA workspace retained. No existing data changed. Does not establish historical or production privacy."}

def runtime(project, out):
    import httpx
    out=out or project/REPORT_DIR/"route_runtime_probe.json"
    require(not out.exists(),"Evidence already exists; specify new --out")
    try:
        with httpx.Client(base_url="http://127.0.0.1:8000",timeout=60,trust_env=False) as c:
            report=api_probe(c,"postgresql")
    except Exception as exc:
        report={"passed":False,"status":"BLOCKED_OR_FAILED","error_type":type(exc).__name__}
        write_atomic(out,json.dumps(report,indent=2))
        print(json.dumps(report,indent=2))
        raise SystemExit(2)
    write_atomic(out,json.dumps(report,indent=2))
    print(json.dumps(report,indent=2))
    if not report["passed"]:
        raise SystemExit(2)

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    group=ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--check",action="store_true")
    group.add_argument("--apply",action="store_true")
    group.add_argument("--runtime",action="store_true")
    ap.add_argument("--project",type=Path,default=Path.cwd())
    ap.add_argument("--out",type=Path)
    a=ap.parse_args()
    project=a.project.resolve()
    if a.runtime:
        runtime(project,a.out)
    else:
        patch(project,apply=a.apply)
