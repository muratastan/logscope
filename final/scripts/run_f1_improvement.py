"""Run the retrospective Organization X F1 improvement experiment."""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / 'experiments' / 'hafta06'
OUT = ROOT / 'reports' / 'hafta06_f1_v2' / 'reproduction'


def main():
    subprocess.run([sys.executable, str(EXP / 'gercek_veri.py'), '--zip', str(ROOT / 'datasets' / 'harici' / 'organization-x.zip'), '--out', str(OUT), '--prepare-only'], cwd=ROOT, check=True)
    prep = OUT / 'hazir_veri'
    subprocess.run([sys.executable, str(EXP / 'iyilestirme.py'), '--events', str(prep / 'events.csv'), '--labels', str(prep / 'labels.csv'), '--out', str(OUT / 'model')], cwd=ROOT, check=True)
    print('Ciktilar:', OUT / 'model')


if __name__ == '__main__':
    main()
