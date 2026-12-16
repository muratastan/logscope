"""Read-only authenticated performance load on dedicated QA workspace; loopback only."""
import os
from urllib.parse import urlparse
from locust import HttpUser,task,between

class QALocalUser(HttpUser):
    wait_time=between(.25,.75)
    def on_start(self):
        u=urlparse(self.host)
        if u.scheme!='http' or u.hostname not in ('127.0.0.1','localhost','::1'):
            raise RuntimeError('Only an explicitly authorized loopback development target')
        token=os.environ.get('LOGSCOPE_QA_COOKIE')
        if not token:raise RuntimeError('Start through week9_validate')
        self.client.cookies.set('logscope_mvp_session',token)
    @task(3)
    def dashboard(self):self.client.get('/api/dashboard')
    @task(2)
    def alarms(self):self.client.get('/api/alarms')
    @task(2)
    def traffic(self):self.client.get('/api/traffic/windows')
    @task(1)
    def quality(self):self.client.get('/api/data-quality')
    @task(1)
    def health(self):self.client.get('/api/health')
