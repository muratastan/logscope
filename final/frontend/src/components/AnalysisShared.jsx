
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
        local_locust_declared:'Yerel Locust modeli',
        v11_controlled_live_http:'V11 – kontrollü gerçek HTTP'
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
