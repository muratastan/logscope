"""Chunked, resumable JSONL import. Each chunk and its receipt commit atomically.
No rejected raw lines or private request fields are retained. Source SHA is a
client-declared resume identity; per-chunk digests are server-computed.
"""
from __future__ import annotations
import hashlib,json,re,threading,os
from collections import Counter
from datetime import datetime,timezone
from pathlib import Path
from contextlib import contextmanager
from fastapi import Depends,File,UploadFile,Header,HTTPException
from pydantic import BaseModel,Field
from sqlalchemy import Column,Integer,String,ForeignKey,UniqueConstraint,select,insert,update,func,and_,Index
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from .event_contract import valid_event

MAX_BYTES=50*1024*1024
MAX_LINES=160000
CHUNK_BYTES=2*1024*1024
CHUNK_LINES=2000
LOCK=threading.RLock() # SQLite is for single-process classroom QA only.
f=None
uploads=None
chunks=None

class StartUpload(BaseModel):
    filename:str=Field(min_length=1,max_length=120)
    source_sha256_claim:str=Field(pattern=r'^[a-f0-9]{64}$')
    total_chunks:int=Field(ge=1,le=200)
    total_bytes:int=Field(ge=1,le=MAX_BYTES)
    total_lines:int=Field(ge=1,le=MAX_LINES)

@contextmanager
def transaction():
    if f.engine.dialect.name=='sqlite':
        with LOCK:
            with f.engine.begin() as c:yield c
    elif f.engine.dialect.name=='postgresql':
        with f.engine.begin() as c:yield c
    else:raise HTTPException(501,'Desteklenmeyen veritabanı')

def conflict_insert(table,keys):
    dialect=sqlite_insert if f.engine.dialect.name=='sqlite' else pg_insert
    return dialect(table).on_conflict_do_nothing(index_elements=keys)

def locked(c,uid,user):
    row=c.execute(select(uploads).where(and_(uploads.c.id==uid,
        uploads.c.workspace_id==user['workspace_id'])).with_for_update()).mappings().first()
    if row is None:raise HTTPException(404,'Aktarım bulunamadı')
    return dict(row)

def receipt(c,row):
    parts=list(c.execute(select(chunks.c.chunk_index,chunks.c.sha256,chunks.c.accepted,chunks.c.rejected,
        chunks.c.byte_count,chunks.c.line_count).where(chunks.c.upload_id==row['id']).order_by(chunks.c.chunk_index)).mappings())
    return {'upload_id':row['id'],'batch_id':row['batch_id'],'status':row['status'],
        'filename':row['filename'],'total_chunks':row['total_chunks'],'total_lines':row['total_lines'],
        'received_chunks':[int(p['chunk_index']) for p in parts],
        'parts':[dict(p) for p in parts],
        'accepted':sum(p['accepted'] for p in parts),'rejected':sum(p['rejected'] for p in parts),
        'received_bytes':sum(p['byte_count'] for p in parts),'received_lines':sum(p['line_count'] for p in parts)}

def ensure_closed(c,workspace_id,batch_id=None):
    """Never silently score an unfinished resumable upload."""
    q=select(uploads.c.id).where(and_(uploads.c.workspace_id==workspace_id,uploads.c.status=='open'))
    if batch_id is not None:q=q.where(uploads.c.batch_id==batch_id)
    if c.execute(q.limit(1)).first():
        raise HTTPException(409,'Tamamlanmamış parçalı aktarım var. Aynı dosyadan devam edin veya tamamlanmış bir aktarım seçin.')

def parse_chunk(raw,wid):
    if not raw or len(raw)>CHUNK_BYTES:raise HTTPException(413,'Parça en fazla 2 MiB olabilir')
    try:txt=raw.decode('utf-8')
    except UnicodeDecodeError:raise HTTPException(400,'UTF-8 gerekli')
    lines=txt.split('\n');
    if lines[-1]=='':lines.pop()
    if not lines or len(lines)>CHUNK_LINES:raise HTTPException(413,'Parça en fazla 2000 satır olabilir')
    rows=[];raw_uids=set();reject=0
    for line in lines:
        if not line.strip():reject+=1;continue
        try:ev=valid_event(json.loads(line))
        except (ValueError,RecursionError):ev=None
        if ev is None or ev['uid'] in raw_uids:reject+=1;continue
        raw_uids.add(ev['uid'])
        ev['uid']=hashlib.sha256(f'logscope-workspace:{wid}:{ev["uid"]}'.encode()).hexdigest()
        ev['occurred_at']=datetime.fromisoformat(ev['occurred_at'].replace('Z','+00:00')).astimezone(timezone.utc).isoformat().replace('+00:00','Z')
        if ev.get('session_ref'):
            ev['session_ref']=hashlib.sha256(f'logscope-session:{wid}:{ev["session_ref"]}'.encode()).hexdigest()
        rows.append(ev)
    return rows,raw_uids,reject,len(lines)

