import React,{useEffect,useState} from 'react';
import {apiRequest} from '../services/api';
import {Card,Notice} from './Common';
export function ValidationStatus({app}){
  const [data,setData]=useState(null),[jobs,setJobs]=useState(null),[error,setError]=useState('');
  useEffect(()=>{
    if(!app.connected)return;
    let active=true,running=false;
    const load=async()=>{
      if(running)return;
      running=true;
      try{
        const [a,b]=await Promise.all([apiRequest('/research/v11'),apiRequest('/analysis-jobs')]);
        if(active){setData(a);setJobs(b);setError('');}
      }catch(e){if(active)setError(e.message);}
      finally{running=false;}
    };
    load();const t=setInterval(load,5000);
    return()=>{active=false;clearInterval(t)};
  },[app.connected]);
  if(!app.connected)return null;
  const m=data?.test_metrics;
  return <Card className="space-top" title="V11 doğrulama ve otomatik analiz">
    {error&&<Notice warn>{error}</Notice>}
    <Notice warn={!data?.available}>V11: {data?.available?'Kontrollü HTTP kabulü geçti':(data?.status||'Henüz doğrulanmadı')}. Doğrulanmış saldırı teşhisi değildir.</Notice>
    {m&&<p>Ayrık test: F1 {(100*m.f1).toFixed(2)}% · FPR {(100*m.normal_fpr).toFixed(2)}% · TP {m.tp} · FP {m.fp} · FN {m.fn} · TN {m.tn}</p>}
    <p>Arka plan işçisi: {jobs?.enabled?'Yeni aktarımlarda etkin':'Kapalı'}. Geçmiş kayıtlar otomatik yeniden işlenmez.</p>
    <button className="btn" onClick={()=>app.refresh()}>Son analiz ve alarmları yenile</button>
    {(jobs?.jobs||[]).length>0&&<div className="table-scroll"><table className="data-table"><thead><tr><th>Aktarım</th><th>Model</th><th>Durum</th><th>Deneme</th></tr></thead><tbody>{jobs.jobs.map(j=><tr key={j.id}><td>#{j.batch_id}</td><td>{j.model_variant}</td><td>{({pending:'Bekliyor',running:'İşleniyor',done:'Tamamlandı',failed:'Başarısız'})[j.status]||j.status}</td><td>{j.attempts}</td></tr>)}</tbody></table></div>}
  </Card>;
}
