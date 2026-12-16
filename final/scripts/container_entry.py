"""Build the PostgreSQL connection URI without revealing/incorrectly escaping passwords."""
import os,sys
from urllib.parse import quote

def main():
    password=os.environ.get('LOGSCOPE_DB_PASSWORD','')
    if not password or password.startswith('change_this_'):
        raise SystemExit('Set the private PostgreSQL password in .env')
    os.environ['LOGSCOPE_DATABASE_URL']='postgresql+psycopg://logscope_dev:'+quote(password,safe='')+'@postgres:5432/logscope'
    if len(sys.argv)>1 and sys.argv[1]=='worker':
        from scripts.analysis_worker import main as run
        run()
    else:
        import uvicorn
        uvicorn.run('backend.fullstack:app',host='0.0.0.0',port=8000,log_level='info')
if __name__=='__main__':main()
