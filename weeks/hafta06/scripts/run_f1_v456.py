"""Reproduce all V4-V6 and additional Organization X experiments."""
from pathlib import Path
import argparse,subprocess,sys,os
ROOT=Path(__file__).resolve().parents[1]
EXP=ROOT/'experiments'/'hafta06'
OUT=ROOT/'reports'/'hafta06_v456'/'reproduction'
SUITES={'core':('f1_v456.py','core'),'event':('f1_event_v6.py','event'),'event-b2':('f1_event_b2.py','event_b2'),'profile':('f1_v6_profiles.py','profile')}
def main():
    p=argparse.ArgumentParser();p.add_argument('--validation-only',action='store_true');p.add_argument('--seeds',type=int,nargs='+',default=[42,11,23,71,97]);p.add_argument('--out',type=Path,default=OUT);p.add_argument('--suite',choices=['all',*SUITES],default='all');a=p.parse_args();out=a.out.resolve();archive=ROOT/'datasets'/'harici'/'organization-x.zip'
    if not archive.is_file():raise FileNotFoundError(archive)
    try:import catboost,lightgbm
    except ImportError:raise SystemExit('Install requirements-v456.txt with the same Python interpreter first.')
    env=dict(os.environ,OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1');subprocess.run([sys.executable,str(EXP/'gercek_veri.py'),'--zip',str(archive),'--out',str(out),'--prepare-only'],cwd=ROOT,check=True,env=env)
    prep=out/'hazir_veri'
    for name in (SUITES if a.suite=='all' else [a.suite]):
        script,subdir=SUITES[name];args=[sys.executable,str(EXP/script),'--archive',str(archive),'--events',str(prep/'events.csv'),'--labels',str(prep/'labels.csv'),'--out',str(out/subdir),'--seeds',*map(str,a.seeds)]
        if a.validation_only:args.append('--validation-only')
        print('Calistiriliyor:',name,flush=True);subprocess.run(args,cwd=ROOT,check=True,env=env)
    print('Ciktilar:',out)
if __name__=='__main__':main()
