"""Local PostgreSQL logical backup and non-destructive restore drill.
Restores only to a new isolated database; never overwrites the existing database.
Private backup stored outside Git repository; only safe counts/digest in reports.
"""
import argparse,hashlib,json,subprocess,secrets
from datetime import datetime,timezone
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
BASE=['docker','compose','-f','docker-compose.hafta8.yml','exec','-T','postgres']
TABLES=['ui_events','ui_alarms','ui_batches','ui_users','ui_event_analyses']

def run(args,**kw):return subprocess.run(BASE+args,cwd=ROOT,check=True,**kw)

def counts(db):
    result={}
    for t in TABLES:
        r=run(['psql','-X','-U','logscope_dev','-d',db,'-At','-v','ON_ERROR_STOP=1','-c',f'SELECT count(*) FROM {t};'],capture_output=True,text=True)
        result[t]=int(r.stdout.strip())
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--backup-dir',default=str(Path.home()/'LogScope_private_backups'));a=p.parse_args()
    dest=Path(a.backup_dir).resolve()
    if dest==ROOT or ROOT in dest.parents:raise SystemExit('Backup directory must be outside project/repository')
    dest.mkdir(parents=True,exist_ok=True)
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+secrets.token_hex(3)
    path=dest/f'logscope_{stamp}.dump';drill='logscope_restore_'+stamp.lower().replace('t','_').replace('z','')
    report={'status':'STARTED','passed':False,'scope':'Quiescent local backup and isolated restore drill; no existing database overwritten','restore_database':drill}
    out=ROOT/'reports/urun_testleri/backup';out.mkdir(parents=True,exist_ok=True)
    target=out/f'{stamp}.json'
    try:
        before=counts('logscope')
        with path.open('xb') as f:run(['pg_dump','-U','logscope_dev','-d','logscope','-Fc'],stdout=f)
        after=counts('logscope')
        with path.open('rb') as f:run(['pg_restore','--list'],stdin=f,stdout=subprocess.DEVNULL)
        run(['createdb','-U','logscope_dev',drill])
        with path.open('rb') as f:run(['pg_restore','-U','logscope_dev','-d',drill,'--exit-on-error','--no-owner'],stdin=f)
        restored=counts(drill)
        digest=hashlib.sha256()
        with path.open('rb') as f:
            for block in iter(lambda:f.read(1024*1024),b''):digest.update(block)
        report.update(status='COMPLETE',source_before=before,source_after=after,restored_counts=restored,archive_sha256=digest.hexdigest(),archive_bytes=path.stat().st_size,passed=before==after==restored)
        print('Private backup saved outside project. Restore drill DB retained:',drill)
    except Exception as e:report.update(status='BLOCKED_OR_FAILED',error_type=type(e).__name__)
    target.write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));return 0 if report['passed'] else 2
if __name__=='__main__':raise SystemExit(main())
