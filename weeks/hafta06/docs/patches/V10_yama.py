
from pathlib import Path
import shutil

backend = Path("backend/fullstack.py")
training = Path("backend/research_training.py")
frontend = Path("frontend/src/pages/ConnectedPages.jsx")

def replace(text, old, new):
    import re

    if text.count(old) == 1:
        return text.replace(old, new, 1)

    lines = old.split("\n")
    pattern = re.escape(lines[0])

    for line in lines[1:]:
        pattern += r"\n[ \t]*" + re.escape(line.lstrip())

    matches = list(re.finditer(pattern, text))

    if len(matches) != 1:
        raise RuntimeError("Kaynak uyumsuz: " + old[:100])

    return re.sub(pattern, lambda m: new, text, count=1)

b = backend.read_text(encoding="utf-8")
t = training.read_text(encoding="utf-8")
f = frontend.read_text(encoding="utf-8")

if "pilot_threshold" in b:
    raise SystemExit("V10 yamasi zaten uygulanmis.")

# 1. PostgreSQL aktarim sayaci
b = replace(
    b,
    """outcome=c.execute(stmt,rows)
            count+=max(0,outcome.rowcount)
        rejected+=len(accepted)-count""",
    """c.execute(stmt,rows)
        count=c.execute(
            select(func.count()).select_from(events).where(
                and_(events.c.workspace_id==user['workspace_id'],
                     events.c.batch_id==bid))
        ).scalar_one()
        rejected+=len(accepted)-count"""
)

helper = '''
def verified_batch_counts(c, wid, rows):
    if not rows:
        return rows
    counts = dict(c.execute(
        select(events.c.batch_id, func.count())
        .where(and_(events.c.workspace_id == wid,
                    events.c.batch_id.in_([r['id'] for r in rows])))
        .group_by(events.c.batch_id)
    ).all())
    for row in rows:
        actual = int(counts.get(row['id'], 0))
        old = int(row['accepted'])
        total = old + int(row['rejected'])
        row['reported_accepted'] = old
        row['reported_rejected'] = row['rejected']
        row['counter_mismatch'] = actual != old
        row['persisted_events'] = actual
        if old < actual <= total:
            row['accepted'] = actual
            row['rejected'] = total - actual
    return rows

'''

b = replace(
    b,
    "@app.get('/api/batches')",
    helper + "@app.get('/api/batches')"
)

b = replace(
    b,
    "    return {'batches':rows,'eventCount':count}",
    """        rows=verified_batch_counts(c,user['workspace_id'],rows)
    return {'batches':rows,'eventCount':count}"""
)

b = replace(
    b,
    "        # Events are stored with canonical UTC timestamps by the ingest path.",
    """        verified_batches=verified_batch_counts(
            c,wid,[dict(r._mapping) for r in batch_rows])
        # Events are stored with canonical UTC timestamps by the ingest path."""
)

b = replace(
    b,
    """'recent_batches':[{'id':r.id,'filename':r.filename,'accepted':r.accepted,
                           'rejected':r.rejected,'created_at':r.created_at} for r in batch_rows],""",
    "'recent_batches':verified_batches,"
)

# 2. Pilot esigi: referans model degistirilmez
t = replace(
    t,
    "def score_persisted_events(records, trusted_model_file, model_origin='unverified_artifact'):",
    """def score_persisted_events(records, trusted_model_file,
                           model_origin='unverified_artifact',
                           b2_threshold_override=None):"""
)

t = replace(
    t,
    """raise ValueError('Unexpected research model version')
    buckets=defaultdict(list)""",
    """raise ValueError('Unexpected research model version')
    if b2_threshold_override is not None:
        threshold=float(b2_threshold_override)
        if not 0 <= threshold <= 1:
            raise ValueError('Invalid B2 threshold')
        model=dict(model)
        model['thresholds']={**model['thresholds'],'B2':threshold}
    buckets=defaultdict(list)"""
)

b = replace(
    b,
    "Literal['reference','route_candidate']='reference'",
    "Literal['reference','route_candidate','pilot_threshold']='reference'"
)