def insert_events(c,wid,bid,rows,raw_uids):
    # Preserve the legacy raw UID deduplication contract, then use scoped hashes.
    legacy=set();ids=tuple(raw_uids)
    for offset in range(0,len(ids),450):
        old=c.execute(select(f.events.c.uid).where(and_(f.events.c.workspace_id==wid,f.events.c.uid.in_(ids[offset:offset+450])))).scalars()
        legacy.update(hashlib.sha256(f'logscope-workspace:{wid}:{uid}'.encode()).hexdigest() for uid in old)
    eligible=[v for v in rows if v['uid'] not in legacy]
    scope=and_(f.events.c.workspace_id==wid,f.events.c.batch_id==bid)
    before=c.execute(select(func.count()).select_from(f.events).where(scope)).scalar_one()
    stmt=conflict_insert(f.events,['uid'])
    for offset in range(0,len(eligible),500):
        c.execute(stmt,[{'workspace_id':wid,'batch_id':bid,**v} for v in eligible[offset:offset+500]])
    after=c.execute(select(func.count()).select_from(f.events).where(scope)).scalar_one()
    return after-before

def install(core):
    global f,uploads,chunks
    f=core
    # Additive tables; no existing data migration/deletion.
    uploads=f.T('resumable_uploads',Column('id',String(40),primary_key=True),
        Column('workspace_id',Integer,ForeignKey('ui_workspaces.id'),nullable=False),
        Column('batch_id',Integer,ForeignKey('ui_batches.id'),unique=True),
        Column('filename',String(120),nullable=False),Column('source_sha256_claim',String(64),nullable=False),
        Column('total_chunks',Integer,nullable=False),Column('total_bytes',Integer,nullable=False),
        Column('total_lines',Integer,nullable=False),Column('status',String(16),nullable=False),
        Column('created_at',String(40),nullable=False),Column('updated_at',String(40),nullable=False))
    chunks=f.T('resumable_chunks',Column('upload_id',String(40),ForeignKey('ui_resumable_uploads.id'),primary_key=True),
        Column('chunk_index',Integer,primary_key=True),Column('sha256',String(64),nullable=False),
        Column('accepted',Integer,nullable=False),Column('rejected',Integer,nullable=False),
        Column('byte_count',Integer,nullable=False),Column('line_count',Integer,nullable=False))
    f.metadata.create_all(f.engine,tables=[uploads,chunks])
    for index in (Index('ix_ui_events_workspace_time',f.events.c.workspace_id,f.events.c.occurred_at),
                  Index('ix_ui_events_workspace_batch',f.events.c.workspace_id,f.events.c.batch_id),
                  Index('ix_ui_alarms_workspace_time',f.alarms.c.workspace_id,f.alarms.c.occurred_at)):
        index.create(f.engine,checkfirst=True)

    @f.app.post('/api/resumable/start')
    def start(p:StartUpload,user=Depends(f.auth)):
        f.analyst(user);wid=user['workspace_id']
        if p.total_lines>p.total_chunks*CHUNK_LINES or p.total_bytes>p.total_chunks*CHUNK_BYTES:
            raise HTTPException(422,'Parça planı sınırları geçersiz')
        uid='UP-'+hashlib.sha256(f'{wid}|{p.source_sha256_claim}|{p.total_chunks}|{p.total_bytes}|{p.total_lines}|v1'.encode()).hexdigest()[:32]
        filename=re.sub(r'[^\w. -]','_',p.filename.split('/')[-1].split('\\')[-1])[:120]
        if not filename.lower().endswith('.jsonl'):raise HTTPException(400,'Sadece JSONL')
        with transaction() as c:
            c.execute(conflict_insert(uploads,['id']).values(id=uid,workspace_id=wid,
                filename=filename,source_sha256_claim=p.source_sha256_claim,total_chunks=p.total_chunks,
                total_bytes=p.total_bytes,total_lines=p.total_lines,status='open',created_at=f.now(),updated_at=f.now()))
            row=locked(c,uid,user)
            if row['batch_id'] is None:
                bid=c.execute(insert(f.batches).values(workspace_id=wid,filename=filename,accepted=0,rejected=0,created_at=f.now())).inserted_primary_key[0]
                c.execute(update(uploads).where(uploads.c.id==uid).values(batch_id=bid));row['batch_id']=bid
            return receipt(c,row)

    @f.app.get('/api/resumable/uploads')
    def list_uploads(user=Depends(f.auth)):
        with f.engine.connect() as c:
            rows=list(c.execute(select(uploads).where(uploads.c.workspace_id==user['workspace_id']).order_by(uploads.c.updated_at.desc()).limit(20)).mappings())
            return {'uploads':[receipt(c,r) for r in rows]}

    @f.app.get('/api/resumable/{uid}')
    def status(uid:str,user=Depends(f.auth)):
        with transaction() as c:return receipt(c,locked(c,uid,user))

    @f.app.post('/api/resumable/{uid}/chunks/{index}')
    async def upload_chunk(uid:str,index:int,file:UploadFile=File(...),x_chunk_sha256:str=Header(...),user=Depends(f.auth)):
        f.analyst(user)
        raw=await file.read(CHUNK_BYTES+1)
        if len(raw)>CHUNK_BYTES:raise HTTPException(413,'Parça en fazla 2 MiB olabilir')
        digest=hashlib.sha256(raw).hexdigest()
        if not re.fullmatch(r'[a-f0-9]{64}',x_chunk_sha256) or digest!=x_chunk_sha256:
            raise HTTPException(422,'Parça SHA-256 eşleşmiyor')
        parsed,raw_ids,rejected,line_count=parse_chunk(raw,user['workspace_id'])
        with transaction() as c:
            row=locked(c,uid,user)
            if not 0<=index<row['total_chunks']:raise HTTPException(422,'Geçersiz parça numarası')
            prior=c.execute(select(chunks).where(and_(chunks.c.upload_id==uid,chunks.c.chunk_index==index))).mappings().first()
            if prior:
                if prior['sha256']!=digest:raise HTTPException(409,'Aynı parça numarası farklı içerikle gönderilemez')
                return receipt(c,row) # Lost response retry; never insert twice.
            if row['status']!='open':raise HTTPException(409,'Aktarım zaten tamamlandı')
            prev=receipt(c,row)
            if prev['received_bytes']+len(raw)>row['total_bytes'] or prev['received_lines']+line_count>row['total_lines']:
                raise HTTPException(413,'Beyan edilen toplam sınır aşıldı')
            accepted=insert_events(c,user['workspace_id'],row['batch_id'],parsed,raw_ids)
            rejected+=len(parsed)-accepted
            c.execute(insert(chunks).values(upload_id=uid,chunk_index=index,sha256=digest,
                accepted=accepted,rejected=rejected,byte_count=len(raw),line_count=line_count))
            c.execute(update(f.batches).where(f.batches.c.id==row['batch_id']).values(accepted=prev['accepted']+accepted,rejected=prev['rejected']+rejected))
            c.execute(update(uploads).where(uploads.c.id==uid).values(updated_at=f.now()))
            return receipt(c,row)

    @f.app.post('/api/resumable/{uid}/finalize')
    def finalize(uid:str,user=Depends(f.auth)):
        f.analyst(user)
        with transaction() as c:
            row=locked(c,uid,user);r=receipt(c,row)
            if row['status']=='complete':return r
            if (r['received_chunks']!=list(range(row['total_chunks'])) or r['received_bytes']!=row['total_bytes'] or r['received_lines']!=row['total_lines']):
                raise HTTPException(409,'Eksik parça var; aynı dosya ile devam edin')
            c.execute(update(uploads).where(uploads.c.id==uid).values(status='complete',updated_at=f.now()))
            if r['accepted'] and os.getenv('LOGSCOPE_AUTO_ANALYZE','0')=='1' and f.engine.dialect.name=='postgresql':
                variant=os.getenv('LOGSCOPE_WORKER_MODEL','reference')
                if variant not in ('reference','v11_live'):raise HTTPException(503,'Geçersiz otomatik analiz modeli')
                c.execute(conflict_insert(f.analysis_jobs,['batch_id']).values(workspace_id=user['workspace_id'],user_id=user['id'],batch_id=row['batch_id'],model_variant=variant,status='pending',attempts=0,created_at=f.now(),updated_at=f.now()))
            f.record_notify(c,user,'Parçalı JSONL tamamlandı',f"{r['accepted']} kabul / {r['rejected']} ret",'ingestion')
            return {**r,'status':'complete'}
