"""Independent confusion-matrix arithmetic and archive-ready aggregate report."""
from pathlib import Path
import argparse,json,math
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/'reports'/'hafta06_v456'
SETS=('reference','event_reference','event_b2_reference','profile_reference')

def verify(base=REF,dirs=SETS):
    records=[];summaries=[];counts={};val_count=0;prediction_count=0
    for name in dirs:
        p=base/name
        required=['metrics.csv','predictions.csv','summary.csv','selected_validation.csv','validation_trials.csv','audit.json']
        if not all((p/f).is_file() for f in required):raise FileNotFoundError(f'Incomplete run: {p}')
        m=pd.read_csv(p/'metrics.csv',float_precision='round_trip');pred=pd.read_csv(p/'predictions.csv',float_precision='round_trip');cfg=pd.read_csv(p/'selected_validation.csv');trials=pd.read_csv(p/'validation_trials.csv');assert not m.duplicated(['seed','model']).any();assert not pred.duplicated(['seed','model','minute']).any();assert not cfg.duplicated(['seed','model']).any();assert (cfg.val_fpr<=.05+1e-12).all();assert (trials.fpr<=.05+1e-12).all();assert set(m.seed)=={11,23,42,71,97};assert pred['label'].isin([0,1]).all() and pred['pred'].isin([0,1]).all();assert np.isfinite(pred.score).all();predkeys=set(pred.groupby(['seed','model']).groups);assert predkeys==set(zip(m.seed,m.model));
        for r in m.to_dict('records'):
            q=pred[(pred.seed==r['seed'])&(pred.model==r['model'])];y=q.label.to_numpy();b=q.pred.to_numpy();assert np.array_equal(b,(q.score.to_numpy()>r['threshold']).astype(int));assert len(q)==4043;tn=int(((y==0)&(b==0)).sum());fp=int(((y==0)&(b==1)).sum());fn=int(((y==1)&(b==0)).sum());tp=int(((y==1)&(b==1)).sum());f1=2*tp/(2*tp+fp+fn);fpr=fp/(tn+fp);recall=tp/(tp+fn);precision=tp/max(1,tp+fp);assert (tn+fp,fn+tp)==(3573,470)
            for k,v in [('tn',tn),('fp',fp),('fn',fn),('tp',tp),('f1',f1),('fpr',fpr),('recall',recall),('precision',precision)]:assert math.isclose(r[k],v,rel_tol=1e-9,abs_tol=1e-9),(name,r['model'],r['seed'],k,r[k],v)
            assert bool(r['both_targets'])==(f1>=.8 and fpr<=.05);records.append({'suite':name,'model':r['model'],'seed':r['seed'],'val_f1':r['val_f1'],'val_fpr':r['val_fpr'],'f1':f1,'fpr':fpr,'precision':precision,'recall':recall,'tn':tn,'fp':fp,'fn':fn,'tp':tp,'both_targets':f1>=.8 and fpr<=.05})
        a=pd.read_csv(p/'summary.csv');calc=pd.DataFrame([r for r in records if r['suite']==name]).groupby('model').agg(val_f1=('val_f1','mean'),val_fpr=('val_fpr','mean'),f1=('f1','mean'),fpr=('fpr','mean'),precision=('precision','mean'),recall=('recall','mean'),min_f1=('f1','min'),max_fpr=('fpr','max'),runs=('seed','count'),both_targets=('both_targets','sum')).reset_index();assert set(calc.model)==set(a.model)
        for c in [k for k in calc if k!='model']:assert np.allclose(calc.sort_values('model')[c],a.sort_values('model')[c])
        calc.insert(0,'suite',name)
        summaries.append(calc);val_count+=len(trials);prediction_count+=len(pred);counts[name]={'models':int(m.model.nunique()),'test_runs':len(m),'validation_trials':len(trials),'prediction_rows':len(pred)}
    df=pd.concat(summaries,ignore_index=True);df.to_csv(base/'summary_all.csv',index=False);pd.DataFrame(records).to_csv(base/'recomputed_metrics.csv',index=False);best=df.sort_values(['f1','fpr'],ascending=[False,True]).iloc[0].to_dict();report={'status':'checked','suites':counts,'test_runs':len(records),'prediction_rows':prediction_count,'validation_trials_logged':val_count,'best_retrospective_mean_model':best,'any_mean_both_targets':bool(((df.f1>=.8)&(df.fpr<=.05)).any()),'any_all_five_runs_both_targets':bool((df.both_targets==5).any()),'caveat':'Reused test, weak YAML labels; not independent validation. Different model classes not original B2.'};(base/'verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report,indent=2));return df,report

def figure(df,base):
    import matplotlib;matplotlib.use('Agg');import matplotlib.pyplot as plt
    names=['B0','B2_V4','B2_V5','B2_V5_E','B2+Z_E','L_HGB','B2+L_V6','L_event_ensemble','L_profile_ensemble'];keep=df[df.model.isin(names)].copy();keep['order']=keep.model.map({n:i for i,n in enumerate(names)});keep.sort_values('order',inplace=True);fig,ax=plt.subplots(figsize=(10,5.7));ax.barh(keep.model,100*keep.f1,label='Retrospective F1 (%)');ax.axvline(80,linestyle='--',label='F1 target = 80%');ax.set_xlim(0,100);ax.set_xlabel('F1 (%)');ax.set_title('Organization X | 5 model seeds, weak labels, reused test');ax.invert_yaxis();ax.legend(loc='lower right');fig.tight_layout();fig.savefig(base/'f1_comparison.png',dpi=160);plt.close(fig)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--base',type=Path,default=REF);p.add_argument('--reproduction',action='store_true');a=p.parse_args();base=REF/'reproduction' if a.reproduction and a.base==REF else a.base;d,r=verify(base,('core','event','event_b2','profile') if a.reproduction else SETS);figure(d,base)
