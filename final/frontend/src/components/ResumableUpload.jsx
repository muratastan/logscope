import React,{useEffect,useState} from 'react';
import {apiRequest} from '../services/api';
import {Card,Notice} from './Common';

const enc=new TextEncoder();
const limit=2*1024*1024;
async function sha(buffer){return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',buffer))).map(x=>x.toString(16).padStart(2,'0')).join('');}
async function plan(file){
  if(!file.name.toLowerCase().endsWith('.jsonl')||file.size<1||file.size>50*1024*1024)throw Error('1 bayt–50 MiB arası JSONL seçin.');
  if(!globalThis.crypto?.subtle)throw Error('Güvenli HTTPS veya localhost gereklidir.');
  const buf=await file.arrayBuffer();
  const lines=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(buf).split('\n');
  if(lines.at(-1)==='')lines.pop();
  if(lines.length>160000)throw Error('En fazla 160.000 satır.');
  let parts=[],pending=[],bytes=0,total=0;
  const flush=()=>{if(pending.length){parts.push(new Blob(pending,{type:'application/x-ndjson'}));total+=bytes;pending=[];bytes=0;}};
  for(const line of lines){
    const row=enc.encode(line+'\n');
    if(row.byteLength>limit)throw Error('Tek satır 2 MiB sınırını aşıyor.');
    if(pending.length>=2000||bytes+row.byteLength>limit)flush();
    pending.push(row);bytes+=row.byteLength;
  }
  flush();
  if(parts.length===0||parts.length>200||total>50*1024*1024)throw Error('Aktarım sınırı aşıldı.');
  return {parts,meta:{filename:file.name.slice(-120),source_sha256_claim:await sha(buf),total_chunks:parts.length,total_bytes:total,total_lines:lines.length}};
}
export function ResumableUpload({app}){
  const [busy,setBusy]=useState(false),[msg,setMsg]=useState(''),[bad,setBad]=useState(false),[uploads,setUploads]=useState([]);
  const load=async()=>{const r=await apiRequest('/resumable/uploads');setUploads(r.uploads||[])};
  useEffect(()=>{if(app.connected)load().catch(()=>{});},[app.connected]);
  if(!app.connected)return null;
  const upload=async e=>{
    const file=e.target.files?.[0];if(!file)return;
    setBusy(true);setBad(false);setMsg('Dosya ve parçalar hazırlanıyor...');
    try{
      const {parts,meta}=await plan(file);
      let r=await apiRequest('/resumable/start',{method:'POST',body:JSON.stringify(meta)});
      const known=new Map((r.parts||[]).map(p=>[p.chunk_index,p.sha256]));
      for(let i=0;i<parts.length;i++){
        const digest=await sha(await parts[i].arrayBuffer());
        if(known.has(i)){if(known.get(i)!==digest)throw Error('Sunucudaki parça özeti farklı; dosya değiştirilmiş.');}
        else{
          const form=new FormData();form.append('file',parts[i],'part.jsonl');
          r=await apiRequest('/resumable/'+r.upload_id+'/chunks/'+i,{method:'POST',headers:{'X-Chunk-SHA256':digest},body:form});
        }
        setMsg(`${i+1} / ${parts.length} parça doğrulandı.`);
      }
      r=await apiRequest('/resumable/'+r.upload_id+'/finalize',{method:'POST'});
      setMsg(`Aktarım tamamlandı: #${r.batch_id} · ${r.accepted} kabul / ${r.rejected} ret.`);
      await app.refresh();await load();
    }catch(err){setBad(true);setMsg('Aktarım durdu: '+err.message+' — aynı değişmemiş dosyayı tekrar seçerek devam edin.');try{await app.refresh();await load()}catch{}}
    finally{setBusy(false);e.target.value='';}
  };
  return <Card className="space-top" title="Kesintiden devam eden JSONL aktarımı" description="En fazla 50 MiB / 160.000 satır. Parçalar tek aktarımda birleşir; tekrar gönderim aynı olayları çoğaltmaz.">
    <Notice warn>Dosya tamamlanmadan analiz başlatılmaz. Kısmi kayıtlar trafik sayımında görünebilir. Kesintide aynı dosyayı seçin; tamamlanmış eski aktarımı ayrıca seçebilirsiniz.</Notice>
    <label className="field-label" htmlFor="resumable-file">Devam edilebilir dosya aktarımı</label>
    <input id="resumable-file" type="file" accept=".jsonl" disabled={busy} onChange={upload}/>
    {msg&&<div role="status"><Notice warn={bad}>{msg}</Notice></div>}
    {uploads.length>0&&<div className="table-scroll"><table className="data-table"><thead><tr><th>Dosya</th><th>Parça</th><th>Kabul / ret</th><th>Durum</th></tr></thead><tbody>{uploads.map(u=><tr key={u.upload_id}><td>{u.filename} · #{u.batch_id}</td><td>{u.received_chunks.length}/{u.total_chunks}</td><td>{u.accepted}/{u.rejected}</td><td>{u.status==='complete'?'Tamamlandı':'Devam bekliyor'}</td></tr>)}</tbody></table></div>}
  </Card>;
}
