"""New committed upload must be analyzed by PostgreSQL worker without a manual request."""
import time
from datetime import datetime,timezone,timedelta
from scripts.week9_validate import client,register,event,upload,write

def main():
    write('week8_worker.json',{'passed':False,'status':'RUN_STARTED_NOT_VERIFIED'})
    try:
        with client('http://127.0.0.1:8000') as c:
            tag=register(c);jobs=c.get('/api/analysis-jobs');jobs.raise_for_status()
            if not jobs.json()['enabled']:raise RuntimeError('Worker opt-in is disabled')
            stamp=datetime.now(timezone.utc).replace(second=0,microsecond=0)-timedelta(minutes=3)
            rows=[event(f'worker-{tag}-{i}-{j}',stamp+timedelta(minutes=i,seconds=j),
                        status_code=503 if i==1 else 200,route_template='/testing/error/' if i==1 else '/catalog/',
                        duration_ms=700 if i==1 else 20)
                  for i in range(3) for j in range(20)]
            receipt=upload(c,rows);assert receipt['accepted']==60
            for _ in range(60):
                r=c.get('/api/analysis-jobs');r.raise_for_status()
                job=next((j for j in r.json()['jobs'] if j['batch_id']==receipt['batch']),None)
                if job and job['status']=='done':
                    q=c.get('/api/ingested/latest-trained');q.raise_for_status();d=q.json()
                    ok=d['ready'] and d['analysis_id']==job['analysis_id'] and d['result']['data']['events']==60
                    write('week8_worker.json',{'passed':ok,'status':'DONE','storage':'postgresql',
                         'model_variant':job['model_variant'],'accepted_events':60,'attempts':job['attempts'],
                         'note':'Dedicated QA workspace; no manual analysis request.'})
                    return 0 if ok else 2
                if job and job['status']=='failed':break
                time.sleep(2)
        raise RuntimeError('Worker did not complete within smoke window')
    except Exception as e:
        write('week8_worker.json',{'passed':False,'status':'BLOCKED_OR_FAILED','error_type':type(e).__name__})
        return 2
if __name__=='__main__':raise SystemExit(main())
