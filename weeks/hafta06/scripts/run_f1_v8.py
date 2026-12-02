"""Reproduce V8 experiments using the original, checksum-verified Y archive."""
from pathlib import Path
import argparse,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser();p.add_argument('--suite',choices=['all','transfer','replication','behavior','response'],default='all');p.add_argument('--archive',type=Path,default=ROOT/'datasets'/'harici'/'organization-y.zip');p.add_argument('--frozen-model',type=Path,default=ROOT/'reports'/'hafta06_v7'/'reference'/'frozen_portable_hgb.joblib');p.add_argument('--workers',type=int,default=4);p.add_argument('--seeds',nargs='+',type=int,default=[42,7,19,31,61]);a=p.parse_args();out=ROOT/'reports'/'hafta06_v8'/'reproduction';out.mkdir(parents=True,exist_ok=True)
    if not a.archive.is_file():raise FileNotFoundError('Copy the original organization-y.zip into datasets/harici, or pass --archive PATH. Do not extract it.')
    def call(script,*args):subprocess.run([sys.executable,str(ROOT/'scripts'/script),*map(str,args)],cwd=ROOT,check=True)
    if a.suite in ('all','transfer'):call('run_organization_y_v8.py','--archive',a.archive,'--model',a.frozen_model,'--workers',a.workers,'--out',out/'transfer')
    if a.suite!='transfer':
        # Keep the local raw-URI canonical data outside report and source export directories.
        canonical=ROOT/'datasets'/'harici'/'organization-y-cohort-local.csv';call('prepare_y_v8_cohort.py','--archive',a.archive,'--out',canonical)
        if a.suite in ('all','replication'):call('run_f1_v7.py','--canonical',canonical,'--provenance','Organization Y verified archive; four smallest complete virtual hosts, adapted YAML weak labels','--out',out/'y_replication');call('verify_v7_results.py','--dir',out/'y_replication')
        for kind in ('behavior','response'):
            if a.suite in ('all',kind):call(f'run_y_{kind}_v8.py','--canonical',canonical,'--out',out/kind,'--seeds',*a.seeds)
    if a.suite!='replication':call('verify_v8_results.py','--root',out)
    print('Outputs:',out)
if __name__=='__main__':main()
