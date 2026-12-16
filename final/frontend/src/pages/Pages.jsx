import React,{useEffect,useState} from 'react';
import {Badge,Card,PageHeader,KPI,Notice,Chart,AlarmTable,Empty,DownloadButton,Icon} from '../components/Common';
import {PublicLayout} from '../components/Layout';
import {AnalysisSummary,latestAlarmRecords,alarmSource}
    from '../components/AnalysisShared';
import {demoTimeline,demoRouteCounts,modelStages,conditions,integrationTypes,formatTime,numeric} from '../data';
import {apiRequest} from '../services/api';
const goto=path=>window.location.hash='#'+path;
const demoNote=<Notice><b>Demo veri seti:</b> Bu arayuzdeki veriler sentetik olup gercek model egitimine ait degildir.</Notice>;
const goals=[['Pozitif sinif F1','\u2265 0,80'],['Normal trafik FPR','\u2264 %5'],['API yanit suresi p95','< 800 ms'],['Panel guncelleme p95','\u2264 15 sn']];
export function LandingPage(){return <div className="marketing"><div className="masthead"><nav className="marketing-nav"><a className="brand" href="#/"><span className="mark"><Icon/></span> LogScope</a><div className="marketing-links"><a href="#/app/models">Ürün</a><a href="#/app/onboarding">Nasıl çalışır?</a><a href="#/pricing">Paketler</a><a href="#/app/help">Dokümantasyon</a></div><div className="nav-ctas"><a className="btn ghost" href="#/register">Kayıt ol</a><a className="btn ghost" href="#/login">Giriş</a><a className="btn primary" href="#/app/overview">Canlı demoyu aç</a></div></nav><section className="hero"><div><span className="badge dark">LogScope · Açıklanabilir Log Analizi</span><h1>Her alarmın<br/>arkasındaki <span className="gradient-text">bağlamı görün.</span></h1><p>HTTP trafiğini, anomali sinyallerini ve kullanıcı davranış örüntülerini tek panelde birleştiren analitik ürün prototipi.</p><div className="hero-actions"><a className="btn primary" href="#/app/overview">Etkileşimli demoyu keşfet <Icon name="arrow"/></a><a href="#/pricing" className="btn ghost">Paketleri incele</a></div><div className="hero-proof"><span>Bağlama duyarlı analiz</span><span>Alarm gerekçeleri</span><span>Gizlilik filtreleri</span></div><p style={{fontSize:12,color:'#8ca8bd',marginTop:24}}>Grafikler ve metrikler tanıtım için sentetiktir.</p></div><div className="product-art"><div className="art-top"><i className="window-dot"/><i className="window-dot"/><i className="window-dot"/><span style={{marginLeft:'auto'}}>logscope / demo</span></div><div className="art-base"><div className="art-base-head"><strong>Genel bakış / Demo çalışma alanı</strong><Badge>Örnek</Badge></div><div className="art-stats">{[['Toplam istek','82,4 bin'],['Açık alarm','18'],['API p95','218 ms']].map(x=><div className="art-stat" key={x[0]}><small>{x[0]}</small><b>{x[1]}</b><small>Sentetik veri</small></div>)}</div><div className="art-graph"><Chart points={demoTimeline} errors={false} short/></div><div className="art-list"><div className="art-alert">LS-1042  ·  Başarısız giriş artışı <Badge tone="gold">%91</Badge></div></div></div></div></section></div><div className="public-center" id="features"><div className="public-lead"><h1>Üç sinyal. Tek, anlaşılır karar.</h1><p>Ayrı analitik modellerden gelen sinyallerin alarm gerekçesine dönüştürülmesi.</p></div><div className="three-col">{modelStages.slice(0,3).map(m=><div key={m.code} className="app-card"><div className="model-logo"><Icon name="layers"/></div><h3>{m.title}</h3><p className="small muted">{m.about}</p><Badge tone="teal">{m.alg}</Badge></div>)}</div><div className="public-lead" id="how" style={{marginTop:75}}><h1>Oluştur · Analiz et · İncele</h1><p>JSONL üretimi, sinyal analizi, hibrit karar ve insan incelemesi. Bu sürüm bir araştırma prototipidir.</p><a className="btn primary" href="#/app/onboarding">Kurulumu dene</a></div></div></div>}
export function LoginPage({app}){const [email,setEmail]=useState('demo@logscope.local'),[password,setPassword]=useState(''),[err,setErr]=useState('');return <PublicLayout><form className="form-panel" onSubmit={async e=>{e.preventDefault();try{await app.login(email,password);goto('/app/overview')}catch(x){setErr(x.message)}}}><h1>LogScope'a giriş</h1><p>Demo çalışma alanını açarak trafik ve alarmları inceleyin.</p><label className="field-label">E-posta</label><input type="email" className="input" value={email} onChange={e=>setEmail(e.target.value)} required/><label className="field-label">Parola</label><input type="password" className="input" value={password} onChange={e=>setPassword(e.target.value)} placeholder="Sunucu için demo şifresi"/><button className="btn primary full" type="submit" style={{marginTop:21}}>Giriş yap</button><button className="btn full" type="button" onClick={()=>{app.useDemo();goto('/app/overview')}} style={{marginTop:10}}>Yerel demo ile devam et</button>{err&&<div className="mini-note warning">{err}</div>}<div className="auth-extra"><a href="#/register">Kayıt ol</a><a href="#/reset-password">Şifremi unuttum</a></div><p className="fine">Yerel demo girişi gerçek kimlik doğrulama değildir. Sunucu girişi için backend'i çalıştırın.</p></form></PublicLayout>}
export function RegisterPage({app}){const [name,setName]=useState(''),[email,setEmail]=useState(''),[workspace,setWorkspace]=useState('');return <PublicLayout><form className="form-panel" onSubmit={e=>{e.preventDefault();app.setDraft({name,email,workspace});goto('/app/onboarding')}}><h1>Demo hesabi olustur</h1><p>Bu ekran prototiptir; sunucuya gercek kayit veya e-posta gonderimi yapmaz.</p>{[['Ad soyad',name,setName,'text'],['Is e-postasi',email,setEmail,'email'],['Calisma alani',workspace,setWorkspace,'text']].map(([l,v,fn,tp])=><React.Fragment key={l}><label className="field-label">{l}</label><input className="input" type={tp} required value={v} onChange={e=>fn(e.target.value)}/></React.Fragment>)}<label className="field-label">Parola (demo alanidir)</label><input className="input" type="password" placeholder="Bu prototip parola saklamaz"/><button className="btn primary full" style={{marginTop:20}}>Kuruluma devam et</button><div className="auth-extra"><a href="#/login">Giris ekranina don</a></div></form></PublicLayout>}
export function PasswordResetPage({app}){const [email,setEmail]=useState(''),[sent,setSent]=useState(false);return <PublicLayout><form className="form-panel" onSubmit={e=>{e.preventDefault();setSent(true)}}><h1>Sifre sifirlama</h1><p>Gercek e-posta hizmeti henuz uygulanmadi. Bu sayfa kullanici akisinin demosudur.</p><label className="field-label">Hesap e-postasi</label><input className="input" type="email" required value={email} onChange={e=>setEmail(e.target.value)}/><button className="btn primary full" style={{marginTop:20}}>Sifirlama baglantisi iste</button>{sent&&<Notice>Demo istegi olusturuldu. Gercek sifirlama e-postasi gonderilmedi.</Notice>}<div className="auth-extra"><a href="#/login">Giris ekranina don</a></div></form></PublicLayout>}
export function PricingPage(){const plans=[['Demo','Ücretsiz prototip',['Sentetik grafikler','Alarm inceleme','JSONL örnekleri','CSV raporu']],['Ekip','Teklif üzerine',['Takım rolü tasarımı','Entegrasyonlar','Bildirim kuralları','Rapor paylaşımı']],['Kurumsal','Özel teklif',['Çoklu alan','Kurumsal kimlik','Saklama politikaları','Entegrasyon geliştirme']]];return <PublicLayout><div className="public-lead"><Badge tone="teal">Ürün planlaması</Badge><h1>LogScope paketleri</h1><p>Fiyatlar ve ödeme altyapısı henüz aktif değildir. Bunlar ticari arayüz taslaklarıdır.</p></div><div className="price-grid">{plans.map((p,i)=><section key={p[0]} className={'price-card '+(i===1?'featured':'')}><Badge tone={i===1?'teal':'grey'}>{i===0?'Demo':'Planlanan paket'}</Badge><h2>{p[0]}</h2><div className="pricing-price">{p[1]}</div><p>Araştırma prototipi üzerinden ölçeklendirilebilir ürün yaklaşımı.</p><ul className="price-list">{p[2].map(x=><li key={x}>{x}</li>)}</ul><a className="btn primary" href={i===0?'#/app/overview':'#/register'}>{i===0?'Demoyu aç':'İletişime geç (demo)'}</a></section>)}</div></PublicLayout>}
export function OverviewPage({app}){const total=demoTimeline.reduce((s,v)=>s+v.requests,0),errors=demoTimeline.reduce((s,v)=>s+v.errors,0);return <><PageHeader title="Genel bakis" subtitle="Trafik gorunurlugu ve alarm incelemesi tek calisma alaninda." actions={<a className="btn" href="#/app/reports">Rapor olustur</a>}/>{demoNote}<div className="kpi-grid"><KPI title="Toplam HTTP istegi" value={numeric(total)} foot="Sentetik test zaman araligi"/><KPI title="Açık alarm" value={app.alarms.filter(x=>x.state==='Yeni').length} foot="Inceleme bekliyor" icon="bell"/><KPI title="Ornek hata orani" value={(errors/total*100).toFixed(1)+'%'} foot="4xx ve 5xx benzetimi" icon="chart"/><KPI title="Demo p95" value="218 ms" foot="Olculmus canli deger degil" icon="clock"/></div><div className="two-col"><Card title="HTTP istek egrisi" description="Zamana gore sentetik trafik"><Chart points={demoTimeline}/></Card><Card title="Rotalara gore dagilim" description="Istek sayilari">{demoRouteCounts.map(v=><div className="barline" key={v[0]}><span className="mono">{v[0]}</span><div className="track"><div className="fill" style={{width:v[1]/23000*100+'%'}}/></div><strong>{numeric(v[1])}</strong></div>)}</Card></div><Card className="space-top" title="Son alarmlar" description="Inceleme icin satira tiklayin" actions={<a href="#/app/alarms">Tum alarmlar</a>}><AlarmTable alarms={app.alarms.slice(0,5)} onOpen={id=>goto('/app/alarms/'+id)}/></Card></>}
export function TrafficPage({app}){const [range,setRange]=useState('24h'),[route,setRoute]=useState('Tümü');const points=range==='1h'?demoTimeline.slice(-6):range==='6h'?demoTimeline.slice(-18):demoTimeline;const events=app.events.filter(x=>route==='Tümü'||x.route_template===route);return <><PageHeader title="Trafik analizi" subtitle="Istek yogunlugu, rota bazinda hata ve gecikme sinyalleri." actions={<a className="btn" href="#/app/sources">JSONL yukle</a>}/><div className="filters"><select className="select" style={{width:180}} value={range} onChange={e=>setRange(e.target.value)}><option value="1h">Son 1 saat</option><option value="6h">Son 6 saat</option><option value="24h">Son 24 saat</option></select><select className="select" style={{width:215}} value={route} onChange={e=>setRoute(e.target.value)}><option>Tümü</option>{demoRouteCounts.map(v=><option key={v[0]}>{v[0]}</option>)}</select><Badge tone="gold">Ornek trafik profili</Badge></div><div className="kpi-grid"><KPI title="Istek hacmi" value={numeric(points.reduce((s,v)=>s+v.requests,0))} foot="Sentetik toplam"/><KPI title="Hata sayisi" value={numeric(points.reduce((s,v)=>s+v.errors,0))} foot="Ornek sinyaller" icon="chart"/><KPI title="Aktif rota" value="5" foot="Demo senaryosu"/><KPI title="Yuklenen olay" value={numeric(events.length)} foot="Gercek dosya girdisi" icon="database"/></div><Card title="Zaman icindeki trafik" description="Dakikalik istek ve hata egilimleri"><Chart points={points}/></Card><Card title="Yuklenen JSONL olaylari" description="Yalnizca bu oturumda dogrulanan guvenli olaylar" className="space-top">{events.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Zaman</th><th>Yontem</th><th>Rota</th><th>Durum</th><th>Sure (ms)</th></tr></thead><tbody>{events.slice(0,20).map((e,i)=><tr key={i}><td>{formatTime(e.occurred_at)}</td><td>{e.http_method}</td><td>{e.route_template}</td><td>{e.status_code}</td><td>{e.duration_ms}</td></tr>)}</tbody></table></div>:<Empty>Henuz dosya yuklenmedi. Veri kaynaklari bolumunden bir JSONL dosyasi yukleyin.</Empty>}</Card></>}
export function ModelsPage(){return <><PageHeader title="Model merkezi" subtitle="Analitik bilesenler ve baglam duyarlı karar tasarimi." actions={<a className="btn" href="#/app/alarms">Ornek alarm incele</a>}/><Notice warn>Arastirma asamasi: Asagidaki M1-M4 bilesenleri planlanmistir. Gercek egitim ve test sonuclari henuz mevcut degildir.</Notice><div className="models-four">{modelStages.map(m=><div key={m.code} className="model-tile"><div className="model-logo"><Icon name="layers"/></div><Badge>{m.code} · Planlandi</Badge><h3>{m.title}</h3><p>{m.about}</p><hr/><strong className="small">{m.alg}</strong></div>)}</div><Card title="Mimari akis" description="Uc sinyal ortak karar katmaninda birlestirilir"><div className="model-flow">{modelStages.map(m=><div className="flow-cell" key={m.code}><div className="code">{m.code}</div><h4>{m.title}</h4><small>{m.alg}</small></div>)}</div><div className="logic-row">B0 / B1 / B1+D / B1+S / B2 · Karsilastirmali degerlendirme</div></Card><div className="half-col space-top"><Card title="Deney kosullari">{conditions.map((x,i)=><div className="settings-row" key={x}><b>{x}</b><span>{['Sabit esik','Isolation Forest','Yogunluk destegi','Oruntu destegi','Tam hibrit'][i]}</span><Badge tone="grey">Planlandi</Badge></div>)}</Card><Card title="Basarim hedefleri"><div className="goal-grid">{goals.map(x=><div className="action-card" key={x[0]}><small>{x[0]}</small><h2>{x[1]}</h2></div>)}</div></Card></div></>}
export function AlarmsPage({app}){
    const [scope,setScope]=useState('latest');
    const [dateFrom,setDateFrom]=useState(''),[dateTo,setDateTo]=useState(''),[routeFilter,setRouteFilter]=useState('Tümü');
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
        (!dateFrom||String(a.occurred_at).slice(0,10)>=dateFrom)
        &&(!dateTo||String(a.occurred_at).slice(0,10)<=dateTo)
        &&(routeFilter==='Tümü'||a.route===routeFilter)
        &&(status==='Tümü'||a.state===status)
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
                <label>UTC başlangıç <input className="input" type="date" value={dateFrom} onChange={e=>setDateFrom(e.target.value)}/></label>
                <label>UTC bitiş <input className="input" type="date" value={dateTo} onChange={e=>setDateTo(e.target.value)}/></label>
                <select className="select" aria-label="Rota" value={routeFilter} onChange={e=>setRouteFilter(e.target.value)}>{['Tümü',...new Set((app.alarms||[]).map(x=>x.route).filter(Boolean))].map(x=><option key={x}>{x}</option>)}</select>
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
                    setScope('latest');setDateFrom('');setDateTo('');setRouteFilter('Tümü');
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

export function AlarmDetailPage({app,id}){
 const [serverDetail,setServerDetail]=useState(null);
 const [error,setError]=useState('');
 const [working,setWorking]=useState(false);
 const [status,setStatus]=useState('Yeni');
 const [note,setNote]=useState('');
 useEffect(()=>{
   let active=true;setServerDetail(null);setError('');
   if(app.connected){apiRequest('/alarms/'+encodeURIComponent(id))
     .then(detail=>{if(active)setServerDetail(detail)})
     .catch(err=>{if(active)setError(err.message)});}
   return ()=>{active=false};
 },[app.connected,id]);
 const alarm=serverDetail||(app.alarms||[]).find(v=>v.id===id);
 useEffect(()=>{if(alarm){setStatus(alarm.state||'Yeni');setNote(alarm.notes||'')}},[alarm?.id,alarm?.state,alarm?.notes]);
 if(!alarm)return <><PageHeader title={'Alarm '+id} subtitle="Alarm ayrıntıları"/>{error?<Notice warn>{error}</Notice>:<Empty>Bu çalışma alanında alarm bulunamadı.</Empty>}</>;
 let evidence=alarm.evidence;
 if(typeof evidence==='string'){try{evidence=JSON.parse(evidence)}catch{evidence={note:'Kanıt JSON olarak çözümlenemedi.'}}}
 const isDemo=alarm.source==='demo';
 const isModel=alarm.source==='frozen_research_model'
        ||alarmSource(alarm)==='V10 pilot B2';
 const label=isDemo?'Sentetik gösterim':isModel?'Donmuş modelin doğrulanmamış anomali sinyali':'Kontrollü deney kaydı';
 const signals=[['M1 · Trafik profili',alarm.m1],['M2 · Anomali',alarm.m2],['M3 · Örüntü',evidence?.m3_available===false?null:alarm.m3]];
 async function submit(){setWorking(true);setError('');try{
   await app.saveReview(alarm.id,status,note);
   if(app.connected){const updated=await apiRequest('/alarms/'+encodeURIComponent(id));setServerDetail(updated)}
 }catch(err){setError(err.message)}finally{setWorking(false)}}
 return <><PageHeader title={'Alarm '+alarm.id} subtitle={alarm.reason+' · '+formatTime(alarm.occurred_at)} actions={<a className="btn" href="#/app/alarms">← Alarmlara dön</a>}/>
 <Notice warn>{label}. Buradaki puanlar saldırı olasılığı veya nedensel özellik katkısı değildir; uzman incelemesini destekleyen ölçümlerdir.</Notice>
 {error&&<Notice warn>{error}</Notice>}
 <div className="two-col">
  <Card title="Alarm kanıtları" actions={<Badge tone="gold">Puan: {Number(alarm.score).toFixed(3)}</Badge>}>
   <dl className="detail-list">{[['Kaynak',alarmSource(alarm)],['Rota',alarm.route],['Gerekçe',alarm.reason],['İnceleme önceliği',alarm.severity],['Durum',alarm.state],['Zaman',formatTime(alarm.occurred_at)]].map(([key,value])=><React.Fragment key={key}><dt>{key}</dt><dd>{value}</dd></React.Fragment>)}</dl>
   <h3>Model sinyalleri (SHAP / olasılık değil)</h3>
   <div className="signals">{signals.map(([label,value])=><div key={label}><div className="signal-top"><span>{label}</span><strong>{value===null||value===undefined?'Veri yok':Number(value).toFixed(3)}</strong></div><div className="progress"><div className="value" style={{width:Math.round(100*Math.max(0,Math.min(1,Number(value)||0)))+'%'}}/></div></div>)}</div>
   {!!evidence?.feature_deviations?.length&&<><h3 style={{marginTop:22}}>Normal eğitim verisine göre belirgin özellik sapmaları</h3>
    <div className="table-scroll"><table className="data-table"><thead><tr><th>Özellik</th><th>Gözlenen</th><th>Normal referans</th><th>Robust sapma</th></tr></thead><tbody>{evidence.feature_deviations.map(f=><tr key={f.feature}><td>{f.label}</td><td>{f.observed}</td><td>{f.normal_train_reference}</td><td>{f.distance_in_robust_scale_units}</td></tr>)}</tbody></table></div>
    <p className="small muted">Bu tablo açıklayıcı öznitelik uzaklığıdır; modelin kararına doğrudan nedensel katkı hesabı değildir.</p></>}
   {isModel&&<><h3 style={{marginTop:22}}>Karar ve model izlenebilirliği</h3><dl className="detail-list">{[['B2 eşiği',evidence?.b2_threshold],['Model sürümü',evidence?.model_version||evidence?.model_variant],['Seed',evidence?.model_seed],['Model SHA-256',evidence?.model_sha256]].map(([k,v])=><React.Fragment key={k}><dt>{k}</dt><dd style={{overflowWrap:'anywhere'}}>{v??'Önceki kayıtta yok'}</dd></React.Fragment>)}</dl>
   {evidence?.weighted_contributions&&<><h3>M4 ağırlıklı sinyal bileşenleri</h3><p className="small">{Object.entries(evidence.weighted_contributions).map(([k,v])=>`${k}: ${v??'Veri yok'}`).join(' · ')}. Bunlar karar formülünün bileşenleridir, SHAP değildir.</p></>}
   {evidence?.cluster_context&&<p className="small">UTC saat {evidence.cluster_context.utc_hour} · K-Means kümesi {evidence.cluster_context.kmeans_cluster} · Uzaklık {evidence.cluster_context.kmeans_distance} · DBSCAN en yakın çekirdek kümesi {evidence.cluster_context.dbscan_nearest_core_cluster??'Yok'} · Eps içinde: {evidence.cluster_context.within_core_eps?'Evet':'Hayır'}. Saat bağlamı bilgi amaçlıdır.</p>}
   {evidence?.pattern_evidence&&<><h3>M3 örüntü kanıtı</h3>{evidence.pattern_evidence.status==='no_data'?<Notice>Oturum örüntüsü verisi yok; M3 karar dışında.</Notice>:<><p className="small">Eşleşen sık diziler: {evidence.pattern_evidence.matched_patterns.map(p=>p.sequence.join(' → ')).join(' | ')||'Yok'}</p><p className="small">Eğitimde görülmeyen geçişler: {evidence.pattern_evidence.normal_transition_reference_available?(evidence.pattern_evidence.unseen_transitions.map(p=>`${p.sequence.join(' → ')} (${p.count})`).join(' | ')||'Yok'):'Geçiş referansı yok'}</p></>}</>}
   {!!evidence?.safe_event_examples?.length&&<><h3>İzinli alanlarla kaynak örnekleri</h3><div className="table-scroll"><table className="data-table"><thead><tr><th>Zaman</th><th>Yöntem</th><th>Rota</th><th>Durum</th><th>ms</th></tr></thead><tbody>{evidence.safe_event_examples.map((e,i)=><tr key={i}><td>{formatTime(e.occurred_at)}</td><td>{e.method}</td><td>{e.route}</td><td>{e.status}</td><td>{e.duration_ms}</td></tr>)}</tbody></table></div></>}
   {!evidence?.weighted_contributions&&<p className="small muted">Önceden kaydedilmiş alarmlar değiştirilmedi; yeni kanıt alanları yeni alarm kayıtlarında oluşur.</p>}</>}
   <h3 style={{marginTop:22}}>JSON kanıt kaydı</h3><pre className="jsonbox">{JSON.stringify(evidence||{},null,2)}</pre>
  </Card>
  <div><Card title="Analist incelemesi"><label className="field-label">İnceleme durumu</label><select className="select" value={status} onChange={e=>setStatus(e.target.value)}>{['Yeni','İnceleniyor','Doğrulandı','Yanlış alarm'].map(v=><option key={v}>{v}</option>)}</select>
    <label className="field-label">Gerekçeli not</label><textarea className="textarea" value={note} onChange={e=>setNote(e.target.value)} placeholder="Gözleminizi ve varsa doğrulama kanıtınızı yazın"/>
    <button className="btn primary full" disabled={working} style={{marginTop:15}} onClick={submit}>{working?'Kaydediliyor...':'İncelemeyi kaydet'}</button></Card>
   <Card className="space-top" title="İnceleme geçmişi">{alarm.reviews?.length?<div>{alarm.reviews.map((r,i)=><p key={r.id||i} className="small">{r.state} · {r.note||'Not eklenmedi'} · {formatTime(r.created_at)}</p>)}</div>:<Empty>Henüz inceleme kaydı yok.</Empty>}</Card>
  </div>
 </div></>;
}
export function SourcesPage({app}){const [status,setStatus]=useState('');return <><PageHeader title="Veri kaynaklari" subtitle="Anonim HTTP erisim kayitlarini JSONL semasina gore ice aktarin." actions={<button className="btn" onClick={app.downloadSample}>Ornek JSONL indir</button>}/><div className="half-col"><Card title="JSONL veri aktarimi" description="En fazla 1 MB ve 2.000 satir"><div className="upload" style={{cursor:'pointer'}}><Icon name="upload" size={30}/><b>Dosya sec veya surukleyerek yukle</b><input aria-label="JSONL dosyasi" type="file" accept=".jsonl,.ndjson" onChange={async e=>{if(e.target.files?.[0]){try{const x=await app.importFile(e.target.files[0]);setStatus(x)}catch(err){setStatus('Hata: '+err.message)}}}}/></div>{status&&<Notice>{status}</Notice>}<Notice>Ham IP, token, cerez, parola, query ve HTTP govdesi alanlari reddedilir.</Notice></Card><Card title="Beklenen veri semasi" description="Izin verilen alanlar"><pre className="jsonbox">{'{\n  "occurred_at": "2026-10-28T14:00:00Z",\n  "http_method": "GET",\n  "route_template": "/catalog/",\n  "status_code": 200,\n  "duration_ms": 136.5,\n  "session_ref": "demo-session"\n}'}</pre></Card></div><Card className="space-top" title="Veri aktarim gecmisi" description="Bu oturumda yuklenen dosyalar">{app.imports.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Dosya</th><th>Kabul</th><th>Ret</th><th>Zaman</th></tr></thead><tbody>{app.imports.map((x,i)=><tr key={i}><td>{x.name}</td><td>{x.accepted}</td><td>{x.rejected}</td><td>{formatTime(x.date)}</td></tr>)}</tbody></table></div>:<Empty>Henuz dosya yuklenmedi.</Empty>}</Card></>}
export function ReportsPage({app}){return <><PageHeader title="Raporlar" subtitle="Alarm, trafik ve deneyler icin paylasilabilir analiz ciktilari." actions={<button className="btn primary" onClick={()=>window.print()}>PDF olarak yazdir</button>}/><div className="three-col">{[['Alarm raporu','Alarm satirlarini ve inceleme durumlarini CSV olarak disari aktar.'],['Trafik ozeti','Istek ve hata sinyallerini zamansal olarak goruntule.'],['Deney karsilastirmasi','B0, B1, B1+D, B1+S ve B2 olcumlerini planla.']].map((v,i)=><Card key={v[0]} title={v[0]} description={v[1]}><button className="btn" onClick={i===0?app.exportAlarms:i===1?()=>window.print():()=>app.notify('Deney sonuclari henuez uretilmedi')}>{i===0?'CSV indir':i===1?'PDF gorunum':'Deney plani'}</button></Card>)}</div><Card className="space-top" title="Yonetici ozeti" description="Sentetik ornek trafik; gercek deney verisi degildir."><Chart points={demoTimeline}/><Notice warn>Arastirma hedefleri: pozitif F1 ≥0,80, normal FPR ≤%5, API p95 &lt;800 ms ve panel p95 ≤15 sn. Bunlar olculmus sonuclar degildir.</Notice></Card></>}
export function SettingsPage({app}){return <><PageHeader title="Ayarlar" subtitle="Demo calisma alani, veri saklama ve kullanici yetkileri."/>{demoNote}<div className="two-col"><Card title="Calisma alani bilgileri"><dl className="detail-list">{[['Alan','Demo Workspace'],['Veri kaynagi','Sentetik JSONL'],['Saat dilimi','Europe/Istanbul'],['Model durumu','Arastirma asamasi'],['Veri politikasi','Hassas alanlar saklanmaz']].map(x=><React.Fragment key={x[0]}><dt>{x[0]}</dt><dd>{x[1]}</dd></React.Fragment>)}</dl><button className="btn" onClick={()=>app.resetDemo()}>Demo verilerini sifirla</button></Card><div className="app-card"><h2>Yonetsel alanlar</h2>{[['Ekip ve yetkiler','/app/team'],['Entegrasyonlar','/app/integrations'],['Bildirimler','/app/notifications'],['Abonelik','/app/billing'],['Kurulum sihirbazi','/app/onboarding']].map(x=><div key={x[0]} className="settings-row"><b>{x[0]}</b><a href={'#'+x[1]}>Ac →</a></div>)}</div></div></>}
export function OnboardingPage({app}){const [step,setStep]=useState(app.step||0);const fields=[['Calisma alani','Alan adi ve saat dilimini belirleyin.'],['Veri kaynagi','Django veya JSONL girdisi secin.'],['Gizlilik','Anonimlestirme filtresini inceleyin.'],['Ilk analiz','Sentetik veriyi kullanarak paneli acin.']];return <><PageHeader title="Ilk kurulum" subtitle="Calisma alani ve guvenli veri akisinin ilk ayarlari."/>{demoNote}<div className="flow-steps">{fields.map(([l],i)=><button key={l} className={'flow-step '+(step===i?'active':step>i?'done':'')} onClick={()=>setStep(i)}><b>{i+1}</b>{l}</button>)}</div><div className="half-col"><Card title={fields[step][0]} description={fields[step][1]}>{step===0?<><label className="field-label">Calisma alani</label><input className="input" defaultValue={app.draft.workspace||'Demo Workspace'}/><label className="field-label">Saat dilimi</label><select className="select"><option>Europe/Istanbul</option><option>UTC</option></select></>:step===1?<><label className="field-label">Veri turu</label><select className="select"><option>Django Middleware / JSONL</option><option>Dosya yukleme</option></select><Notice>Gizlilik filtreli JSONL kullanilir; uretim sisteme baglanti henuz yoktur.</Notice></>:step===2?<>{['Ham IP saklanmaz','Token ve cerez reddedilir','Body / query filtrelenir','Anonim oturum kimligi kullanilir'].map(v=><p key={v} className="checkline"><span>✓</span>{v}</p>)}</>:<Notice>Kurulum prototipi tamam. Sentetik veri ile dashboard'a gecebilirsiniz.</Notice>}<div className="hero-actions" style={{marginTop:30}}><button className="btn" disabled={step===0} onClick={()=>setStep(Math.max(0,step-1))}>Geri</button><button className="btn primary" onClick={()=>{if(step===3){app.setStep(3);goto('/app/overview')}else{app.setStep(step+1);setStep(step+1)}}}>{step===3?'Dashboard ac':'Devam et'}</button></div></Card><Card title="Kurulum kontrol listesi">{fields.map(([a,b],i)=><div className="checkline" key={a}><span>{step>i?'✓':i+1}</span><div><strong>{a}</strong><p className="small muted">{b}</p></div></div>)}</Card></div></>}
export function IntegrationsPage({app}){return <><PageHeader title="Entegrasyonlar" subtitle="Django, API ve diger veri akisi kaynaklarini tanimlayin."/>{demoNote}<div className="card-grid-3">{integrationTypes.map((v,i)=><Card key={v[0]} title={v[0]} description={v[1]} className="integr-card"><div className="mini-logo"><Icon name={i===3?'database':'link'}/></div><Badge tone={v[2]==='Planlandi'?'gold':'teal'}>{v[2]}</Badge><button className="btn" onClick={()=>app.notify(v[0]+' icin yapilandirma prototipi. Gercek servis baglantisi yok.')}>Yapilandir</button></Card>)}</div><Card className="space-top" title="Guvenli JSONL aktarimi" description="Alan sozlesmesi"><p className="small muted">event_uid · occurred_at · http_method · route_template · status_code · duration_ms · session_ref</p><Notice>Kimlik bilgileri, API anahtarlari ve gercek urun erisim token'lari bu demoda saklanmaz.</Notice></Card></>}
export function TeamPage({app}){const [email,setEmail]=useState(''),[role,setRole]=useState('Analist');return <><PageHeader title="Ekip ve yetkiler" subtitle="Kullanicilarin gorev ve erisim rollerini belirleyin."/>{demoNote}<Card title="Ekip uyeleri" description="Davet gonderme islevi sunucuya e-posta gondermez."><form className="filters" onSubmit={e=>{e.preventDefault();app.invite(email,role);setEmail('')}}><input className="input" required type="email" placeholder="ornek@kurum.com" value={email} onChange={e=>setEmail(e.target.value)} style={{maxWidth:350}}/><select className="select" value={role} onChange={e=>setRole(e.target.value)} style={{width:165}}><option>Analist</option><option>Inceleyici</option><option>Yonetici</option></select><button className="btn primary">Davet taslagi olustur</button></form><div className="table-scroll"><table className="data-table"><thead><tr><th>Kullanici</th><th>Rol</th><th>Durum</th></tr></thead><tbody>{app.members.map((m,i)=><tr key={i}><td>{m.email}</td><td>{m.role}</td><td><Badge tone="teal">{m.state}</Badge></td></tr>)}</tbody></table></div></Card><Card className="space-top" title="Rol bazli yetki matrisi"><div className="settings-rows">{[['Yonetici','Ayarlar, ekip ve entegrasyonlar'],['Analist','Trafik, model, alarm ve raporlar'],['Inceleyici','Alarm notlari ve karar sureci']].map(x=><div className="settings-row" key={x[0]}><b>{x[0]}</b><small>{x[1]}</small></div>)}</div></Card></>}
export function NotificationsPage({app}){const [onlyUnread,setOnlyUnread]=useState(false);const ns=app.notifications.filter(n=>!onlyUnread||!n.read);return <><PageHeader title="Bildirim merkezi" subtitle="Alarm, veri aktarimi ve deney olaylarini takip edin." actions={<button className="btn" onClick={app.markAllRead}>Tumunu okundu isaretle</button>}/><div className="filters"><label><input type="checkbox" checked={onlyUnread} onChange={e=>setOnlyUnread(e.target.checked)}/> Yalniz okunmamislar</label></div><Card title="Bildirimler" description={'Toplam '+ns.length+' bildirim'}><div className="notify-feed">{ns.map(n=><div key={n.id} className={'notify-item '+(!n.read?'unread ':'')+(n.kind==='alarm'?'critical':'')}><span className="dot"/><div className="note-body"><h3>{n.title}</h3><p>{n.text}</p></div><time>{n.date}</time><button className="btn small" onClick={()=>app.toggleNotification(n.id)}>{n.read?'Okunmadi':'Okundu'}</button></div>)}</div></Card></>}
export function HelpPage({app}){const [q,setQ]=useState('');const guides=[['Hizli Baslangic','Ilk calisma alanini olusturma'],['JSONL Veri Semasi','UTC zaman, route_template ve HTTP durum kodlari'],['Alarm Inceleme','M1, M2 ve M3 sinyallerinin yorumlanmasi'],['Model Merkezi','B0, B1, B1+D, B1+S, B2 kosullari'],['Raporlama','F1, normal FPR, gecikme, CSV'],['Gizlilik','Ham IP, token, cerez ve parola filtresi']];return <><PageHeader title="Yardim merkezi" subtitle="Kullanim rehberleri, sikca sorulan sorular ve veri guvenligi."/>{demoNote}<Card title="Size nasil yardimci olabiliriz?"><input className="input" value={q} onChange={e=>setQ(e.target.value)} placeholder="Konu, islem veya anahtar kelime ara..."/></Card><div className="card-grid-3 space-top">{guides.filter(v=>v.join(' ').toLowerCase().includes(q.toLowerCase())).map(v=><Card key={v[0]} title={v[0]} description={v[1]}><button className="link" onClick={()=>app.notify(v[0]+' kilavuzu planlanan dokuman modulundedir.')}>Kilavuzu incele →</button></Card>)}</div><Card className="space-top" title="Sikca sorulan sorular"><details className="faq-card"><summary>Model puanlari neden ornek?</summary><p>Bu surumde gercek egitim gerceklestirilmedigi icin puanlar sentetik verilerdir.</p></details><details className="faq-card"><summary>JSONL yuklerken hangi alanlar yasak?</summary><p>IP, token, cerez, parola, sorgu parametresi ve request body saklanmaz.</p></details><details className="faq-card"><summary>Gerçek API ne zaman calisacak?</summary><p>FastAPI demo servisleri vardir. PostgreSQL ve tam ML akisinin entegrasyonu sonraki uygulama asamasidir.</p></details></Card></>}
export function BillingPage(){return <><PageHeader title="Abonelik ve faturalandırma" subtitle="Ticari plan ve fatura görünümleri; gerçek ödeme altyapısı aktif değildir."/><Notice warn>Demo ortamı kredi kartı veya ödeme bilgisi toplamaz. Aşağıdaki paket görünümü ürün tasarımıdır.</Notice><div className="half-col"><Card title="Mevcut plan: Demo" description="Ücretsiz araştırma prototipi"><div className="model-logo"><Icon name="check"/></div><h2>Ücretsiz prototip</h2><p className="small muted">Ücretlendirme ve ticari sözleşme etkin değildir.</p><a className="btn" href="#/pricing">Planları gör</a></Card><Card title="Ödeme yöntemi"><Empty>Kayıtlı kart bulunmuyor. Bu prototip ödeme bilgisi saklamaz.</Empty></Card></div><Card className="space-top" title="Fatura geçmişi"><Empty>Henüz fatura oluşturulmadı. Faturalandırma gerçek ürün yayına alındığında açılacaktır.</Empty></Card></>}
