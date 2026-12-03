# LogScope - Kisa Hafta 3/4/6 pilotu

Bu tam proje paketi V9 Hafta06 Kapanis kodunu ve hizli pilot guncellemesini birlikte icerir. Ayrica yama uygulamaya gerek yoktur. Organization Y arsivi bu kucuk pakete dahil degilse datasets/harici/organization-y.zip konumuna kopyalayin. Tam 40 kosu yerine 8 yerel HTTP
senaryosunu 2 dakika ve 1 trafik tohumu ile calistirir. Bu toplam 16 dakika
trafik uretimidir; baslatma ve gecis sureleri ayridir. Biblio-US17 gerekli degildir.
Yalnizca kendi yerel Django test sunucunuzda calistirin.

Windows CMD, mevcut proje kok klasorunde:

```cmd
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.close_week3_4 status
```

1. Docker Desktop veya yerel PostgreSQL hazir ise ayri yerel gelistirme
veritabaninda gercek migration ve CRUD smoke testi:

```cmd
.\.venv\Scripts\python.exe -m scripts.close_week3_4 postgres --start-postgres
```

Yerel PostgreSQL onceden calisiyorsa `--start-postgres` kullanmayin; `.env`
ayarlarinin yerel DB ile eslestiginden emin olun. Sonuc `reports/hafta3_4_kapanis/week4_postgres.json`.
Yalniz `passed:true` ve `PASS_LOCAL_POSTGRES_SMOKE` gercek basariyi gosterir.

2. Gercek HTTP pilotu (8 x 2 dakika, iki sanal kullanici):

```cmd
.\.venv\Scripts\python.exe -m scripts.close_week3_4 locust-pilot --pilot-minutes 2
```

Port doluysa `--port 8002` ekleyin. Tamamlanan kosular ayni ayarla tekrar
baslatildiginda atlanir. Django loglari ve Locust CSV'leri
`reports/hafta3_4_kapanis/pilot_2m_u2/` altindadir. Bir dakikalik eski pilot
ayri klasorde kalir. Pilot raporunda `pilot_integrity_passed:true` beklenir;
`passed:false` dogrudur, tam veri kabul testi yapilmamistir.

3. Pilot uzerinde sabit referans modeli degerlendirin:

```cmd
.\.venv\Scripts\python.exe -m scripts.score_quick_pilot
```

Referans B0-B2 mevcut offline simülasyonun egitim/dogrulama bolumlerinde
ayni kurallarla yeniden egitilir ve esikleri sabitlenir; pilot etiketleri
sadece tahminden sonra kullanilir. Bu, V9 B2-Consensus degildir. Modelin
sisteminizdeki sklearn surumu ile olusturulmasi pickle uyumsuzluk riskini
azaltir. Sinir dakikalari ve gozlemlenmeyen dakikalar disarida kalir.
Sonuc `reports/hafta6_quick_pilot/quick_pilot_report.json` ve tahmin CSV'leridir.
Bu kucuk tek-tohum pilotu %80 F1 hedefinin nihai kaniti degildir.

Tam 120000 gercek HTTP istegi, 1200 gercek dakika ve bes bagimsiz trafik tohumu
icin orijinal `locust-full` komutu korunmustur. Pilot veya offline veriyi bu
hedefi tamamlamis gibi raporlamayin. Sure kisitinda danismandan pilot kapsam
kabulunu isteyin; plan degisikligi onay olmadan yapilmis sayilmaz.

Bu yamanin dort odakli birim testi gecmistir. Django, Locust, psycopg ve
PostgreSQL bu ortamda bulunmadigi icin canli pilot veya PG sonucu uretilmemistir.
