import React,{useEffect,useState} from 'react';
import {Card,Notice} from './Common';
import {apiRequest} from '../services/api';
const fmt=v=>v==null?'Veri yok':Number(v).toLocaleString('tr-TR',{maximumFractionDigits:4});
export default function ModelEvidence({app}){
 const [data,setData]=useState(null),[error,setError]=useState('');
 const wid=app.currentUser?.workspace_id;
 useEffect(()=>{let active=true;setData(null);setError('');if(app.connected){apiRequest('/research/v11/profile').then(d=>{if(active)setData(d)}).catch(e=>{if(active)setError(e.message)})}return()=>{active=false}},[app.connected,wid]);
 return <Card className="space-top" title="V11 · Donmuş model kanıtları" description="Normal eğitim kümesi; yeniden eğitim veya eşik değişikliği yapılmaz.">
 {!data?<Notice warn>{error||(!app.connected?'Sunucuya giriş gerekir.':'Model özeti yükleniyor...')}</Notice>:<>
 <p className="small">Sürüm: {data.model_version} · Seed: {data.seed} · Ölçekleyici: {data.scaler} · Eğitim dakikası: {fmt(data.normal_train_windows)} · B2 eşiği: {fmt(data.thresholds.B2)}</p>
 <p className="small muted" style={{overflowWrap:'anywhere'}}>SHA-256: {data.artifact_sha256}</p>
 <h3>M1 · K-Means normal trafik küme profilleri</h3><div className="table-scroll"><table className="data-table"><thead><tr><th>Küme</th><th>Eğitim dk.</th><th>Merkez istek*</th><th>Merkez p95 ms*</th><th>4xx*</th><th>5xx*</th></tr></thead><tbody>{data.kmeans.map(c=><tr key={c.cluster}><td>{c.cluster}</td><td>{fmt(c.windows)}</td><td>{fmt(c.center_requests)}</td><td>{fmt(c.center_p95_ms)}</td><td>{fmt(c.center_rate_4xx==null?null:c.center_rate_4xx*100)}%</td><td>{fmt(c.center_rate_5xx==null?null:c.center_rate_5xx*100)}%</td></tr>)}</tbody></table></div><p className="small muted">* Ters ölçeklenmiş küme merkezi; ham aritmetik ortalama değildir.</p>
 <h3 className="space-top">DBSCAN yoğunluk kümeleri</h3><p className="small">Eps: {fmt(data.dbscan.eps)} · MinPts: {data.dbscan.min_samples} · Gürültü: %{fmt(data.dbscan.noise_ratio*100)} {data.dbscan.fallback?'· Çekirdek bulunamadı; normal referans yedeği kullanılıyor.':''}</p>
 <div className="table-scroll"><table className="data-table"><thead><tr><th>Küme</th><th>Eğitim dk.</th></tr></thead><tbody>{data.dbscan.clusters.map(c=><tr key={c.cluster}><td>{c.cluster===-1?'Gürültü (-1)':c.cluster}</td><td>{fmt(c.windows)}</td></tr>)}</tbody></table></div>
 <p className="small">Normal yaygın rota şablonları: {data.common_routes.join(' · ')||'Veri yok'}</p>
 <h3 className="space-top">M3 · PrefixSpan sık alt dizileri</h3><p className="small">Eğitim oturum dizisi grubu: {fmt(data.train_sequence_groups)}. Yetersiz geçmişte M3 dışlanır, kalan ağırlıklar yeniden ölçeklenir.</p>
 {data.patterns.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Rota dizisi</th><th>Destek</th><th>Göreli destek</th></tr></thead><tbody>{data.patterns.map((p,i)=><tr key={i}><td className="mono">{p.sequence.join(' → ')}</td><td>{fmt(p.support_count)}</td><td>%{fmt(p.relative_support*100)}</td></tr>)}</tbody></table></div>:<Notice>İzinli sık alt dizi verisi yok.</Notice>}
 <h3 className="space-top">Normal bitişik rota geçişleri</h3>{data.normal_transitions.length?<div className="table-scroll"><table className="data-table"><thead><tr><th>Geçiş</th><th>Eğitim sayısı</th></tr></thead><tbody>{data.normal_transitions.map((p,i)=><tr key={i}><td className="mono">{p.sequence.join(' → ')}</td><td>{fmt(p.count)}</td></tr>)}</tbody></table></div>:<Notice>Geçiş referansı yok.</Notice>}
 </>}
 </Card>
}