b = replace(
    b,
    "    kind,model_path=next(((kind,path) for kind,path in choices if path.is_file()),(None,None))",
    """    if model_variant=='pilot_threshold':
        choices=[('pilot_offline_reference_posthoc',
                  ROOT/'reports'/'hafta6_quick_pilot'/
                  'offline_reference_model'/'research_week6.joblib')]
    kind,model_path=next(((kind,path) for kind,path in choices if path.is_file()),(None,None))"""
)

b = replace(
    b,
    "result=score_persisted_events(loaded,model_path,model_origin=kind)",
    """result=score_persisted_events(
            loaded,model_path,model_origin=kind,
            b2_threshold_override=0.825 if model_variant=='pilot_threshold' else None)"""
)

b = replace(
    b,
    "    artifact_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest()",
    """    if model_variant=='pilot_threshold':
        result['note']+=' Post-hoc pilot threshold 0.825; not independently validated.'
    artifact_sha256=hashlib.sha256(model_path.read_bytes()).hexdigest()
    decision_key=artifact_sha256
    if model_variant=='pilot_threshold':
        decision_key+='|pilot_threshold_0825'"""
)

b = replace(
    b,
    """f"{user['workspace_id']}|{artifact_sha256}|{alert['minute_start_utc']}|{alert['input_sha256']}" """.strip(),
    """f"{user['workspace_id']}|{decision_key}|{alert['minute_start_utc']}|{alert['input_sha256']}" """.strip()
)

b = replace(
    b,
    "'model_sha256':artifact_sha256,'is_verified_attack':False,",
    """'model_sha256':artifact_sha256,
                       'model_variant':model_variant,'is_verified_attack':False,"""
)

b = replace(
    b,
    "'notes':'','source':'frozen_research_model'}",
    """'notes':'','source':('pilot_threshold_candidate'
                      if model_variant=='pilot_threshold'
                      else 'frozen_research_model')}"""
)

# 3. Gercek rapor dosyalarindan karsilastirma
endpoint = '''
@app.get('/api/research/pilot-comparison')
def pilot_comparison(user=Depends(auth)):
    rows=[]
    missing=[]

    def add(name, scope, f1, fpr):
        rows.append(dict(name=name,scope=scope,
                         f1=float(f1),fpr=float(fpr)))

    try:
        path=ROOT/'reports/hafta06_v456/summary_all.csv'
        with path.open(encoding='utf-8-sig') as stream:
            old=list(csv.DictReader(stream))
        for name in ('L_event_ensemble','B2+L_V6'):
            r=next(x for x in old if x['model']==name)
            add('V6 '+name,'Organization X - etiketli',
                r['f1'],r['fpr'])
    except (OSError,KeyError,ValueError,StopIteration):
        missing.append('V6')

    for group,label in [('reference','Grup 1'),('replica','Grup 2')]:
        try:
            path=ROOT/'reports/hafta06_v9'/group/'consensus.json'
            r=json.loads(path.read_text(encoding='utf-8'))
            add('V9 B2-Consensus','Organization Y '+label,
                r['f1'],r['fpr'])
        except (OSError,KeyError,ValueError):
            missing.append('V9 '+label)

    try:
        path=ROOT/'reports/hafta6_quick_pilot/complete_minute_predictions.csv'
        with path.open(encoding='utf-8-sig') as stream:
            pilot=list(csv.DictReader(stream))
        y=[int(r['label']) for r in pilot]
        assert len(pilot)==8 and sorted(y)==[0]*4+[1]*4
        assert len({r['minute_start_utc'] for r in pilot})==8
        assert {r['scenario'] for r in pilot}==set(SCENARIOS)
        for name,p in [
            ('B2 referans',[int(r['B2_alert']) for r in pilot]),
            ('B2 pilot 0.825',[int(float(r['B2_score'])>0.825)
                               for r in pilot])
        ]:
            tp=sum(a==1 and z==1 for a,z in zip(y,p))
            fp=sum(a==0 and z==1 for a,z in zip(y,p))
            fn=sum(a==1 and z==0 for a,z in zip(y,p))
            add(name,'Locust - 8 pilot dakika',
                2*tp/max(1,2*tp+fp+fn),fp/4)
    except (OSError,KeyError,ValueError,AssertionError):
        missing.append('Locust pilot')

    return {'rows':rows,'missing':missing,
            'independent_validation':False,
            'full_acceptance_passed':False}

'''

