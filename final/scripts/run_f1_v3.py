"""Run V3 using the Organization X archive already present in the full project."""
from pathlib import Path
import subprocess
import sys
import argparse

ROOT=Path(__file__).resolve().parents[1]
EXP=ROOT/'experiments'/'hafta06'
OUT=ROOT/'reports'/'hafta06_f1_v3'/'reproduction'

def main():
    p=argparse.ArgumentParser();p.add_argument('--validation-only',action='store_true');a=p.parse_args()
    archive=ROOT/'datasets'/'harici'/'organization-x.zip'
    if not archive.is_file():raise FileNotFoundError(f'Organization X archive not found: {archive}')
    subprocess.run([sys.executable,str(EXP/'gercek_veri.py'),'--zip',str(archive),'--out',str(OUT),'--prepare-only'],cwd=ROOT,check=True)
    prep=OUT/'hazir_veri'
    args=[sys.executable,str(EXP/'f1_v3.py'),'--events',str(prep/'events.csv'),'--labels',str(prep/'labels.csv'),'--out',str(OUT/'model')]
    if a.validation_only:args.append('--validation-only')
    subprocess.run(args,cwd=ROOT,check=True)
    print('Ciktilar:',OUT/'model')
if __name__=='__main__':main()
