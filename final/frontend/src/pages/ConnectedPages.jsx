import ModelEvidence from '../components/ModelEvidence';
import {ResumableUpload} from '../components/ResumableUpload';
import {LiveWindowStatus} from '../components/LiveWindowStatus';
import {ValidationStatus} from '../components/ValidationStatus';
import React,{useState,useEffect} from 'react';
import {Badge,Card,PageHeader,KPI,Notice,Chart,AlarmTable,Empty,DownloadButton,Icon} from '../components/Common';
import {PublicLayout} from '../components/Layout';
import {AnalysisSummary} from '../components/AnalysisShared';
import {apiRequest} from '../services/api';
import {demoTimeline,demoRouteCounts,modelStages,conditions,integrationTypes,formatTime,numeric} from '../data';
export {LandingPage,LoginPage,PricingPage,AlarmsPage,AlarmDetailPage,BillingPage} from './Pages';
const goto=p=>location.hash='#'+p;
const modeNote=app=><Notice warn>{app.connected?'Bu oturumda veriler sunucudan alınır. Başlangıç grafiklerindeki veriler sentetiktir; yüklediğiniz JSONL ayrı ve kaynağı doğrulanmamış veridir.':'Yerel demo kullanıyorsunuz. Yalnız sentetik demo alarm değişiklikleri bu tarayıcıda tutulur; sunucu hesabının verileri yerelde saklanmaz.'}</Notice>;
const errorText=x=>x?.message||String(x);
export function RegisterPage({app}){
 const [name,setName]=useState(''),[email,setEmail]=useState(''),[password,setPassword]=useState(''),[workspace,setWorkspace]=useState(''),[error,setError]=useState(''),[working,setWorking]=useState(false);
 async function submit(e){e.preventDefault();setError('');setWorking(true);try{await app.register({name,email,password,workspace});goto('/app/onboarding')}catch(e){setError(errorText(e))}finally{setWorking(false)}}
 return <PublicLayout><form className="form-panel" onSubmit={submit}><Badge tone="teal">Çalışan hesap oluşturma</Badge><h1>LogScope hesabı oluştur</h1><p>Çalışma alanı kurun ve verilerinizi yönetin. Sunucu gerektirir.</p>
  {[['Ad soyad',name,setName,'text'],['İş e-postası',email,setEmail,'email'],['Çalışma alanı adı',workspace,setWorkspace,'text']].map(([label,value,onChange,type])=><React.Fragment key={label}><label className="field-label">{label}</label><input className="input" type={type} required maxLength={140} value={value} onChange={e=>onChange(e.target.value)}/></React.Fragment>)}
  <label className="field-label">Parola (en az 8 karakter)</label><input className="input" type="password" minLength={8} maxLength={200} autoComplete="new-password" required value={password} onChange={e=>setPassword(e.target.value)}/>
  <button disabled={working||!app.online} className="btn primary full" style={{marginTop:22}}>{working?'Hesap oluşturuluyor...':'Hesap oluştur ve kurulum aç'}</button>{!app.online&&<Notice warn>Sunucuyu başlatın. HTML demo hesap oluşturamaz.</Notice>}{error&&<Notice warn>{error}</Notice>}<div className="auth-extra"><a href="#/login">Giriş yap</a><a href="#/pricing">Paketleri incele</a></div>
 </form></PublicLayout>
}
export function PasswordResetPage({app}){
 const [email,setEmail]=useState(''),[token,setToken]=useState(''),[password,setPassword]=useState(''),[sent,setSent]=useState(false),[result,setResult]=useState(''),[working,setWorking]=useState(false);
 async function request(e){e.preventDefault();setWorking(true);try{const r=await app.requestReset(email);setSent(Boolean(r.demo_token));setResult(r.message);if(r.demo_token)setToken(r.demo_token)}catch(e){setResult(errorText(e))}finally{setWorking(false)}}
 async function confirm(e){e.preventDefault();setWorking(true);try{await app.confirmReset(token,password);setResult('Şifre yenilendi. Yeni şifrenizle giriş yapabilirsiniz.');setSent(false);setToken('');setPassword('')}catch(e){setResult(errorText(e))}finally{setWorking(false)}}
 return <PublicLayout><div className="form-panel"><h1>Şifremi sıfırla</h1><p>Bu prototipte e-posta servisi bağlı değildir. Yerel ortamda yalnız demo hesabı için sıfırlama kodu gösterilir. Diğer hesaplarda giriş yaptıktan sonra Ayarlar üzerinden parola değiştirilebilir.</p>
 {!sent?<form onSubmit={request}><label className="field-label">E-posta</label><input className="input" type="email" required value={email} onChange={e=>setEmail(e.target.value)}/><button className="btn primary full" disabled={!app.online||working} style={{marginTop:20}}>Sıfırlama kodu oluştur</button></form>:
 <form onSubmit={confirm}><label className="field-label">Geliştirme kodu</label><input className="input" required value={token} onChange={e=>setToken(e.target.value)}/><label className="field-label">Yeni parola</label><input type="password" className="input" minLength={8} required value={password} onChange={e=>setPassword(e.target.value)}/><button className="btn primary full" disabled={working} style={{marginTop:20}}>Parolayı güncelle</button></form>}
 {result&&<Notice>{result}</Notice>}<div className="auth-extra"><a href="#/login">Girişe dön</a></div></div></PublicLayout>
}
export function OverviewPage({app}){
 const imported=Boolean(app.connected&&
        Number(app.dashboard?.metrics?.importedEvents||app.quality?.event_count||0)>0);
 const chart=imported?(app.windowPoints||[]):(app.connected?(app.dashboard?.timeline||app.timeline||[]):demoTimeline);
 const total=app.dashboard?.metrics?.requests ?? chart.reduce((s,v)=>s+v.requests,0);
 const errors=app.dashboard?.metrics?.errorRate ?? chart.reduce((s,v)=>s+v.errors,0)/Math.max(total,1)*100;
 const opens=app.dashboard?.metrics?.open ?? app.alarms.filter(x=>x.state==='Yeni'||x.state==='İnceleniyor').length;
 const latency=imported?(chart.length?Math.max(...chart.map(x=>x.p95_ms||0)):null):(app.connected?(app.dashboard?.metrics?.p95??null):218);
 const routes=app.connected?(app.dashboard?.routes?.map(v=>[v.path,v.requests])||[]):demoRouteCounts;
 const max=Math.max(...routes.map(r=>r[1]),1);
 return <><PageHeader title="Genel bakış" subtitle="Trafik görünürlüğü, alarm inceleme ve deney sonuçları tek çalışma alanında." actions={<a href="#/app/reports" className="btn">Raporları aç</a>}/>{modeNote(app)}
 <LiveWindowStatus app={app}/>
 <AnalysisSummary app={app}/>{app.trafficError&&<Notice warn>Yüklenen trafik grafiği hesaplanamadı: {app.trafficError}</Notice>}<div className="kpi-grid"><KPI title="HTTP istek toplamı" value={numeric(total)} foot={app.dashboard?.metrics?.importedEvents>0?"Yüklenen JSONL olayları":"Sentetik gösterim"}/><KPI title="Tüm kaynaklarda bekleyen alarm" value={numeric(opens)} foot="Veri tabanı kaydı" icon="bell"/><KPI title="Hata oranı" value={Number(errors).toFixed(2)+'%'} foot={app.dashboard?.metrics?.importedEvents>0?"Yüklenen olayların hata oranı":"Örnek veri"} icon="chart"/><KPI title="Gecikme göstergesi" value={latency===null?'Ölçülmedi':Math.round(latency)+' ms'} foot={imported?'En yüksek dakikalık p95':(app.connected&&app.dashboard?.metrics?.importedEvents?'Veri grafiği yüklenene kadar p95 gösterilmez':'Demo p95 gösterimi')} icon="clock"/></div>
 <div className="two-col"><Card title="HTTP istek eğrisi" description={imported?"Yüklenen HTTP kayıtları":"Sentetik örnek istekler"}><Chart points={chart} source={imported?'imported':'demo'}/></Card><Card title="Rota dağılımı" description={imported?"Yüklenen kayıtların rota dağılımı":"Sentetik trafik profili"}>{routes.map(([route,count])=><div className="barline" key={route}><span className="mono">{route}</span><div className="track"><div className="fill" style={{width:(100*count/max).toFixed(1)+'%'}}/></div><strong>{numeric(count)}</strong></div>)}</Card></div>
 <Card className="space-top" title="Son alarmlar" description="Alarmı incelemek için satıra tıklayın" actions={<a href="#/app/alarms">Bütün alarmlar →</a>}><AlarmTable alarms={app.alarms.slice(0,6)} onOpen={id=>goto('/app/alarms/'+id)}/></Card>
 {app.latestExperiment&&<Card className="space-top" title="Son sentetik deney" description={'Toplam '+numeric(app.latestExperiment.data.total_http_requests)+' simüle HTTP isteği'}><div className="goal-grid">{Object.entries(app.latestExperiment.conditions).map(([code,m])=><div className="action-card" key={code}><small>{code} · Test F1</small><h2>{Number(m.f1).toFixed(3)}</h2></div>)}</div><a href="#/app/models" className="btn">Deney ayrıntıları →</a></Card>}</>;
}
export function TrafficPage({app}){
    const [range,setRange]=useState('24h');
    const [route,setRoute]=useState('Tümü');
    const [batch,setBatch]=useState('all');
    const [loaded,setLoaded]=useState(null);
    const [dateFrom,setDateFrom]=useState(''),[dateTo,setDateTo]=useState('');

    const count=Number(app.dashboard?.metrics?.importedEvents
        ||app.quality?.event_count||0);
    const imported=app.connected&&count>0;
    const key=JSON.stringify([app.currentUser?.workspace_id,count,route,batch,dateFrom,dateTo]);

    useEffect(()=>{
        if(!imported)return;
        let active=true;

        const endpoint='/traffic/windows?route='+encodeURIComponent(route)
            +(batch==='all'?'':'&batch_id='+encodeURIComponent(batch))
            +(dateFrom?'&date_from='+encodeURIComponent(dateFrom):'')
            +(dateTo?'&date_to='+encodeURIComponent(dateTo):'');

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
        (dateFrom||dateTo)?true:Date.parse(x.ts)>=end-span*60000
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
            <label>UTC başlangıç <input className="input" type="date" value={dateFrom} onChange={e=>setDateFrom(e.target.value)}/></label>
            <label>UTC bitiş <input className="input" type="date" value={dateTo} onChange={e=>setDateTo(e.target.value)}/></label>
            <button className="btn" onClick={()=>{setDateFrom('');setDateTo('')}}>Tarih filtresini temizle</button>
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
        {current?.data?.truncated&&<Notice warn>En son 1200 eşleşen pencere gösteriliyor; tarih aralığını daraltın.</Notice>}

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

export function ModelsPage({app}){
 const [windows,setWindows]=useState(1200),[requests,setRequests]=useState(100),[seed,setSeed]=useState(42),[busy,setBusy]=useState(false),[error,setError]=useState('');
 const [week6,setWeek6]=useState(null),[rolling,setRolling]=useState(null),[candidate,setCandidate]=useState(null);
 useEffect(()=>{let active=true;
   if(!app.connected){setWeek6(null);setRolling(null);return;}
   apiRequest('/research/week6').then(r=>{if(active)setWeek6(r)}).catch(()=>{if(active)setWeek6(null)});
   apiRequest('/research/rolling-backtest').then(r=>{if(active)setRolling(r)}).catch(()=>{if(active)setRolling(null)});
   apiRequest('/research/route-candidate').then(r=>{if(active)setCandidate(r)}).catch(()=>{if(active)setCandidate(null)});
   return ()=>{active=false};
 },[app.connected]);
 const last=app.latestExperiment;
 async function run(){setError('');setBusy(true);try{await app.runExperiment({windows,requests_per_window:requests,seed})}catch(e){setError(errorText(e))}finally{setBusy(false)}}
 return <><PageHeader title="Model merkezi" subtitle="K-Means, DBSCAN, Isolation Forest, PrefixSpan ve bağlamlı karar katmanı." actions={<a href="#/app/reports" className="btn">Sonuç raporları</a>}/>
 <AnalysisSummary app={app}/>
    <PilotComparison app={app}/>
    <ModelEvidence app={app}/>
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
    <Notice warn>{last?'Aşağıdaki F1/FPR değerleri bu ortamda gerçekten çalıştırılmış, kontrollü SENTETİK araştırma deneyine aittir. Gerçek ağ trafiği veya doğrulanmış güvenlik performansı değildir.':'Henüz eğitim çalıştırılmadı. Butonla sentetik bir deney başlatabilir, veri bölünmesini ve model başarımını inceleyebilirsiniz.'}</Notice>
 {week6?.ready&&<Card className="space-top" title="Hafta 6 · Etiketli JSONL eğitim / test sonuçları" description="Model raporu kaynağı ve senaryo bazında sonuçlar">
  <Notice warn>{week6.report_kind==='offline_main_5seed'?'5 tohumlu ANA SİMÜLASYON veri setinin raporu; gerçek HTTP/Locust başarımı değildir.':week6.report_kind==='offline_previous_1seed'?'Eski tek tohumlu ÇEVRİM DIŞI simülasyon raporu; yeni ana veri raporu henüz bulunamadı.':'Yerelde Locust kökenli OLDUĞU BEYAN EDİLEN JSONL raporu; özgün koşu kayıtları olmadan canlı kaynak bağımsız doğrulanamaz.'} Test hedefi F1 ≥0,80 ve normal yanlış alarm ≤%5; bu hedefler garanti değildir.</Notice>
  <div className="table-scroll"><table className="data-table"><thead><tr><th>Koşul</th><th>Test F1</th><th>Precision</th><th>Recall</th><th>Normal FPR</th><th>Ortalama precision</th></tr></thead><tbody>{Object.entries(week6.results_test_only).map(([name,m])=><tr key={name}><td><strong>{name}</strong></td><td>{Number(m.f1).toFixed(3)}</td><td>{Number(m.precision).toFixed(3)}</td><td>{Number(m.recall).toFixed(3)}</td><td>{(100*Number(m.normal_fpr)).toFixed(2)}%</td><td>{Number(m.average_precision).toFixed(3)}</td></tr>)}</tbody></table></div>
  {Object.keys(week6.scenario_breakdown_test_only||{}).length>0&&<div className="table-scroll space-top"><h3 className="small">Her senaryoda B1 ve B2 başarımı (tutulan test pencereleri)</h3><table className="data-table"><thead><tr><th>Senaryo</th><th>Tür</th><th>Dakika</th><th>B1</th><th>B2</th><th>M3 kapsama</th></tr></thead><tbody>{Object.entries(week6.scenario_breakdown_test_only).map(([scenario,info])=><tr key={scenario}><td className="mono">{scenario}</td><td>{info.ground_truth==='anomaly'?'Anomali':'Normal'}</td><td>{info.test_windows}</td><td>{(100*Number(info.conditions?.B1?.detection_rate??info.conditions?.B1?.false_alarm_rate??0)).toFixed(1)}%</td><td>{(100*Number(info.conditions?.B2?.detection_rate??info.conditions?.B2?.false_alarm_rate??0)).toFixed(1)}%</td><td>{(100*Number(info.m3_coverage)).toFixed(0)}%</td></tr>)}</tbody></table><p className="small muted">Anormal senaryoda oran = yakalama; normal senaryoda oran = yanlış alarm. Bu iki tür oran birbiriyle doğrudan kıyaslanmaz.</p></div>}
  <p className="small muted" style={{marginTop:12}}>Etiketler model girdisi olarak kullanılmadı. Eğitim yalnız normal eğitim dakikalarında, eşik kalibrasyonu normal doğrulamada yapıldı; test sonuçları sonradan hesaplandı. M3 verisi olmayan dakikalar için birleşim ağırlıkları yeniden ölçeklenir.</p>
 </Card>}
 {candidate?.ready&&<Card className="space-top" title="Deneysel rota geçişi adayı – referans karşılaştırması" description="Aynı isimli sentetik veri seti üzerinde B2 karşılaştırması">
   <Notice warn>Bu yeni rota yaklaşımı daha önce incelenen simülasyon testine göre geliştirilmiştir. Sonuç bağımsız doğrulama değildir ve referans model otomatik değiştirilmez.</Notice>
   <div className="table-scroll"><table className="data-table"><thead><tr><th>Ölçüt</th><th>Referans B2</th><th>Deneysel B2</th></tr></thead><tbody>
    {[['Test F1','b2_f1'],['Normal yanlış alarm oranı','normal_fpr'],['Nadir rota yakalama','rare_route_detection']].map(([title,key])=><tr key={key}><td>{title}</td><td>{key==='b2_f1'?Number(candidate.reference[key]).toFixed(4):(100*Number(candidate.reference[key])).toFixed(2)+'%'}</td><td>{key==='b2_f1'?Number(candidate.candidate[key]).toFixed(4):(100*Number(candidate.candidate[key])).toFixed(2)+'%'}</td></tr>)}
   </tbody></table></div>
   <p className="small muted">Yeni rota geçişi sinyali yalnızca normal eğitim oturumlarından öğrenilir. Nihai seçimi bağımsız, henüz görülmemiş veri üzerinde yapacağız.</p>
  </Card>}
 {rolling?.ready&&<Card className="space-top" title="Kronolojik ileri-zaman dayanıklılık kontrolü" description={`${rolling.num_folds} farklı test tohumu; önceki tohumlarla eğitim, bir önceki ile eşik kalibrasyonu`}>
 <Notice warn>Bu tabloda yalnızca OFFLINE simülasyon verisinden tekrarlı deneyler vardır; canlı saldırı tespiti ya da %95 bağımsız güven aralığı değildir. {rolling.caveat}</Notice>
 <div className="table-scroll"><table className="data-table"><thead><tr><th>Koşul</th><th>Ort. test F1</th><th>Min. F1</th><th>Ort. normal FPR</th><th>Her iki hedefin geçtiği test dönemi</th></tr></thead><tbody>{Object.entries(rolling.summaries).map(([code,v])=><tr key={code}><td><strong>{code}</strong></td><td>{Number(v.mean_test_f1).toFixed(3)}</td><td>{Number(v.f1_min).toFixed(3)}</td><td>{(Number(v.mean_normal_fpr)*100).toFixed(2)}%</td><td>{v.folds_meeting_both_targets}/{v.folds}</td></tr>)}</tbody></table></div></Card>}
 <div className="models-four">{modelStages.map(m=><div className="model-tile" key={m.code}><div className="model-logo"><Icon name="layers"/></div><Badge>{m.code} · {last?'Deney çalıştı':'Planlandı'}</Badge><h3>{m.title}</h3><p>{m.about}</p><hr/><strong className="small">{m.alg}</strong></div>)}</div>
 <Card className="space-top" title="Kontrollü sentetik deney çalıştır" description="8 senaryo, kronolojik %60 eğitim / %20 doğrulama / %20 bağımsız test">
 <div className="filters"><label>1 dakikalık pencere<br/><input className="input" type="number" min="120" max="2400" value={windows} onChange={e=>setWindows(Number(e.target.value))}/></label><label>Pencere başına istek<br/><input className="input" type="number" min="10" max="500" value={requests} onChange={e=>setRequests(Number(e.target.value))}/></label><label>Rastgele tohum<br/><input className="input" type="number" min="0" value={seed} onChange={e=>setSeed(Number(e.target.value))}/></label><button className="btn primary" disabled={!app.connected||busy||app.busy} onClick={run}>{busy?'Eğitim çalışıyor...':'M1–M4 eğitimini ve değerlendirmeyi çalıştır'}</button></div>
 {!app.connected&&<Notice warn>Bu işlem için sunucuyu açıp demo hesabıyla giriş yapın.</Notice>}{error&&<Notice warn>{error}</Notice>}
 </Card>
 <Card className="space-top" title="Model mimarisi"><div className="model-flow">{modelStages.map(m=><div className="flow-cell" key={m.code}><div className="code">{m.code}</div><h4>{m.title}</h4><small>{m.alg}</small></div>)}</div><div className="logic-row">B0 · B1 · B1+D · B1+S · B2 → Test kümesinde karşılaştırma</div></Card>
 {last?<><div className="kpi-grid"><KPI title="Toplam sentetik istek" value={numeric(last.data.total_http_requests)} foot="Gerçek HTTP isteği değil"/><KPI title="Zaman penceresi" value={numeric(last.data.windows)} foot="1 dakika"/><KPI title="Test penceresi" value={numeric(last.data.test_windows)} foot="Kronolojik bölüm"/><KPI title="Eğitim süresi" value={last.elapsed_ms+' ms'} foot="Yerel işlem süresi"/></div>
 <Card title="Beş deney koşulunun ölçülen sonuçları" description="F1 ≥ 0,80 ve FPR ≤ %5 önceden belirlenmiş HEDEFLERDİR; sonuçlar garanti edilmez."><div className="table-scroll"><table className="data-table"><thead><tr><th>Koşul</th><th>F1</th><th>Precision</th><th>Recall</th><th>Normal FPR</th><th>PR-AUC</th><th>Alarm</th></tr></thead><tbody>{Object.entries(last.conditions).map(([code,m])=><tr key={code}><td><strong>{code}</strong></td><td>{m.f1.toFixed(3)}</td><td>{m.precision.toFixed(3)}</td><td>{m.recall.toFixed(3)}</td><td>{(m.normal_fpr*100).toFixed(1)}%</td><td>{m.pr_auc}</td><td>{m.alarms}</td></tr>)}</tbody></table></div></Card>
 <Card className="space-top" title="PrefixSpan ile bulunan örüntüler" description="Yalnız normal eğitim oturumlarından öğrenildi."><div className="table-scroll"><table className="data-table"><thead><tr><th>Rota dizisi</th><th>Destek sayısı</th><th>Göreli destek</th></tr></thead><tbody>{last.learned_patterns.slice(0,9).map((p,i)=><tr key={i}><td className="mono">{p.sequence.join(' → ')}</td><td>{p.support_count}</td><td>{(100*p.relative_support).toFixed(2)}%</td></tr>)}</tbody></table></div></Card></>:
 <div className="half-col space-top"><Card title="Beş deney koşulu">{conditions.map((x,i)=><div className="settings-row" key={x}><b>{x}</b><span>{['Sabit eşik','Isolation Forest','M2 + yoğunluk','M2 + örüntü','Tam hibrit'][i]}</span><Badge tone="grey">Bekliyor</Badge></div>)}</Card><Card title="Başarım hedefleri">{[['F1','≥ 0,80'],['Normal FPR','≤ %5'],['API p95','< 800 ms'],['Panel güncelleme p95','≤15 sn']].map(([k,v])=><div className="settings-row" key={k}><b>{k}</b><span>{v}</span></div>)}</Card></div>}
 </>;
}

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

export function SourcesPage({app}){
 const [status,setStatus]=useState(''),[working,setWorking]=useState(false),[analyzing,setAnalyzing]=useState(false),[frozenBusy,setFrozenBusy]=useState(false),[selectedBatch,setSelectedBatch]=useState('all'),[modelVariant,setModelVariant]=useState('reference');
 useEffect(()=>{
        const r=app.trainedAnalysis;
        if(r?.model_variant){
            setModelVariant(r.model_variant);
            setSelectedBatch(r.batch_filter_id==null
                ?'all':String(r.batch_filter_id));
        }
    },[app.trainedAnalysis?.analysis_id]);

    async function upload(e){const file=e.target.files?.[0];if(!file)return;setWorking(true);try{setStatus(await app.importFile(file))}catch(err){setStatus('Hata: '+errorText(err))}finally{setWorking(false);e.target.value=''}}
 return <><PageHeader title="Veri kaynakları" subtitle="Gizlilik filtresinden geçen HTTP JSONL kayıtları." actions={<button className="btn" onClick={app.downloadSample}>Örnek JSONL indir</button>}/>{modeNote(app)}<div className="half-col"><Card title="JSONL dosyası yükle" description="Üst sınır 50 MiB / 160.000 satır"><div className="upload"><Icon name="upload" size={34}/><b>{working?'İşleniyor...':'Dosyanızı seçin'}</b><input type="file" accept=".jsonl" aria-label="JSONL dosyası" onChange={upload}/></div>{status&&<Notice>{status}</Notice>}<Notice warn>Ham IP, çerez, parola, erişim tokenı, HTTP body ve query alanları reddedilir.</Notice></Card>
 <Card title="JSONL sözleşmesi"><pre className="jsonbox">{JSON.stringify({event_uid:'uuid-001',occurred_at:'2026-10-28T14:00:00Z',http_method:'GET',route_template:'/catalog/',status_code:200,duration_ms:136.5,session_ref:'anon-session',schema_version:'1.0'},null,2)}</pre></Card></div>
 {app.connected&&<Card className="space-top" title="Veri kalitesi ve kabul eşiği" description="Yalnız yüklenmiş kayıtların sayımıdır; kaynak veya etiketler otomatik doğrulanamaz.">
  {app.quality?<><div className="goal-grid">
   {[['Kayıt',app.quality.event_count],['Dakika',app.quality.unique_utc_minute_keys],['Rota',app.quality.unique_routes],['Anonim oturum',app.quality.pseudonymous_sessions]].map(([label,n])=><div className="action-card" key={label}><small>{label}</small><h2>{numeric(n)}</h2></div>)}
   </div><div className="settings-row"><b>120.000 kayıt hedefi</b><Badge tone={app.quality.checks?.request_threshold_120000?'teal':'gold'}>{app.quality.checks?.request_threshold_120000?'Sayı olarak sağlandı':'Eksik'}</Badge></div>
   <div className="settings-row"><b>1.200 dakika hedefi</b><Badge tone={app.quality.checks?.minute_threshold_1200?'teal':'gold'}>{app.quality.checks?.minute_threshold_1200?'Sayı olarak sağlandı':'Eksik'}</Badge></div>
   <Notice warn>Bu sayılar tek başına gerçek Django–Locust kabulünü kanıtlamaz. 8 senaryo, 5 tohum ve 60/20/20 ayrımı için ayrı etiket manifesti gerekir.</Notice>
   <button className="btn" onClick={()=>app.refresh()}>Veri kalitesini yenile</button></>:<Notice>Henüz bir veri kalitesi özeti alınamadı.</Notice>}
 </Card>}
 <PilotComparison app={app}/>
 <ValidationStatus app={app}/>
 <ResumableUpload app={app}/>
 <Card className="space-top" title="Yüklenen kayıtları M1–M4 ile analiz et" description="En az 30 farklı dakika için anonim log gereklidir; etiket bulunmadığında F1 üretilmez."><button className="btn primary" disabled={!app.connected||analyzing} onClick={async()=>{setAnalyzing(true);try{await app.analyzeIngested()}catch(err){setStatus('Analiz: '+errorText(err))}finally{setAnalyzing(false)}}}>{analyzing?'Kayıtlar analiz ediliyor...':'Yüklenen logları analiz et →'}</button>{!app.connected&&<Notice warn>Çalışan FastAPI sunucusu ve giriş oturumu gerekir.</Notice>}{app.uploadedAnalysis&&<><Notice>Kaydedilmiş JSONL kayıtları: {numeric(app.uploadedAnalysis.data.events)} · Dakika: {app.uploadedAnalysis.data.minutes} · Keşifsel uyarı: {app.uploadedAnalysis.total_alerts}</Notice><div className="table-scroll"><table className="data-table"><thead><tr><th>Dakika</th><th>M1</th><th>M2</th><th>M3</th><th>M4</th><th>Gerekçe</th></tr></thead><tbody>{app.uploadedAnalysis.alarms.slice(0,12).map((x,i)=><tr key={i}><td>{formatTime(x.minute)}</td><td>{x.m1}</td><td>{x.m2}</td><td>{x.m3}</td><td>{x.score}</td><td>{x.reason}</td></tr>)}</tbody></table></div></>}</Card>
 <Card className="space-top" title="Donmuş eğitilmiş model ile yeni kayıtları puanla" description="Hafta 7 zinciri: Yüklenmiş JSONL → dakika özellikleri → M1/M2/M3 → B2 → Alarm Merkezi">
  <Notice warn>Bu işlem yeniden eğitim veya test F1 hesabı YAPMAZ. Yalnız daha önce eğitilmiş yerel model ve sabit eşikleri kullanır. Yüklenmiş verinin gerçek HTTP mi sentetik mi olduğu otomatik kanıtlanamaz; sonuçlar doğrulanmış saldırı değildir.</Notice>
  <label className="field-label" htmlFor="trained-batch">Analiz kapsamı (veri kesilmesini önler)</label>
  <select className="select" id="trained-batch" value={selectedBatch} onChange={e=>setSelectedBatch(e.target.value)} style={{maxWidth:420,marginBottom:12}}>
   <option value="all">Bu çalışma alanındaki tüm yüklenmiş kayıtlar (en fazla 200.000)</option>
   {(app.imports||[]).map(b=><option key={b.id} value={String(b.id)}>{b.name||'Aktarım'} · {numeric(b.accepted)} kayıt · #{b.id}</option>)}
  </select>
  <label className="field-label" htmlFor="model-variant">Model seçimi</label>
  <select className="select" id="model-variant" value={modelVariant} onChange={e=>setModelVariant(e.target.value)} style={{maxWidth:420,marginBottom:12}}>
   <option value="reference">Referans: mevcut B2 modeli</option>
   <option value="route_candidate">Deneysel: ardışık rota geçişi M3 adayı</option>
   <option value="pilot_threshold">V10 pilot: B2 eşik 0,825</option>
   <option value="v11_live">V11: kontrollü gerçek HTTP (kabul kapısı)</option>
  </select>
  {modelVariant==='pilot_threshold'&&<Notice warn>Pilot sonuçları görüldükten sonra belirlenen 0,825 eşik. Bağımsız doğrulama değildir. Referans model ve geçmiş alarmlar korunur.</Notice>}
  {modelVariant==='v11_live'&&<Notice warn>V11 yalnız ayrık kontrollü HTTP testi kabulünü geçerse kullanılabilir. Eski modeller korunur.</Notice>}
  {modelVariant==='route_candidate'&&<Notice warn>Deneysel rota modeli eski simülasyon testinde geliştirilmiştir; gerçek HTTP verisi veya yeni bağımsız test ile doğrulanmadı. Referans modelin yerine otomatik geçirilmez.</Notice>}
  <button className="btn primary" disabled={!app.connected||frozenBusy} onClick={async()=>{setFrozenBusy(true);try{await app.analyzeTrained(selectedBatch==='all'?null:Number(selectedBatch),modelVariant)}catch(err){setStatus('Donmuş model: '+errorText(err))}finally{setFrozenBusy(false)}}}>{frozenBusy?'Donmuş model puanlıyor...':'Seçilen donmuş modelle puanla ve alarmları kaydet'}</button>
  {app.trainedAnalysis&&<><Notice warn>Kaynak: {app.trainedAnalysis.model_origin}; {numeric(app.trainedAnalysis.data.events)} HTTP kaydı / {app.trainedAnalysis.data.minutes} dakika; {app.trainedAnalysis.total_alerts} inceleme sinyali. {app.trainedAnalysis.shift_warning?'DİKKAT: Dağılım kayması veya aşırı alarm yoğunluğu görüldü.':''}</Notice>
   <div className="table-scroll"><table className="data-table"><thead><tr><th>Dakika</th><th>Rota (temsili)</th><th>B2 puanı</th><th>Eşik</th><th>Gerekçe</th></tr></thead><tbody>{app.trainedAnalysis.alarms.slice(0,15).map((x,i)=><tr key={i}><td>{formatTime(x.minute_start_utc)}</td><td className="mono">{x.representative_route}</td><td>{x.b2_score}</td><td>{x.b2_threshold}</td><td>{x.reason}</td></tr>)}</tbody></table></div></>}
 </Card>
 <Card className="space-top" title="İçe aktarma geçmişi" description="Veri tabanındaki dosya aktarım kayıtları">{app.imports?.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Dosya</th><th>Kabul</th><th>Ret</th><th>Zaman</th></tr></thead><tbody>{app.imports.map((v,i)=><tr key={v.id||i}><td>{v.name}</td><td>{v.accepted}</td><td>{v.rejected}</td><td>{formatTime(v.date)}</td></tr>)}</tbody></table></div>:<Empty>Henüz dosya yüklemesi yok.</Empty>}</Card></>;
}
export function ReportsPage({app}){
 const last=app.latestExperiment;
 return <><PageHeader title="Raporlama" subtitle="Alarm, trafik ve sentetik model deneyleri için dışa aktarım." actions={<button className="btn" onClick={()=>window.print()}>PDF yazdır</button>}/>{modeNote(app)}
 <div className="three-col">{[['Alarm CSV','alarms'],['Sentetik trafik CSV','traffic'],['Yüklenen HTTP trafiği CSV','imported-traffic'],['Deney sonuçları CSV','experiments'],['Son donmuş model analizi CSV','trained']].map(([title,kind])=><Card key={kind} title={title} description="Veri tabanında kayıtlı verileri CSV indir"><button className="btn primary" onClick={()=>app.downloadReport(kind)} disabled={!app.connected&&kind!=='alarms'}>CSV indir →</button></Card>)}</div>
 <AnalysisSummary app={app}/>
    <PilotComparison app={app}/>
    <Card className="space-top" title="Deney geçmişi" description="Yalnız tamamlanan sentetik çalıştırmalar">{app.experiments?.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Koşu</th><th>Başlangıç</th><th>Pencere</th><th>Simüle istek</th><th>Çalışma süresi</th></tr></thead><tbody>{app.experiments.map(x=><tr key={x.id}><td>{x.id}</td><td>{formatTime(x.started_at)}</td><td>{x.windows}</td><td>{numeric(x.requests)}</td><td>{x.duration_ms} ms</td></tr>)}</tbody></table></div>:<Empty>Henüz deney yok. Model merkezinde ilk çalışmayı başlatın.</Empty>}</Card>
 <Card className="space-top" title="Araştırma yöntemi"><Chart points={app.dashboard?.metrics?.importedEvents>0
        ?(app.windowPoints||[]):(app.timeline||[])}
        source={app.dashboard?.metrics?.importedEvents>0
            ?'imported':'demo'}/><Notice warn>Sentetik deney ölçümleri üretim ortamı performansını temsil etmez. Başarım hedefleri: F1 ≥0,80; normal FPR ≤%5; API p95 &lt;800ms; panel p95 ≤15sn.</Notice></Card></>;
}
export function SettingsPage({app}){
 const [name,setName]=useState(app.settings?.name||'Demo Workspace'),[tz,setTz]=useState(app.settings?.timezone||'Europe/Istanbul'),[days,setDays]=useState(app.settings?.retention_days||30),[busy,setBusy]=useState(false);
 const [oldPassword,setOldPassword]=useState(''),[newPassword,setNewPassword]=useState(''),[passwordBusy,setPasswordBusy]=useState(false),[passwordError,setPasswordError]=useState('');
 useEffect(()=>{setName(app.settings?.name||'Demo Workspace');setTz(app.settings?.timezone||'Europe/Istanbul');setDays(app.settings?.retention_days||30)},[app.settings?.name,app.settings?.timezone,app.settings?.retention_days]);
 async function submit(e){e.preventDefault();setBusy(true);try{await app.saveSettings({name,timezone:tz,retention_days:Number(days)})}catch(err){app.notify(errorText(err))}finally{setBusy(false)}}
 return <><PageHeader title="Ayarlar" subtitle="Çalışma alanı ve veri saklama seçenekleri."/>{modeNote(app)}<div className="half-col"><Card title="Çalışma alanını düzenle"><form onSubmit={submit}><label className="field-label">Ad</label><input className="input" required value={name} onChange={e=>setName(e.target.value)}/><label className="field-label">Saat dilimi</label><select className="select" value={tz} onChange={e=>setTz(e.target.value)}><option>Europe/Istanbul</option><option>UTC</option></select><label className="field-label">Saklama (gün)</label><input type="number" min="1" max="365" className="input" value={days} onChange={e=>setDays(e.target.value)}/><button className="btn primary" disabled={busy} style={{marginTop:20}}>Ayarları kaydet</button></form><button className="btn" disabled={app.connected&&app.currentUser?.email!=='demo@logscope.local'} onClick={async()=>{if(confirm('Yalnız sentetik demo kayıtları sıfırlansın mı? Yüklenmiş JSONL ve araştırma alarmları korunacaktır.')){try{await app.resetDemo()}catch(err){app.notify(errorText(err))}}}} style={{marginTop:17}}>Yalnız demo kayıtlarını sıfırla</button></Card>
 <Card title="Yönetsel alanlar">{[['Ekip ve roller','team'],['Entegrasyonlar','integrations'],['Bildirim merkezi','notifications'],['Abonelik','billing'],['İlk kurulum','onboarding']].map(([label,slug])=><div className="settings-row" key={slug}><b>{label}</b><a href={'#/app/'+slug}>Aç →</a></div>)}</Card></div>
 {app.connected&&<Card className="space-top" title="Hesap güvenliği" description="Parolanızı değiştirirken mevcut parolanız sorulur; bütün oturumlar kapatılır."><form onSubmit={async e=>{e.preventDefault();setPasswordError('');setPasswordBusy(true);try{await app.changePassword(oldPassword,newPassword);setOldPassword('');setNewPassword('')}catch(err){setPasswordError(errorText(err))}finally{setPasswordBusy(false)}}} style={{maxWidth:480}}>
 <label className="field-label">Mevcut parola</label><input className="input" type="password" autoComplete="current-password" required value={oldPassword} onChange={e=>setOldPassword(e.target.value)}/>
 <label className="field-label">Yeni parola (en az 12 karakter)</label><input className="input" type="password" autoComplete="new-password" minLength={12} maxLength={200} required value={newPassword} onChange={e=>setNewPassword(e.target.value)}/>
 <button className="btn primary" disabled={passwordBusy} style={{marginTop:18}}>{passwordBusy?'Değiştiriliyor...':'Parolayı güvenli değiştir'}</button>{passwordError&&<Notice warn>{passwordError}</Notice>}
 </form></Card>}
 </>;
}
export function OnboardingPage({app}){
 const [step,setStep]=useState(app.step||0),[name,setName]=useState(app.settings?.name||'Demo Workspace'),[source,setSource]=useState('jsonl'),[privacy,setPrivacy]=useState(false),[busy,setBusy]=useState(false);
 const sections=[['Çalışma alanı','Alan adını tanımlayın'],['Veri kaynağı','Django ya da JSONL bağlantısı seçin'],['Gizlilik','Hassas alanların filtrelendiğini doğrulayın'],['İlk analiz','Model merkezinden sentetik deneyi çalıştırın']];
 async function next(){if(step===2&&!privacy){app.notify('Gizlilik onayını işaretleyin.');return}if(step===3){goto('/app/models');return}setBusy(true);try{await app.saveOnboarding({step:step+1,workspace_name:name,source_type:source,privacy_checked:privacy});setStep(step+1)}catch(e){app.notify(errorText(e))}finally{setBusy(false)}}
 return <><PageHeader title="İlk kurulum" subtitle="Çalışma alanı ve güvenli veri hattı kurulumu."/>{modeNote(app)}<div className="flow-steps">{sections.map(([label],i)=><button key={i} className={'flow-step '+(i===step?'active':i<step?'done':'')} onClick={()=>setStep(i)}><b>{i+1}</b>{label}</button>)}</div>
 <div className="half-col"><Card title={sections[step][0]} description={sections[step][1]}>{step===0?<><label className="field-label">Çalışma alanı adı</label><input className="input" value={name} onChange={e=>setName(e.target.value)}/></>:step===1?<><label className="field-label">Kaynak</label><select className="select" value={source} onChange={e=>setSource(e.target.value)}><option value="jsonl">JSONL dosya</option><option value="django">Django Middleware</option><option value="rest_api">REST API (taslak)</option></select><Notice>Gerçek ağ bağlantısı yalnızca entegrasyon ayarları hazır olduğunda etkinleşebilir.</Notice></>:step===2?<><label className="checkline"><input type="checkbox" checked={privacy} onChange={e=>setPrivacy(e.target.checked)}/> IP, token, parola ve HTTP gövdesi alanları saklanmayacak.</label></>:<Notice>Kontrollü sentetik deney için Model Merkezi'ni açabilirsiniz.</Notice>}
 <div className="hero-actions" style={{marginTop:28}}><button className="btn" onClick={()=>setStep(Math.max(step-1,0))} disabled={step===0}>Geri</button><button className="btn primary" onClick={next} disabled={busy}>{step===3?'Model merkezini aç':'Kaydet ve devam et'}</button></div></Card>
 <Card title="Kurulum kontrol listesi">{sections.map(([label,detail],i)=><div className="checkline" key={i}><span>{i<step?'✓':i+1}</span><div><strong>{label}</strong><p className="small muted">{detail}</p></div></div>)}</Card></div></>;
}
export function IntegrationsPage({app}){
 const providers=['django','rest_api','locust','postgresql','jsonl','webhook'];
 const configured=Object.fromEntries((app.integrations||[]).map(i=>[i.provider,i]));
 return <><PageHeader title="Entegrasyonlar" subtitle="Veri giriş kaynakları ve entegrasyon taslaklarını yönetin."/>{modeNote(app)}<div className="card-grid-3">{integrationTypes.map((v,i)=>{const existing=configured[providers[i]];return <Card key={v[0]} title={v[0]} description={v[1]} className="integr-card"><div className="mini-logo"><Icon name="link"/></div><Badge tone={existing?.status==='configured'?'teal':'gold'}>{existing?.status==='configured'?'Yapılandırma kaydedildi':'Taslak'}</Badge><button className="btn" onClick={async()=>{try{await app.integration(providers[i],v[0],existing?.status==='configured'?'draft':'configured')}catch(e){app.notify(errorText(e))}}}>{existing?.status==='configured'?'Taslağa döndür':'Yapılandırma taslağını kaydet'}</button></Card>})}</div><Card title="Entegrasyon güvenliği" className="space-top"><Notice>Bu ekran gerçek servis anahtarı veya URL bağlantısı oluşturmaz. Gizli anahtarları prototipe girmeyin.</Notice></Card></>;
}
export function TeamPage({app}){
 const [email,setEmail]=useState(''),[role,setRole]=useState('analyst'),[busy,setBusy]=useState(false);
 async function submit(e){e.preventDefault();setBusy(true);try{await app.invite(email,role);setEmail('')}catch(err){app.notify(errorText(err))}finally{setBusy(false)}}
 return <><PageHeader title="Ekip ve yetkiler" subtitle="Çalışma alanı üyeleri, roller ve davet taslakları."/>{modeNote(app)}<Card title="Ekip üyeleri" description="Üye davetleri kaydedilir, gerçek e-posta gönderilmez."><form className="filters" onSubmit={submit}><input className="input" type="email" placeholder="kullanici@kurum.com" required value={email} onChange={e=>setEmail(e.target.value)} style={{maxWidth:350}}/><select className="select" value={role} onChange={e=>setRole(e.target.value)}><option value="analyst">Analist</option><option value="reviewer">İnceleyici</option><option value="admin">Yönetici</option></select><button className="btn primary" disabled={busy}>Davet taslağı oluştur</button></form><div className="table-scroll"><table className="data-table"><thead><tr><th>E-posta</th><th>Rol</th><th>Durum</th></tr></thead><tbody>{(app.members||[]).map((m,i)=><tr key={i}><td>{m.email}</td><td>{m.role}</td><td><Badge tone="teal">{m.state||'Etkin'}</Badge></td></tr>)}</tbody></table></div></Card><Card title="Rol bazlı yetkilendirme" className="space-top">{[['Yönetici','Ayarlar, ekip ve entegrasyonlar'],['Analist','Trafik, model, alarm, raporlama'],['İnceleyici','Alarm inceleme ve notlar']].map(([k,v])=><div className="settings-row" key={k}><b>{k}</b><span>{v}</span></div>)}</Card></>;
}
export function NotificationsPage({app}){
 const [unread,setUnread]=useState(false);const items=(app.notifications||[]).filter(n=>!unread||!n.read);
 return <><PageHeader title="Bildirim merkezi" subtitle="Alarm, veri yükleme ve deney bildirimleri." actions={<button className="btn" onClick={app.markAllRead}>Tümünü okundu işaretle</button>}/>{modeNote(app)}<AnalysisSummary app={app}/><div className="filters"><label><input type="checkbox" checked={unread} onChange={e=>setUnread(e.target.checked)}/> Yalnız okunmamış</label></div><Card title="Son bildirimler" description={'Gösterilen: '+items.length}>{items.length?<div className="notify-feed">{items.map(n=><div className={'notify-item '+(!n.read?'unread':'')} key={n.id}><span className="dot"/><div className="note-body"><h3>{n.title}</h3><p>{n.text}</p></div><time>{n.date&&n.date!=='Demo'?formatTime(n.date):n.date}</time><button className="btn small" onClick={()=>app.toggleNotification(n.id)}>{n.read?'Okunmadı':'Okundu'}</button></div>)}</div>:<Empty>Bildirim bulunamadı.</Empty>}</Card></>;
}
const guideData=[
 ['Hızlı başlangıç','Giriş yapın; ilk kurulumda çalışma alanını ve JSONL kaynağını seçin. Veri kaynaklarında örnek JSONL dosyasını indirin; yükleme sonrasında trafik ve alarm sayfalarını inceleyin.'],
 ['JSONL veri sözleşmesi','Alanlar: event_uid, occurred_at (UTC ISO-8601), http_method, route_template, status_code, duration_ms, session_ref, schema_version. Ham IP, parola, token, çerez, body ve query saklanmaz.'],
 ['Alarm inceleme','Alarm Merkezi listesinden bir satır açın. M1, M2, M3 skorlarını ve açıklamayı değerlendirin. İnceleme durumunu seçip gerekçeli not kaydedin. İşlem veri tabanına yazılır.'],
 ['Model merkezi','M1: K-Means ve DBSCAN trafik kümelemesi; M2: Isolation Forest sapması; M3: PrefixSpan sıra örüntüleri; M4: karar birleşimi. Eğitim verisi yalnız normal pencerelerden seçilir. Eşik doğrulamada belirlenir.'],
 ['Raporlama','Raporlar ekranından alarm, trafik ve deney CSV dosyalarını indirebilirsiniz. Deney verileri kontrollü simülasyona aittir; üretim ölçümleri değildir.'],
 ['Gizlilik','Sistem yalnız izin verilen alanları kabul eder. Olay akışlarında ham IP, cookie, token, yetkilendirme başlığı veya HTTP gövdesi kalıcı olarak saklanmaz.']
];
export function HelpPage({app}){
 const [query,setQuery]=useState(''),[active,setActive]=useState(-1);
 const filtered=guideData.filter(g=>g.join(' ').toLocaleLowerCase('tr').includes(query.toLocaleLowerCase('tr')));
 return <><PageHeader title="Yardım merkezi" subtitle="Gerçek kullanım kılavuzları ve sık sorulan sorular." actions={<a className="btn primary" href="/kullanici-kilavuzu.html" target="_blank" rel="noopener noreferrer">Kullanıcı kılavuzunu aç</a>}/><Card title="Kılavuzlarda ara"><input className="input" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Kurulum, veri şeması, alarm..."/></Card><div className="card-grid-3 space-top">{filtered.map(([title,body])=>{const i=guideData.findIndex(x=>x[0]===title);return <Card key={title} title={title} description={body.slice(0,70)+'...'}><button className="btn" onClick={()=>setActive(active===i?-1:i)}>{active===i?'Kapat':'Kılavuzu aç →'}</button>{active===i&&<p style={{marginTop:18,lineHeight:1.7}}>{body}</p>}</Card>})}</div><Card className="space-top" title="Sık sorulan sorular"><details className="faq-card"><summary>Bir model sonucu ne zaman gerçek sayılır?</summary><p>Model merkezindeki deney çalıştırılırsa gerçek hesaplama yapılır; ancak kullanılan veri sentetiktir. Gerçek Django/Locust trafik deneyleri ayrıca yürütülmelidir.</p></details><details className="faq-card"><summary>JSONL yüklemesinde veri güvenliği nasıl sağlanır?</summary><p>Backend yalnız izin verilen beyaz liste alanlarını doğrular. Diğer anahtarlar saklanmaz, ilgili kayıt reddedilir.</p></details><details className="faq-card"><summary>Ödeme ve e-posta özellikleri aktif mi?</summary><p>Hayır. Üyelik yerel FastAPI sunucusunda saklanır; davet e-postası ve ödeme tahsilatı yapılmaz.</p></details></Card></>;
}
