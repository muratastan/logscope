
from pathlib import Path
from datetime import datetime
import shutil

root = Path.cwd()

paths = {
    "backend": root / "backend/fullstack.py",
    "app": root / "frontend/src/App.jsx",
    "connected": root / "frontend/src/pages/ConnectedPages.jsx",
    "pages": root / "frontend/src/pages/Pages.jsx",
    "layout": root / "frontend/src/components/Layout.jsx",
    "shared": root / "frontend/src/components/AnalysisShared.jsx"
}

for key, path in paths.items():
    if key != "shared" and not path.is_file():
        raise SystemExit(f"Dosya bulunamadi: {path}")

if paths["shared"].exists():
    raise SystemExit("Bu yama daha once uygulanmis olabilir.")

def replace(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("Kaynak uyumsuz: " + old[:100])
    return s.replace(old, new, 1)

def replace_function(s, name, next_name, body):
    start = s.index("export function " + name + "(")
    end = s.index("export function " + next_name + "(", start)
    return s[:start] + body.strip() + "\n\n" + s[end:]

b = paths["backend"].read_text(encoding="utf-8-sig")
a = paths["app"].read_text(encoding="utf-8-sig")
c = paths["connected"].read_text(encoding="utf-8-sig")
p = paths["pages"].read_text(encoding="utf-8-sig")
l = paths["layout"].read_text(encoding="utf-8-sig")

# 1. Kaydedilmiş son analizi PostgreSQL'den oku.

backend_addition = '''
@app.get('/api/ingested/latest-trained')
def latest_trained_analysis(user=Depends(auth)):
    wid=user['workspace_id']
    with engine.connect() as conn:
        query=select(event_analyses).where(and_(
            event_analyses.c.workspace_id==wid,
            event_analyses.c.result_json.like(
                '%frozen_model_unlabeled_inference%'
            )
        )).order_by(event_analyses.c.id.desc())

        for row in conn.execute(query).mappings():
            result=json.loads(row['result_json'])

            if result.get('mode')!='frozen_model_unlabeled_inference':
                continue

            scope=events.c.workspace_id==wid
            batch_id=result.get('batch_filter_id')

            if batch_id is not None:
                scope=and_(scope,events.c.batch_id==batch_id)

            current_count=conn.execute(
                select(func.count()).select_from(events).where(scope)
            ).scalar_one()

            return {
                'ready':True,
                'analysis_id':row['id'],
                'created_at':row['created_at'],
                'stale':current_count!=result['data']['events'],
                'current_event_count':current_count,
                'result':result
            }

    return {'ready':False}


@app.get('/api/export/trained.csv')
def export_latest_trained(user=Depends(auth)):
    saved=latest_trained_analysis(user)

    if not saved['ready']:
        raise HTTPException(404,'Kaydedilmiş model analizi yok')

    result=saved['result']
    rows=[
        {
            **item,
            'analysis_id':saved['analysis_id'],
            'model_origin':result['model_origin'],
            'batch_filter_id':result.get('batch_filter_id'),
            'stale':saved['stale']
        }
        for item in result['alarms']
    ]

    return csv_return(rows,[
        'analysis_id','model_origin','batch_filter_id',
        'minute_start_utc','representative_route',
        'requests','b2_score','b2_threshold',
        'm1','m2','m3','reason','stale'
    ],'logscope_son_model_analizi.csv')


@app.get('/api/export/imported-traffic.csv')
def export_imported_traffic(user=Depends(auth)):
    data=_traffic_windows_compute('Tümü',2400,None,user)

    if not data['points']:
        raise HTTPException(404,'Yüklenmiş HTTP kaydı yok')

    if sum(x['requests'] for x in data['points'])!=data['total_events']:
        raise HTTPException(413,'Dakika sınırı aşıldı; eksik CSV oluşturulmadı')

    rows=[
        {**point,'source':'uploaded_jsonl'}
        for point in data['points']
    ]

    return csv_return(rows,[
        'ts','requests','errors','count_4xx','count_5xx',
        'p50_ms','p95_ms','distinct_sessions',
        'route_diversity','source'
    ],'logscope_yuklenen_trafik.csv')


'''

b = replace(
    b,
    "@app.get('/api/ingested/analyses')",
    backend_addition + "@app.get('/api/ingested/analyses')"
)

# 2. React ortak uygulama durumuna kaydedilmiş analizi ekle.

a = replace(
    a,
    "'/traffic/windows','/data-quality'];",
    "'/traffic/windows','/data-quality','/ingested/latest-trained'];"
)

a = replace(
    a,
    "dashboard:board||d.dashboard,",
    """dashboard:board||d.dashboard,
    trainedAnalysis:get(13)
      ? (get(13).ready
        ? {...get(13).result,
           analysis_id:get(13).analysis_id,
           created_at:get(13).created_at,
           stale:get(13).stale}
        : null)
      : d.trainedAnalysis,
    analysisLoadError:ans[13].status==='rejected'
      ? String(ans[13].reason?.message||ans[13].reason)
      : null,"""
)

a = replace(
    a,
    "setData(d=>({...d,trainedAnalysis:res.result}));",
    """setData(d=>({...d,trainedAnalysis:{
       ...res.result,analysis_id:res.analysis_id,
       created_at:new Date().toISOString(),stale:false
    }}));"""
)

a = replace(
    a,
    "<ProductLayout page={page}",
    "<ProductLayout app={app} page={page}"
)

# 3. Bütün ekranlarda kullanılan ortak analiz bileşeni.

shared = r'''
import React from 'react';
import {Card,KPI,Notice,Empty} from './Common';
import {numeric,formatTime} from '../data';

export function evidenceOf(alarm){
    try{
        return typeof alarm.evidence==='string'
            ? JSON.parse(alarm.evidence)
            : alarm.evidence||{};
    }catch{return {}}
}

export function modelName(origin){
    return ({
        pilot_offline_reference_posthoc:'V10 pilot B2',
        offline_main_5seed:'Referans B2 – ana simülasyon',
        offline_previous_1seed:'Referans B2 – önceki simülasyon',
        experimental_route_candidate_offline:'Deneysel rota modeli',
        local_locust_declared:'Yerel Locust modeli'
    })[origin]||origin||'Belirtilmedi';
}

export function alarmSource(alarm){
    const ev=evidenceOf(alarm);

    if(alarm.source==='demo')return 'Sentetik demo';

    if(ev.model_origin==='pilot_offline_reference_posthoc'
        ||alarm.source==='pilot_threshold_candidate'){
        return 'V10 pilot B2';
    }

    if(ev.model_origin)return modelName(ev.model_origin);

    if(alarm.source==='frozen_research_model'){
        return 'Donmuş referans model';
    }

    return alarm.source||'Diğer deney';
}

function evidenceKey(origin,item){
    return [
        origin,item.input_sha256,item.minute_start_utc,
        Number(item.b2_threshold),Number(item.b2_score)
    ].join('|');
}

export function latestAlarmRecords(app){
    const r=app.trainedAnalysis;
    if(!r)return [];

    const keys=new Set((r.alarms||[]).map(
        item=>evidenceKey(r.model_origin,item)
    ));

    return (app.alarms||[]).filter(alarm=>{
        const ev=evidenceOf(alarm);
        return Boolean(ev.input_sha256)
            &&keys.has(evidenceKey(ev.model_origin,ev));
    });
}

export function AnalysisSummary({app}){
    if(!app.connected)return null;
    const r=app.trainedAnalysis;

    if(!r){
        return <Card className="space-top" title="Son model analizi">
            {app.analysisLoadError
                ? <Notice warn>{app.analysisLoadError}</Notice>
                : <Empty>Henüz kaydedilmiş model analizi yok.</Empty>}
            <a href="#/app/sources" className="btn">
                Veri kaynaklarını aç
            </a>
        </Card>;
    }

    const fraction=100*r.total_alerts/Math.max(1,r.data.minutes);
    const threshold=r.alarms?.[0]?.b2_threshold
        ??(r.model_variant==='pilot_threshold'?0.825:null);

    return <Card className="space-top"
        title="Son kaydedilmiş model analizi"
        description={modelName(r.model_origin)}>

        {app.analysisLoadError&&
            <Notice warn>Son analiz yeniden okunamadı. Önceki sonuç gösteriliyor.</Notice>}

        {r.stale&&<Notice warn>
            Analizden sonra veri kapsamı değişti.
            Bu sonuç önceki kayıt grubuna aittir.
        </Notice>}

        <div className="kpi-grid">
            <KPI title="Analiz edilen HTTP kaydı"
                value={numeric(r.data.events)}
                foot="Yüklenen JSONL"/>
            <KPI title="Dakika"
                value={numeric(r.data.minutes)}
                foot="Puanlanan pencereler"/>
            <KPI title="İnceleme sinyali"
                value={numeric(r.total_alerts)}
                foot="Doğrulanmış saldırı değildir"/>
            <KPI title="B2 eşiği"
                value={threshold??'Belirtilmedi'}
                foot="Model karar eşiği"/>
        </div>

        <p className="small">
            Analiz: #{r.analysis_id??'—'} ·
            Kapsam: {r.batch_filter_id==null
                ? 'Tüm yüklemeler'
                : 'Aktarım #'+r.batch_filter_id}
            {r.created_at?' · '+formatTime(r.created_at):''}
        </p>

        <p className="small">
            Sinyal oranı: %{fraction.toLocaleString('tr-TR',{
                maximumFractionDigits:2
            })}. Bu oran FPR değildir.
        </p>

        {r.model_variant==='pilot_threshold'&&<Notice warn>
            V10, simülasyonla eğitilmiş B2 modelini
            ve pilot sonuçlarından seçilmiş eşiği kullanır.
            Bağımsız doğrulama değildir.
        </Notice>}

        {r.shift_warning&&<Notice warn>
            Veri dağılımı kayması veya yüksek alarm yoğunluğu tespit edildi.
        </Notice>}

        <div className="hero-actions">
            <a href="#/app/sources" className="btn">Analiz ayrıntıları</a>
            <a href="#/app/alarms" className="btn">Alarm merkezi</a>
            <button className="btn"
                onClick={()=>app.downloadReport('trained')}>
                Analiz CSV indir
            </button>
        </div>
    </Card>;
}
'''

# 4. Genel Bakış ve diğer bağlı sayfalar.

c = replace(
    c,
    "import {PublicLayout} from '../components/Layout';",
    """import {PublicLayout} from '../components/Layout';
import {AnalysisSummary} from '../components/AnalysisShared';"""
)

c = replace(
    c,
    "const imported=Boolean(app.windowPoints?.length && (app.dashboard?.metrics?.importedEvents>0));",
    """const imported=Boolean(app.connected&&
        Number(app.dashboard?.metrics?.importedEvents||app.quality?.event_count||0)>0);"""
)

c = replace(
    c,
    "const chart=imported?app.windowPoints:",
    "const chart=imported?(app.windowPoints||[]):"
)

c = replace(
    c,
    "const latency=imported?Math.max(...chart.map(x=>x.p95_ms||0)):",
    "const latency=imported?(chart.length?Math.max(...chart.map(x=>x.p95_ms||0)):null):"
)

c = replace(
    c,
    'title="İnceleme bekleyen alarm"',
    'title="Tüm kaynaklarda bekleyen alarm"'
)

c = replace(
    c,
    "{app.trafficError&&<Notice warn>Yüklenen trafik grafiği",
    "<AnalysisSummary app={app}/>{app.trafficError&&<Notice warn>Yüklenen trafik grafiği"
)

c = replace(
    c,
    'description="Zamana göre gözlenen örnek istekler"',
    'description={imported?"Yüklenen HTTP kayıtları":"Sentetik örnek istekler"}'
)

c = replace(
    c,
    'description="Temsili trafik profili"',
    'description={imported?"Yüklenen kayıtların rota dağılımı":"Sentetik trafik profili"}'
)

# 5. Trafik Analizi: kendi filtreleri ve gerçek HTTP pencereleri.

traffic_page = r'''
export function TrafficPage({app}){
    const [range,setRange]=useState('24h');
    const [route,setRoute]=useState('Tümü');
    const [batch,setBatch]=useState('all');
    const [loaded,setLoaded]=useState(null);

    const count=Number(app.dashboard?.metrics?.importedEvents
        ||app.quality?.event_count||0);
    const imported=app.connected&&count>0;
    const key=JSON.stringify([app.currentUser?.workspace_id,count,route,batch]);

    useEffect(()=>{
        if(!imported)return;
        let active=true;

        const endpoint='/traffic/windows?route='+encodeURIComponent(route)
            +(batch==='all'?'':'&batch_id='+encodeURIComponent(batch));

        apiRequest(endpoint).then(data=>{
            if(active)setLoaded({key,data});
        }).catch(err=>{
            if(active)setLoaded({key,error:err.message});
        });

        return ()=>{active=false};
    },[imported,key]);

    const current=loaded?.key===key?loaded:null;
    const all=imported?(current?.data?.points||[])
        :(app.connected?(app.timeline||[]):demoTimeline);
    const span={'1h':60,'6h':360,'24h':1440}[range];
    const end=all.length?Date.parse(all.at(-1).ts):0;

    const chart=all.filter(x=>
        Date.parse(x.ts)>=end-span*60000
    );

    const total=chart.reduce((sum,x)=>sum+Number(x.requests||0),0);
    const errors=chart.reduce((sum,x)=>sum+Number(x.errors||0),0);
    const routes=[...new Set([
        'Tümü',route,...(current?.data?.routes||app.windowRoutes||[])
    ])];

    return <>
        <PageHeader title="Trafik analizi"
            subtitle="Yüklenen HTTP kayıtlarının dakika bazlı analizi."
            actions={<a className="btn" href="#/app/sources">JSONL yükle</a>}/>

        <Notice>
            {imported
                ? 'Grafikler yüklenen HTTP kayıtlarından hesaplanmaktadır. Zaman filtresi son kayıt zamanına göredir.'
                : 'Henüz sunucuda yüklenmiş HTTP kaydı bulunmuyor. Mevcut örnek trafik sentetiktir.'}
        </Notice>

        <div className="filters">
            <select className="select" value={range}
                onChange={e=>setRange(e.target.value)}>
                <option value="1h">Son 1 saat</option>
                <option value="6h">Son 6 saat</option>
                <option value="24h">Son 24 saat</option>
            </select>
            <select className="select" value={route}
                onChange={e=>setRoute(e.target.value)}>
                {routes.map(x=><option key={x}>{x}</option>)}
            </select>
            <select className="select" value={batch}
                onChange={e=>{setBatch(e.target.value);setRoute('Tümü')}}>
                <option value="all">Tüm yüklemeler</option>
                {(app.imports||[]).map(x=>
                    <option key={x.id} value={String(x.id)}>
                        {x.name||'JSONL'} · #{x.id}
                    </option>)}
            </select>
        </div>

        {imported&&!current&&<Notice>HTTP pencereleri yükleniyor...</Notice>}
        {current?.error&&<Notice warn>{current.error}</Notice>}

        <div className="kpi-grid">
            <KPI title="HTTP isteği" value={numeric(total)}
                foot="Seçili zaman ve rota"/>
            <KPI title="HTTP hatası" value={numeric(errors)}
                foot="4xx ve 5xx"/>
            <KPI title="Dakika" value={numeric(chart.length)}
                foot="Gözlenen pencereler"/>
            <KPI title="Yüklenen toplam kayıt" value={numeric(count)}
                foot="Çalışma alanı geneli"/>
        </div>

        <Card title="HTTP trafik grafiği"
            description={imported?'Yüklenmiş trafik':'Sentetik örnek'}>
            <Chart points={chart} source={imported?'imported':'demo'}/>
        </Card>

        {imported&&<Card className="space-top"
            title="Dakika bazlı HTTP ölçümleri">
            <div className="table-scroll">
                <table className="data-table">
                    <thead><tr>
                        <th>Dakika</th><th>İstek</th>
                        <th>4xx</th><th>5xx</th>
                        <th>p95 (ms)</th>
                    </tr></thead>
                    <tbody>{chart.map(x=><tr key={x.ts}>
                        <td>{formatTime(x.ts)}</td>
                        <td>{numeric(x.requests)}</td>
                        <td>{numeric(x.count_4xx)}</td>
                        <td>{numeric(x.count_5xx)}</td>
                        <td>{x.p95_ms}</td>
                    </tr>)}</tbody>
                </table>
            </div>
            <button className="btn"
                onClick={()=>app.downloadReport('imported-traffic')}>
                Tüm yüklenen trafiği CSV indir
            </button>
        </Card>}

        <AnalysisSummary app={app}/>
        <p className="small muted">
            Son model analizi yukarıdaki trafik filtresinden bağımsız olarak
            kaydedildiği veri kapsamıyla gösterilir.
        </p>
    </>;
}
'''

c = replace_function(
    c, "TrafficPage", "ModelsPage", traffic_page
)

# 6. Model Merkezi: mevcut deney raporları ve Consensus açıklaması.

if "PilotComparison" not in c:
    raise RuntimeError("V10 PilotComparison bileseni bulunamadi.")

c = replace(
    c,
    "<Notice warn>{last?'Aşağıdaki F1/FPR",
    """<AnalysisSummary app={app}/>
    <PilotComparison app={app}/>
    <Card className="space-top" title="V9 B2-Consensus mimarisi"
        description="Aynı hibrit modelin beş farklı eğitim çalıştırması">
        <div className="model-flow">
            {[1,2,3,4,5].map(n=>
                <div className="flow-cell" key={n}>
                    <div className="code">B2</div>
                    <h4>Model {n}</h4>
                    <small>Bağımsız model tohumu</small>
                </div>)}
        </div>
        <div className="logic-row">
            5/5 oybirliği → Anomali sinyali
        </div>
        <Notice warn>
            V9, Organization Y üzerinde araştırılmıştır.
            Şu anda panelde aktif puanlama motoru değildir.
            V10 pilotu farklı bir deneysel eşik yaklaşımıdır.
        </Notice>
    </Card>
    <Notice warn>{last?'Aşağıdaki F1/FPR"""
)

# 7. Veri kaynaklarına dönüldüğünde son model seçimini koru.

c = replace(
    c,
    "async function upload(e){",
    """useEffect(()=>{
        const r=app.trainedAnalysis;
        if(r?.model_variant){
            setModelVariant(r.model_variant);
            setSelectedBatch(r.batch_filter_id==null
                ?'all':String(r.batch_filter_id));
        }
    },[app.trainedAnalysis?.analysis_id]);

    async function upload(e){"""
)

# 8. Raporlar: araştırma ve gerçek trafik çıktılarını ayır.

c = replace(
    c,
    "['Trafik CSV','traffic']",
    "['Sentetik trafik CSV','traffic'],['Yüklenen HTTP trafiği CSV','imported-traffic']"
)

c = replace(
    c,
    "['Yüklenen log analizi CSV','ingested']",
    "['Son donmuş model analizi CSV','trained']"
)

c = replace(
    c,
    '<Card className="space-top" title="Deney geçmişi"',
    """<AnalysisSummary app={app}/>
    <PilotComparison app={app}/>
    <Card className="space-top" title="Deney geçmişi\""""
)

c = replace(
    c,
    '<Chart points={app.timeline?.length?app.timeline:demoTimeline}/>',
    """<Chart points={app.dashboard?.metrics?.importedEvents>0
        ?(app.windowPoints||[]):(app.timeline||[])}
        source={app.dashboard?.metrics?.importedEvents>0
            ?'imported':'demo'}/>"""
)

c = replace(
    c,
    '>{modeNote(app)}<div className="filters"><label>',
    '>{modeNote(app)}<AnalysisSummary app={app}/><div className="filters"><label>'
)

# 9. Alarm Merkezi: son analiz ve geçmiş alarm filtreleri.

p = replace(
    p,
    "import {PublicLayout} from '../components/Layout';",
    """import {PublicLayout} from '../components/Layout';
import {AnalysisSummary,latestAlarmRecords,alarmSource}
    from '../components/AnalysisShared';"""
)

alarms_page = r'''
export function AlarmsPage({app}){
    const [scope,setScope]=useState('latest');
    const [query,setQuery]=useState('');
    const [status,setStatus]=useState('Tümü');
    const [severity,setSeverity]=useState('Tümü');

    const latest=latestAlarmRecords(app);
    const effectiveScope=scope==='latest'&&!app.trainedAnalysis
        ?'all':scope;

    let list=app.alarms||[];

    if(effectiveScope==='latest')list=latest;
    if(effectiveScope==='v10')list=list.filter(
        a=>alarmSource(a)==='V10 pilot B2'
    );
    if(effectiveScope==='reference')list=list.filter(
        a=>a.source==='frozen_research_model'
            &&alarmSource(a)!=='V10 pilot B2'
    );
    if(effectiveScope==='demo')list=list.filter(
        a=>a.source==='demo'
    );

    const search=query.toLocaleLowerCase('tr-TR');

    const result=list.filter(a=>
        (status==='Tümü'||a.state===status)
        &&(severity==='Tümü'||a.severity===severity)
        &&[a.id,a.route,a.reason,alarmSource(a),a.source]
            .join(' ').toLocaleLowerCase('tr-TR').includes(search)
    );

    return <>
        <PageHeader title="Alarm merkezi"
            subtitle="Son analiz ve geçmiş inceleme kayıtları."
            actions={<button className="btn" onClick={app.exportAlarms}>
                Tüm alarmları CSV indir
            </button>}/>

        <AnalysisSummary app={app}/>

        <Card className="space-top" title="Alarm kaynakları"
            description={'Gösterilen: '+result.length+' kayıt'}>
            <div className="filters">
                <select className="select" value={effectiveScope}
                    onChange={e=>setScope(e.target.value)}>
                    <option value="latest" disabled={!app.trainedAnalysis}>
                        Son analiz ({latest.length})
                    </option>
                    <option value="all">Tüm kaynaklar</option>
                    <option value="v10">V10 pilot B2</option>
                    <option value="reference">Diğer donmuş modeller</option>
                    <option value="demo">Sentetik demo</option>
                </select>

                <input className="input" value={query}
                    placeholder="Alarm, rota veya gerekçe ara..."
                    onChange={e=>setQuery(e.target.value)}/>

                <select className="select" value={status}
                    onChange={e=>setStatus(e.target.value)}>
                    {['Tümü','Yeni','İnceleniyor','Doğrulandı','Yanlış alarm']
                        .map(x=><option key={x}>{x}</option>)}
                </select>

                <select className="select" value={severity}
                    onChange={e=>setSeverity(e.target.value)}>
                    {['Tümü','Kritik','Yüksek','Orta','Düşük']
                        .map(x=><option key={x}>{x}</option>)}
                </select>

                <button className="btn" onClick={()=>{
                    setQuery('');setStatus('Tümü');setSeverity('Tümü');
                    setScope('latest');
                }}>Temizle</button>
            </div>

            {result.length?<div className="table-scroll">
                <table className="data-table">
                    <thead><tr>
                        <th>Alarm</th><th>Zaman</th><th>Model</th>
                        <th>Gerekçe / Rota</th><th>Puan</th><th>Durum</th>
                    </tr></thead>
                    <tbody>{result.map(x=><tr key={x.id}>
                        <td><a href={'#/app/alarms/'+x.id}>{x.id}</a></td>
                        <td>{formatTime(x.occurred_at)}</td>
                        <td>{alarmSource(x)}</td>
                        <td>{x.reason}<div className="tiny mono">{x.route}</div></td>
                        <td>{Number(x.score).toFixed(3)}</td>
                        <td><Badge>{x.state}</Badge></td>
                    </tr>)}</tbody>
                </table>
            </div>:<Empty>Bu filtreye uygun alarm bulunamadı.</Empty>}
        </Card>
    </>;
}
'''

p = replace_function(
    p, "AlarmsPage", "AlarmDetailPage", alarms_page
)

p = replace(
    p,
    "const isModel=alarm.source==='frozen_research_model';",
    """const isModel=alarm.source==='frozen_research_model'
        ||alarmSource(alarm)==='V10 pilot B2';"""
)

p = replace(
    p,
    "['Kaynak',alarm.source||'bilinmiyor']",
    "['Kaynak',alarmSource(alarm)]"
)

# 10. Yan menüde sabit demo ifadelerini düzelt.

layout_body = r'''
export function ProductLayout({page,children,logout,exportAlarms,app}){
    const chosen=navItems.find(x=>page.includes('/'+x[0]))?.[1]
        ||'Alarm Detayı';

    const connected=Boolean(app?.connected);
    const imported=connected&&Number(
        app.dashboard?.metrics?.importedEvents||app.quality?.event_count||0
    )>0;

    const source=imported?'Yüklenmiş HTTP verisi'
        :connected?'Sunucu · JSONL bekleniyor':'Yerel sentetik demo';

    return <div className="app-shell">
        <aside className="sidebar">
            <Brand/>
            <div className="workspace">
                <b>{app?.settings?.name||'Çalışma alanı'}</b>
                <span>LogScope · Araştırma prototipi</span>
            </div>

            <div className="navcaption">Çalışma alanı</div>
            <nav className="app-nav" aria-label="Uygulama menüsü">
                {navItems.map(([slug,label,icon])=>
                    <a className={'navlink '+(page==='/app/'+slug?'active':'')}
                        key={slug} href={'#/app/'+slug} title={label}>
                        <Icon name={icon}/><span>{label}</span>
                    </a>)}
            </nav>

            <div className="sidebar-spacer"/>

            <div className="side-bottom">
                <div className="mini-note"
                    style={{background:'#1d3842',color:'#b9e5dc',
                        borderColor:'#33575b',fontSize:11}}>
                    {source}
                </div>
                <div className="side-profile">
                    <div className="avatar">LS</div>
                    <div>
                        <b>{app?.currentUser?.display_name||'Analist'}</b>
                        <small>Araştırma prototipi</small>
                    </div>
                </div>
            </div>
        </aside>

        <main className="app-main">
            <div className="app-top">
                <div className="breadcrumbs">
                    Çalışma Alanı / <strong>{chosen}</strong>
                </div>

                <div className="top-actions">
                    <Badge tone={imported?'teal':'gold'}>{source}</Badge>
                    <a className="btn small" href="#/app/notifications"
                        aria-label="Bildirimler"><Icon name="bell"/></a>
                    <a className="btn small" href="#/app/help"
                        aria-label="Yardım"><Icon name="info"/></a>
                    <button className="btn small"
                        onClick={exportAlarms}>CSV indir</button>
                    <button className="btn small" onClick={logout}
                        aria-label="Çıkış"><Icon name="logout"/></button>
                </div>
            </div>

            <div className="app-content">
                {children}
                <p className="tiny muted" style={{marginTop:30}}>
                    LogScope · Araştırma prototipi.
                    Sentetik deneyler ve yüklenen HTTP kayıtları ayrı değerlendirilir.
                    Anomali sinyalleri doğrulanmış saldırı değildir.
                </p>
            </div>
        </main>
    </div>;
}
'''

l = replace_function(
    l, "ProductLayout", "PublicLayout", layout_body
)

# 11. Kontrol, yedekleme ve kayıt.

compile(b, str(paths["backend"]), "exec")

updates = {
    "backend": b,
    "app": a,
    "connected": c,
    "pages": p,
    "layout": l,
    "shared": shared
}

backup = root / (
    "v10_ekranlar_yedek_" +
    datetime.now().strftime("%Y%m%d_%H%M%S")
)

for key in updates:
    path = paths[key]

    if path.exists():
        dest = backup / path.relative_to(root)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)

for key, content in updates.items():
    paths[key].write_text(content, encoding="utf-8")
    print("Guncellendi:", paths[key].relative_to(root))

print("\nV10 ekran entegrasyonu tamamlandi.")
print("Yedek:", backup)
print("Veritabani ve egitilmis model dosyalari degistirilmedi.")
