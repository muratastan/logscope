"""Reproducible Week 6 training, ablation and Week 7 unlabeled scoring CLI."""
from __future__ import annotations
import argparse
import json
from backend.research_training import train_and_report,predict_unlabeled


def main():
    p=argparse.ArgumentParser(description='Research-only log model fit/validation/test')
    p.add_argument('--jsonl',required=True,help='Privacy-safe HTTP JSONL')
    p.add_argument('--manifest',help='Separate minute label CSV (for training/evaluation)')
    p.add_argument('--model',help='Locally trained .joblib (for inference, no fitting)')
    p.add_argument('--out',default='reports/hafta6',help='Output directory for training/evaluation')
    p.add_argument('--models-out',default='models/hafta6')
    p.add_argument('--seed',type=int,default=42)
    p.add_argument('--transition-candidate',action='store_true',
                   help='Experimental route-transition M3 candidate: use separate report/model dirs and new independent test')
    p.add_argument('--score-out',default='reports/hafta7/unlabeled_scores.csv')
    a=p.parse_args()
    if bool(a.manifest)==bool(a.model):
        p.error('Choose exactly one: --manifest for training or --model for frozen inference')
    if a.manifest:
        if a.transition_candidate and (a.models_out=='models/hafta6' or a.out=='reports/hafta6'):
            p.error('Experimental candidate requires explicit --out and --models-out to protect the reference artifact')
        report=train_and_report(a.jsonl,a.manifest,a.out,a.models_out,seed=a.seed,
                                transition_candidate=a.transition_candidate)
        print(json.dumps({'dataset_origin':report['dataset_origin'],
                          'data':report['data'],'results_test_only':report['results_test_only'],
                          'comparison':report['comparison'],'out':a.out,'models_out':a.models_out},
                         indent=2,ensure_ascii=False))
    else:
        print(json.dumps(predict_unlabeled(a.jsonl,a.model,a.score_out),ensure_ascii=False,indent=2))


if __name__=='__main__':main()
