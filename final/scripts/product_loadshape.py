"""Locust profiles; invoked only by product_performance with local QA credentials.
Metrics store method, endpoint label, time and status only; no cookies/bodies.
"""
import csv,json,os,time
from collections import deque
from pathlib import Path
from urllib.parse import urlparse
from locust import HttpUser,task,between,LoadTestShape,events

PLAN=json.loads(os.environ['LOGSCOPE_QA_PLAN'])
OUT=Path(os.environ['LOGSCOPE_QA_OUT'])
OUT.mkdir(parents=True,exist_ok=True)
START=None
RUNNER=None
RECENT=deque(maxlen=300)
FILES={}
WRITERS={}
STOPPED=False

def stage(elapsed):
    edge=0
    for row in PLAN:
        edge+=row['seconds']
        if elapsed<edge:return row
    return None

def open_csv(name,fields):
    handle=(OUT/name).open('w',encoding='utf-8',newline='',buffering=1)
    FILES[name]=handle;WRITERS[name]=csv.writer(handle);WRITERS[name].writerow(fields)

@events.test_start.add_listener
def begin(environment,**kw):
    global START,RUNNER
    START=time.monotonic();RUNNER=environment.runner
    open_csv('requests.csv',['elapsed_s','stage','active_users','method','endpoint','latency_ms','status','failed'])
    open_csv('users.csv',['elapsed_s','stage','active_users','target_users'])

@events.request.add_listener
def record(request_type,name,response_time,response_length,response=None,exception=None,**kw):
    if START is None:return
    elapsed=time.monotonic()-START;row=stage(elapsed)
    if row is None:return
    failed=exception is not None
    RECENT.append((elapsed,failed))
    WRITERS['requests.csv'].writerow([round(elapsed,4),row['name'],RUNNER.user_count,request_type,name,round(response_time,3),getattr(response,'status_code',0),int(failed)])

@events.test_stop.add_listener
def finish(environment,**kw):
    for handle in FILES.values():handle.close()
    (OUT/'run_end.json').write_text(json.dumps({'safety_stop':STOPPED,'elapsed_seconds':time.monotonic()-START if START else 0}),encoding='utf-8')

class LocalQAUser(HttpUser):
    wait_time=between(.25,.75)
    def on_start(self):
        u=urlparse(self.host)
        if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1') or u.username:
            raise RuntimeError('Loopback QA target only')
        self.client.cookies.set('logscope_mvp_session',os.environ['LOGSCOPE_QA_COOKIE'])
    @task(4)
    def overview(self):self.client.get('/api/dashboard',name='/api/dashboard',timeout=20)
    @task(2)
    def traffic(self):self.client.get('/api/traffic/windows',name='/api/traffic/windows',timeout=20)
    @task(2)
    def alarms(self):self.client.get('/api/alarms',name='/api/alarms',timeout=20)
    @task(1)
    def quality(self):self.client.get('/api/data-quality',name='/api/data-quality',timeout=20)
    @task(1)
    def health(self):self.client.get('/api/health',name='/api/health',timeout=20)

class PlannedShape(LoadTestShape):
    def tick(self):
        global STOPPED
        elapsed=self.get_run_time() if START is None else time.monotonic()-START
        row=stage(elapsed)
        if row is None:return None
        if START is not None:
            WRITERS['users.csv'].writerow([round(elapsed,4),row['name'],self.get_current_user_count(),row['users']])
            recent=[fail for ts,fail in RECENT if elapsed-ts<=20]
            if len(recent)>=30 and sum(recent)/len(recent)>.25:
                STOPPED=True
                return None # Separate health/recovery check after controlled stop.
        return (int(row['users']),float(row['spawn_rate']))
