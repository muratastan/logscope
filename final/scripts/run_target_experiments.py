"""Reproduce the December research experiments without replacing deployed models."""
from pathlib import Path
import argparse
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
EXPERIMENT = ROOT / 'experiments' / 'hafta06'
DATA = ROOT / 'datasets'
REPORT = ROOT / 'reports' / 'hafta06_hedef_odakli'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=['simulasyon', 'gercek', 'ikisi'])
    parser.add_argument('--prepare-only', action='store_true', help='Only prepare external data; valid with gercek')
    args = parser.parse_args()
    if args.prepare_only and args.mode != 'gercek':
        parser.error('--prepare-only is only valid with gercek')
    if args.mode in ('simulasyon', 'ikisi'):
        subprocess.run([sys.executable, str(EXPERIMENT / 'hedef_deney.py'), '--mode', 'offline',
                        '--events', str(DATA / 'ana' / 'logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl'),
                        '--labels', str(DATA / 'ana' / 'logscope_ana_dakika_etiketleri.csv'),
                        '--out', str(REPORT / 'tekrar_simulasyon')], cwd=ROOT, check=True)
    if args.mode in ('gercek', 'ikisi'):
        cmd = [sys.executable, str(EXPERIMENT / 'gercek_veri.py'), '--zip',
               str(DATA / 'harici' / 'organization-x.zip'), '--out', str(REPORT / 'tekrar_organization_x')]
        if args.prepare_only:
            cmd.append('--prepare-only')
        subprocess.run(cmd, cwd=ROOT, check=True)
    print('Ciktilar:', REPORT)


if __name__ == '__main__':
    main()
