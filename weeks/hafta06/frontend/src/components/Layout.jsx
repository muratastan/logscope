import React from 'react';
import {navItems} from '../data';
import {Badge,Icon} from './Common';
export const Brand=()=> <a href="#/" className="brand"><span className="mark"><Icon size={23}/></span><span>Log<span>Scope</span></span></a>;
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

export function PublicLayout({children}){return <div className="public-view"><header className="public-top"><Brand/><nav><a href="#/">Ürün</a><a href="#/pricing">Paketler</a><a href="#/login">Giriş</a><a href="#/register">Kayıt</a></nav></header><div className="public-center">{children}</div></div>}
