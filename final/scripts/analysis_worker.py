"""Opt-in PostgreSQL durable queue, new batches only, at-least-once."""
import os,time
from datetime import datetime,timezone,timedelta
from sqlalchemy import select,update,and_,or_
from backend import fullstack as f

def claim():
    j=f.analysis_jobs
    with f.engine.begin() as c:
        c.execute(update(j).where(and_(j.c.status=='running',j.c.lease_until<f.now(),j.c.attempts>=3))
                    .values(status='failed',error_code='LEASE_EXHAUSTED',updated_at=f.now()))
        row=c.execute(select(j).where(and_(j.c.attempts<3,
            or_(j.c.status=='pending',and_(j.c.status=='running',j.c.lease_until<f.now()))))
            .order_by(j.c.id).limit(1).with_for_update(skip_locked=True)).mappings().first()
        if row is None:return None
        job=dict(row);lease=(datetime.now(timezone.utc)+timedelta(minutes=30)).isoformat()
        c.execute(update(j).where(j.c.id==job['id']).values(status='running',attempts=job['attempts']+1,lease_until=lease,updated_at=f.now()))
        return {**job,'attempts':job['attempts']+1,'lease_until':lease}

def finish(job,status,analysis_id=None,error_code=None):
    j=f.analysis_jobs
    with f.engine.begin() as c:
        c.execute(update(j).where(and_(j.c.id==job['id'],j.c.status=='running',j.c.lease_until==job['lease_until']))
                    .values(status=status,analysis_id=analysis_id,error_code=error_code,lease_until=None,updated_at=f.now()))

def execute(job):
    with f.engine.connect() as c:
        u=c.execute(select(f.users,f.memberships.c.role.label('workspace_role'))
            .join(f.memberships,f.memberships.c.user_id==f.users.c.id)
            .where(and_(f.users.c.id==job['user_id'],f.memberships.c.workspace_id==job['workspace_id']))).mappings().first()
    if u is None or u['workspace_role'] not in ('owner','admin','analyst'):
        finish(job,'failed',error_code='ACTOR_NO_LONGER_AUTHORIZED');return
    actor={**f.public_user(u),'workspace_id':job['workspace_id'],'workspace_role':u['workspace_role']}
    try:
        res=f.trained_ingested_analysis(batch_id=job['batch_id'],model_variant=job['model_variant'],user=actor)
        finish(job,'done',analysis_id=res['analysis_id'])
    except Exception as e:
        finish(job,'failed' if job['attempts']>=3 else 'pending',error_code=type(e).__name__)

def main():
    if f.engine.dialect.name!='postgresql' or os.getenv('LOGSCOPE_AUTO_ANALYZE','0')!='1':
        raise SystemExit('Worker requires PostgreSQL and LOGSCOPE_AUTO_ANALYZE=1')
    while True:
        try:
            job=claim()
            if job:execute(job)
        except Exception as e:
            print('Worker loop error:',type(e).__name__,flush=True)
        time.sleep(5)
if __name__=='__main__':main()
