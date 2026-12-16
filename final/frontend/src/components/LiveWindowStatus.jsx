import React,{useEffect,useState} from 'react';
import {Card,Notice} from './Common';
import {apiRequest} from '../services/api';

// A real displayed window (UTC identifier) used by the 20-minute browser replay.
export function LiveWindowStatus({app}){
 const [data,setData]=useState(null),[error,setError]=useState('');
 useEffect(()=>{
   if(!app.connected)return;
   let active=true,running=false;
   const load=async()=>{
     if(running)return;running=true;
     try{
       const r=await apiRequest('/traffic/windows?limit=2');
       const row=(r.points||[]).filter(x=>Date.parse(x.ts)+60000<=Date.now()).at(-1);
       if(active){setData(row||null);setError('');}
     }catch(e){if(active)setError(e.message);}
     finally{running=false;}
   };
   load();const timer=setInterval(load,5000);
   return()=>{active=false;clearInterval(timer)};
 },[app.connected,app.currentUser?.workspace_id]);
 if(!app.connected)return null;
 const minute=data?new Date(data.ts).toISOString():null;
 return <Card className="space-top" title="Son tamamlanan trafik penceresi" description="Gözlenen UTC dakika ve kayıt sayısı (gerçek yüklenmiş HTTP).">
   {error&&<Notice warn>Son pencere alınamadı: {error}</Notice>}
   {data?<div id="live-window-status" data-minute-utc={minute} data-requests={String(data.requests)}><strong>{data.requests} istek</strong><p>{minute} · 4xx: {data.count_4xx} · 5xx: {data.count_5xx} · p95: {data.p95_ms} ms</p></div>:<Notice>Henüz tamamlanan yüklenmiş dakika yok.</Notice>}
 </Card>;
}
