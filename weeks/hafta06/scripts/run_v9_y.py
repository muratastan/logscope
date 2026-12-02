"""Reproduce V9 on predeclared complete-vhost cohorts; raw URI CSV stays temporary."""
from pathlib import Path
import argparse,subprocess,sys,tempfile,shutil
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument('--archive',type=Path,default=ROOT/'datasets/harici/organization-y.zip');p.add_argument('--suite',choices=['all','reference','replica','replica_behavior','transfer'],default='all');p.add_argument('--out',type=Path,default=ROOT/'reports/hafta06_v9/reproduction');a=p.parse_args();archive=a.archive.resolve();out=a.out.resolve()
    if not archive.is_file():raise SystemExit('Place your original organization-y.zip under datasets/harici or use --archive')
    def invoke(script,*args):subprocess.run([sys.executable,str(ROOT/'scripts'/script),*map(str,args)],cwd=ROOT,check=True)
    with tempfile.TemporaryDirectory(prefix='logscope_y_v9_') as temp:
        for name,skip in [('reference',0),('replica',4)]:
            if a.suite not in ('all','transfer',name) and not(name=='replica' and a.suite=='replica_behavior'):continue
            csv=Path(temp)/f'{name}.csv';target=out/name;target.mkdir(parents=True,exist_ok=True)
            invoke('prepare_y_v8_cohort.py','--archive',archive,'--skip-hosts',skip,'--hosts',4,'--out',csv)
            shutil.copyfile(csv.with_suffix('.audit.json'),target/'cohort_audit.json')
            if a.suite not in ('replica_behavior','transfer'):
                invoke('run_f1_v9.py','--canonical',csv,'--out',target);invoke('verify_v9_consensus.py',target)
            if name=='replica' and a.suite in ('all','replica_behavior'):
                invoke('run_y_behavior_v8.py','--canonical',csv,'--out',out/'replica_behavior')
        if a.suite in ('all','transfer'):
            invoke('run_v9_frozen_transfer.py','--reference',Path(temp)/'reference.csv','--replica',Path(temp)/'replica.csv','--out',out/'frozen_transfer')
if __name__=='__main__':main()
