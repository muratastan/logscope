from pathlib import Path
import io,tarfile,subprocess,sys,json
ROOT=Path(__file__).resolve().parents[1]
def test_documented_biblio_format_smoke(tmp_path):
    archive=tmp_path/'fixture.tar.gz';out=tmp_path/'report.json'
    with tarfile.open(archive,'w:gz') as z:
        for day in range(1,7):
            for ext,label in [('cl',0),('att',1)]:
                data=''.join(f'[01-{day:02d}-A{i+label*1000:06d}]\tGET\t'+('/example' if not label else '/example/12345?x=abc')+f'\tHTTP/1.1\t200\t{100+i+label*1000}\n' for i in range(30)).encode()
                m=tarfile.TarInfo(f'{ext}/biblio-2017-01-{day:02d}.{ext}');m.size=len(data);z.addfile(m,io.BytesIO(data))
    subprocess.run([sys.executable,str(ROOT/'scripts'/'run_biblio_requests.py'),'--archive',str(archive),'--out',str(out)],check=True,capture_output=True,text=True)
    r=json.loads(out.read_text());assert r['evaluation_grain'].startswith('HTTP request');assert r['validation']['fpr']<=.05;assert r['train_counts']==[90,90];assert r['test']['tp']+r['test']['fn']==60
