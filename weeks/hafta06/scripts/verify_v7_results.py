"""Independent arithmetic/chronology checks on completed V7 diagnostic outputs."""
from pathlib import Path
import argparse,json,math
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument('--dir',type=Path,default=ROOT/'reports'/'hafta06_v7'/'reference');a=p.parse_args();r=a.dir
    m=pd.read_csv(r/'metrics.csv');pred=pd.read_csv(r/'predictions.csv');tr=pd.read_csv(r/'calibration_trials.csv');audit=json.loads((r/'audit.json').read_text());rows=[]
    assert len(m)==len(pred.groupby(['fold','model'])) and not pred.duplicated(['fold','model','minute']).any()
    assert set(pred.label.unique())<= {0,1} and set(pred.pred.unique())<= {0,1}
    if 'original_test_start_utc' in audit:assert (pd.to_datetime(pred.minute,utc=True)<pd.Timestamp(audit['original_test_start_utc'])).all()
    assert (tr.fpr<=.05+1e-12).all()
    for (fold,model),g in pred.groupby(['fold','model']):
        s=m[(m.fold==fold)&(m.model==model)].iloc[0];tn=int(((g.label==0)&(g.pred==0)).sum());fp=int(((g.label==0)&(g.pred==1)).sum());fn=int(((g.label==1)&(g.pred==0)).sum());tp=int(((g.label==1)&(g.pred==1)).sum());f1=2*tp/max(1,2*tp+fp+fn);fpr=fp/(tn+fp);recall=tp/(tp+fn);precision=tp/max(1,tp+fp)
        assert all(int(s[k])==v for k,v in [('tn',tn),('fp',fp),('fn',fn),('tp',tp)])
        assert all(math.isclose(float(s[k]),v,rel_tol=1e-9,abs_tol=1e-12) for k,v in [('f1',f1),('fpr',fpr),('recall',recall),('precision',precision)])
        assert bool(s.both_targets)==(f1>=.8 and fpr<=.05)
        # CSV round-trip may round tied scores. Confirm decisions by counts and boundary tolerance.
        assert not ((g.pred==1)&(g.score<float(s.threshold)-1e-12)).any() and not ((g.pred==0)&(g.score>float(s.threshold)+1e-12)).any()
        rows.append(dict(fold=int(fold),model=model,tn=tn,fp=fp,fn=fn,tp=tp,f1=f1,fpr=fpr,recall=recall,precision=precision))
    pd.DataFrame(rows).to_csv(r/'recomputed_metrics.csv',index=False)
    report={'prediction_rows':len(pred),'model_fold_tests':len(m),'calibration_candidates':len(tr),'fpr_constraint_checked':True,'all_metrics_recomputed':True,'original_test_exclusion_checked': 'original_test_start_utc' in audit,'both_targets_count':int(m.both_targets.sum()),'scope':'Arithmetic and chronology; no independent verification of source labels or new external data.'}
    (r/'verification.json').write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':main()
