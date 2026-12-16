"""Export label-free 1-minute feature rows from main JSONL with train-only priors."""
from __future__ import annotations
import argparse
import csv
from pathlib import Path
from backend.research_training import load_events,build_windows,FEATURES


def export(jsonl,labels,out):
    buckets,label_index,_=load_events(jsonl,labels)
    windows,features,_=build_windows(buckets,label_index)
    target=Path(out);target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('w',newline='',encoding='utf-8') as fh:
        writer=csv.writer(fh)
        writer.writerow(['minute_start_utc',*FEATURES])
        for row,values in zip(windows,features):
            writer.writerow([row['minute'],*(round(float(value),6) for value in values)])
    return {'feature_table':str(target),'minute_rows':len(windows),'feature_columns':len(FEATURES),
            'ground_truth_and_scenario_in_feature_csv':False}


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--jsonl',default='datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl')
    p.add_argument('--labels',default='datasets/ana/logscope_ana_dakika_etiketleri.csv')
    p.add_argument('--out',default='datasets/ana/logscope_ana_1200_pencere_ozellikleri.csv')
    a=p.parse_args()
    print(export(a.jsonl,a.labels,a.out))

if __name__=='__main__':main()
