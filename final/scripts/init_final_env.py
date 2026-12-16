"""Create private local configuration only for a fresh installation."""
from pathlib import Path
import secrets
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=ROOT/'.env'
    if p.exists():
        print('Existing .env kept unchanged.');return
    s=(ROOT/'.env.example').read_text(encoding='utf-8-sig')
    for a in ('change_this_local_database_password','change_this_local_demo_password','change_this_django_local_secret_key'):
        s=s.replace(a,secrets.token_hex(24))
    s=s.replace('LOGSCOPE_USE_POSTGRES=0','LOGSCOPE_USE_POSTGRES=1')
    s+='\nLOGSCOPE_AUTO_ANALYZE=0\nLOGSCOPE_WORKER_MODEL=reference\nLOGSCOPE_SKLEARN_VERSION=1.8.0\nLOGSCOPE_NUMPY_VERSION=2.3.5\nLOGSCOPE_JOBLIB_VERSION=1.5.3\n'
    with p.open('x',encoding='utf-8') as f:f.write(s)
    try:p.chmod(0o600)
    except OSError:pass
    print('Private .env created. Use LOGSCOPE_DEMO_PASSWORD for local login. Never share it.')
if __name__=='__main__':main()