b = replace(
    b,
    "@app.get('/api/models')",
    endpoint + "@app.get('/api/models')"
)

# 4. React model secimi
f = replace(
    f,
    '<option value="route_candidate">Deneysel: ardışık rota geçişi M3 adayı</option>',
    '''<option value="route_candidate">Deneysel: ardışık rota geçişi M3 adayı</option>
   <option value="pilot_threshold">V10 pilot: B2 eşik 0,825</option>'''
)

f = replace(
    f,
    "{modelVariant==='route_candidate'&&",
    """{modelVariant==='pilot_threshold'&&<Notice warn>Pilot sonuçları görüldükten sonra belirlenen 0,825 eşik. Bağımsız doğrulama değildir. Referans model ve geçmiş alarmlar korunur.</Notice>}
  {modelVariant==='route_candidate'&&"""
)

component = '''
function PilotComparison({app}){
 const [report,setReport]=useState(null);
 const [error,setError]=useState('');
 useEffect(()=>{
   if(!app.connected)return;
   let active=true;
   apiRequest('/research/pilot-comparison')
     .then(r=>{if(active)setReport(r)})
     .catch(e=>{if(active)setError(e.message)});
   return ()=>{active=false};
 },[app.connected]);
 if(!app.connected)return null;
 return <Card className="space-top"
   title="V6 / V9 / Locust pilot karşılaştırması">
   <Notice warn>Farklı veri kaynakları ve yöntemler.
   Pilot eşik sonucu bağımsız test değildir.
   Tam Locust kabulü ertelenmiştir.</Notice>
   {error&&<Notice warn>{error}</Notice>}
   {report&&<>
   <div className="table-scroll">
   <table className="data-table">
   <thead><tr><th>Model</th><th>Veri</th><th>F1</th>
   <th>FPR</th><th>Sayısal hedef</th></tr></thead>
   <tbody>{report.rows.map((r,i)=><tr key={i}>
   <td>{r.name}</td><td>{r.scope}</td>
   <td>{(r.f1*100).toFixed(2)}%</td>
   <td>{(r.fpr*100).toFixed(2)}%</td>
   <td>{r.f1>=0.8&&r.fpr<=0.05?'Sağlandı':'Eksik'}</td>
   </tr>)}</tbody></table></div>
   {!!report.missing.length&&<Notice warn>
   Bulunamayan rapor: {report.missing.join(', ')}
   </Notice>}
   </>}
 </Card>;
}

'''

f = replace(
    f,
    "export function SourcesPage({app}){",
    component + "export function SourcesPage({app}){"
)

f = replace(
    f,
    '<Card className="space-top" title="Yüklenen kayıtları M1–M4 ile analiz et"',
    '<PilotComparison app={app}/>\n <Card className="space-top" title="Yüklenen kayıtları M1–M4 ile analiz et"'
)

# 5. Sozdizimi kontrolu, yedekleme ve kaydetme
compile(b, str(backend), "exec")
compile(t, str(training), "exec")

backup = Path("v10_backup")
if backup.exists():
    raise SystemExit("v10_backup mevcut. Once yedegi kontrol edin.")

for path in (backend, training, frontend):
    destination = backup / path
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, destination)

for path, content in [
    (backend, b),
    (training, t),
    (frontend, f)
]:
    path.write_text(content, encoding="utf-8")
    print("Guncellendi:", path)

print("V10 pilot yamasi uygulandi.")
print("Orijinal dosyalar: v10_backup")
print("Veritabani ve model dosyalari degistirilmedi.")
