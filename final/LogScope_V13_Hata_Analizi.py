"""V13 calibration error audit: local Organization X archive, no raw data export."""
import argparse
import gzip
import hashlib
import json
import sys
import zipfile
from collections import defaultdict, Counter
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import yaml

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project', type=Path, default=Path.cwd())
    ap.add_argument('--run-dir', type=Path, default=Path('reports/model_uyumluluk/v13_pilot'))
    ap.add_argument('--out', type=Path, default=Path('reports/model_uyumluluk/v13_error_audit'))
    a = ap.parse_args()
    root = a.project.resolve()
    run = root / a.run_dir
    out = root / a.out
    if out.exists() and any(out.iterdir()):
        raise SystemExit('Output directory is not empty; choose a new --out.')
    manifest = json.loads((run/'frozen_manifest.json').read_text(encoding='utf-8'))
    archive = root/'datasets/harici/organization-x.zip'
    with archive.open('rb') as f:
        actual = hashlib.file_digest(f,'sha256').hexdigest()
    if actual != manifest['source']['archive_sha256']:
        raise SystemExit('Archive SHA256 does not match V13 manifest.')
    p = pd.read_csv(run/'predictions.csv')
    if p.seed.nunique()!=1 or p.seed.iloc[0]!=42:
        raise SystemExit('Expected the seed-42 pilot only.')
    if p.duplicated(['minute','model']).any() or p.groupby('minute').label.nunique().max()!=1:
        raise SystemExit('Duplicate predictions or contradictory labels.')
    if set(p.model)!=set(manifest['conditions']):
        raise SystemExit('Missing or unexpected model.')
    d = p.pivot(index='minute',columns='model',values='prediction').sort_index()
    y = p.groupby('minute').label.first().reindex(d.index)
    if d.isna().any().any() or not d.isin([0,1]).all().all() or not y.isin([0,1]).all():
        raise SystemExit('Invalid or incomplete binary predictions.')
    if len(d)!=manifest['split_counts']['calibration']['windows'] or int(y.sum())!=manifest['split_counts']['calibration']['positive']:
        raise SystemExit('Prediction scope mismatch.')
    sys.path.insert(0,str(root/'experiments/hafta06'))
    import gercek_veri as parser
    # Match the original preparation: same archive, same parser, same rules.
    # Only counts and category names leave this function. No request text is saved.
    keys = set(d.index)
    bins = {k: {'requests':0,'positive_events':0,'4xx':0,'5xx':0,
                'routes':set(),'clients':set(),'types':Counter()} for k in keys}
    with zipfile.ZipFile(archive) as z:
        members = [n for n in z.namelist() if parser.ACCESS.search(n)]
        truth = [n for n in z.namelist() if n.endswith('/ground-truth/organization-x.yaml')]
        if not members or len(truth)!=1:
            raise SystemExit('Unexpected archive layout.')
        rules = [r for r in yaml.safe_load(z.read(truth[0]))
                 if r['id'] not in ('bruteforce_login_server_attempt','unkown_sync')]
        for name in sorted(members):
            blob = z.read(name)
            if name.endswith('.gz'):
                blob = gzip.decompress(blob)
            for line in blob.decode('utf-8',errors='replace').splitlines():
                match = parser.LOG.match(line)
                if not match:
                    continue
                ip, ts, req, status, size, ref, ua = match.groups()
                status = int(status)
                fields = req.split(' ')
                method = fields[0] if len(fields)>=2 else ''
                target = ' '.join(fields[1:-1]) if len(fields)>=3 and fields[-1].startswith('HTTP/') else ' '.join(fields[1:])
                if not method or not target or not 100<=status<=599:
                    continue
                try:
                    t = datetime.strptime(ts,'%d/%b/%Y:%H:%M:%S %z').astimezone(timezone.utc)
                except ValueError:
                    continue
                key = t.replace(second=0,microsecond=0).isoformat()
                if key not in bins:
                    continue
                b = bins[key]
                b['requests'] += 1
                b['4xx'] += int(400<=status<500)
                b['5xx'] += int(500<=status<600)
                b['routes'].add(parser.route_template(target))
                b['clients'].add(parser.digest(ip+'\0'+ua))
                hit = {r['ground_truth_label'] for r in rules
                       if parser.matches(r,method,status,ua,line.lower())}
                b['positive_events'] += bool(hit)
                b['types'].update(hit)
    bad = [k for k,b in bins.items() if not b['requests'] or bool(b['positive_events'])!=bool(y.loc[k])]
    if bad:
        raise SystemExit(f'Reconstructed labels disagree on {len(bad)} windows. No results written.')
    types = sorted({c for b in bins.values() for c in b['types']})
    any_alarm = d.astype(bool).any(axis=1)
    category_rows = []
    for c in types:
        mask = pd.Series([c in bins[k]['types'] for k in d.index],index=d.index)
        n = int(mask.sum())
        for model in [*d.columns,'ANY_OF_13']:
            alarm = any_alarm if model=='ANY_OF_13' else d[model].astype(bool)
            hits = int((mask & alarm).sum())
            category_rows.append({'rule_label':c,'model':model,'positive_windows':n,
                                  'detected':hits,'missed':n-hits,'recall':hits/n,
                                  'rule_positive_events':sum(b['types'][c] for b in bins.values())})
    rows = []
    for k,b in bins.items():
        if y.loc[k]:
            group = 'A0_detected' if d.loc[k,'A0_RobustZ'] else ('other_model_detected' if any_alarm.loc[k] else 'all_models_missed')
        else:
            group = 'any_false_alarm' if any_alarm.loc[k] else 'all_normal'
        rows.append({'minute_utc':k,'label':int(y.loc[k]),'group':group,
                     'requests':b['requests'],'positive_events':b['positive_events'],
                     'distinct_routes':len(b['routes']),'distinct_client_proxies':len(b['clients']),
                     '4xx_rate':b['4xx']/b['requests'],'5xx_rate':b['5xx']/b['requests'],
                     'rule_labels':'|'.join(sorted(b['types'])),
                     'alarms':int(d.loc[k].sum())})
    f = pd.DataFrame(rows).sort_values('minute_utc')
    cat = pd.DataFrame(category_rows)
    summary = f.groupby('group').agg(windows=('label','size'),
        median_requests=('requests','median'),median_positive_events=('positive_events','median'),
        median_distinct_routes=('distinct_routes','median'),median_client_proxies=('distinct_client_proxies','median'),
        mean_4xx_rate=('4xx_rate','mean'),mean_5xx_rate=('5xx_rate','mean')).reset_index()
    out.mkdir(parents=True,exist_ok=True)
    cat.to_csv(out/'category_recall.csv',index=False)
    f.to_csv(out/'window_error_details.csv',index=False)
    summary.to_csv(out/'error_group_summary.csv',index=False)
    report = {'scope':'V13 calibration, seed 42; descriptive posthoc only',
              'archive_sha256':actual,'windows':len(d),'label_reconstruction_matches':True,
              'all_models_missed':int((y.astype(bool)&~any_alarm).sum()),
              'limitations':['YAML weak labels; not independently confirmed attacks.',
                             'Multiple categories may occur in one window; category counts overlap.',
                             'Client proxies are not authenticated users.',
                             'No raw IP, URI, query, user-agent or session identifiers exported.',
                             'This audit does not train or select a production model.']}
    (out/'audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('AUDIT_OK', json.dumps(report,ensure_ascii=False))
    print('\nCategory coverage (any existing model):')
    print(cat[cat.model=='ANY_OF_13'][['rule_label','positive_windows','detected','missed','recall']].to_string(index=False))
    print('\nError groups:')
    print(summary.round(3).to_string(index=False))
    print('\nResults:',out)
if __name__=='__main__':
    main()
