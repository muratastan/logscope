"""Server-owned, independently tested controlled-HTTP model gate."""
import hashlib,json
from pathlib import Path

def read_acceptance(root):
    try:
        return json.loads((Path(root)/'reports/hafta07_10/v11/acceptance.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return {}

def accepted_artifact(root):
    root=Path(root);r=read_acceptance(root)
    p=root/'models/hafta7_v11/research_week6.joblib'
    try:
        import sklearn,numpy,joblib
        m=r['test_metrics']
        tp,fp,fn,tn=(int(m[k]) for k in ('tp','fp','fn','tn'))
        if min(tp,fp,fn,tn)<0 or not tp+fn or not tn+fp:
            return None
        gate=r['data_gate']
        valid=(r['status']=='PASS_CONTROLLED_HTTP' and gate['passed'] is True
            and gate['events_verified_in_jsonl']>=120000 and gate['usable_windows']>=1200
            and len(gate['seeds'])==5 and len(gate['scenarios'])==8
            and 2*tp/(2*tp+fp+fn)>=.8 and fp/(fp+tn)<=.05
            and r['v10_comparison']['status']=='COMPLETE'
            and r['runtime']=={'scikit_learn':sklearn.__version__,'numpy':numpy.__version__,'joblib':joblib.__version__}
            and p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==r['artifact_sha256'])
        return p if valid else None
    except (OSError,KeyError,TypeError,ValueError,ZeroDivisionError):
        return None
