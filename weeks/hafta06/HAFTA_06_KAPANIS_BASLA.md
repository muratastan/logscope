# LogScope V9 — 3, 4 ve 6. hafta kapanış paketi

## Kapsam ve durum

Kaynak: LogScope proje öneri formundaki İP3–İP9 iş planı. Bu güncelleme yeni bir model sürümü değildir. V9 araştırma deneyleri ve önceki kodlar korunmuştur. Biblio-US17 kullanıcı tercihi doğrultusunda kapsam dışıdır; öneri formunda zorunlu veri kaynağı değildir.

| İş paketi | Planlanan görev | Durum |
|---|---|---|
| İP3 / Hafta 3 | Sekiz Locust senaryosu, EDA, kronolojik bölme, B0/B1 ilk metrikleri | Kod var; gerçek 8×5 HTTP koşusu ve kabul kanıtı eksik |
| İP4 / Hafta 4 | PostgreSQL migration, rol tabanlı giriş, CRUD, Swagger, .env | Kod var; canlı PostgreSQL smoke eksik |
| İP5 / Hafta 5 | React ekranları veri servisine bağlama, K-Means/DBSCAN/IF karşılaştırma | Kod ve çevrimdışı test var; gerçek React derlemesi ve yerel demo doğrulanmadı |
| İP6 / Hafta 6 | PrefixSpan, eğitim çekirdeğine DBSCAN uzaklığı, B2 ablasyonu, kalibrasyon ve hata analizi | Deneyler var; özgün B2 genelleme hedefi açık; gerçek Locust verisiyle tekrar gerekli |
| İP7 / Hafta 7 | Uçtan uca MVP (log → pencere → skor → açıklama → alarm) | Şimdilik ilerlenmedi |
| İP8 / Hafta 8 | Docker Compose dağıtımı, arka plan işçisi, canlı link | Şimdilik ilerlenmedi (yerel PG servisi yalnız İP4 doğrulaması için kullanılabilir) |
| İP9 / Hafta 9 | 20 kullanıcı, en az 10 dakika API performansı ve gizlilik testi | Şimdilik ilerlenmedi; kısa V9 pilotu nihai test değildir |

Panel p95 ≤15 sn, nihai uygulama performans ölçütüdür; plan bunu ayrı bir haftaya atamaz. MVP ve performans aşamasında gerçek tarayıcıyla doğrulanacaktır. Yeni araştırma modelini çalışan uygulamaya bu güncellemede entegre etmedik.

## 1. Windows CMD — kurulumu kontrol et

ZIP'i mevcut projenin yedeğini aldıktan sonra çıkartın. Eski `.venv` mevcut proje kökünde kullanılabilir; farklı klasöre taşıyarak kullanmak yerine gerekirse yeniden oluşturun. Organization Y yeniden ZIP'e eklenmedi; sende bulunan `organization-y.zip` dosyasını `datasets/harici/` altına koyun. X ve çevrimdışı simülasyon pakette kalır.

```cmd
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-dev.txt
.\.venv\Scripts\python.exe -m scripts.close_week3_4 status
```

Yukarıdaki ilk komut kurulum yapar, ikinci komut bağımlılıkların durumunu gösterir. Bu ortamda Django, Locust, psycopg ve Docker/PostgreSQL mevcut değildir. Bu nedenle canlı testlerin raporları `BLOCKED` durumundadır; birim testlerinin geçmesi canlı deneylerin tamamlanması değildir.

## 2. Hafta 4 — gerçek yerel PostgreSQL doğrulaması

Docker Desktop yüklü ve çalışır durumda olmalıdır. Alternatif olarak kendi yerel geliştirme PostgreSQL sunucunu başlatıp `--start-postgres` bayrağını kullanmadan çalıştırabilirsin. Yalnızca kişisel olmayan, geliştirme amaçlı boş/ayrı veritabanında çalıştır; smoke testi geçici içerik dosyasından kanonik test kayıtları ekler. Bu komut üretim veritabanları için değildir.

```cmd
.\.venv\Scripts\python.exe -m scripts.close_week3_4 postgres --start-postgres
```

`.env` yoksa komut rastgele yerel geliştirme parolalarıyla oluşturur; var olan `.env` değiştirilmez. Önceden oluşturulan PostgreSQL volume parolası `.env` ile aynı olmalıdır. Gerekirse mevcut değerleri kendin düzelt; veri silme/volume reset otomatik yapılmaz. `.env` dosyasını paylaşma. Yalnız localhost PostgreSQL kabul edilir. Komut migration'ları iki kez çalıştırarak checksum ve tekrar uygulanmama durumunu kontrol eder. Gerçek psycopg bağlantısı, FastAPI health/login/session/windows/hafta6 raporu, ≥27 kanonik tablo, test fixture'ı, oturum/senaryo ilişkileri ve yeniden içe aktarma reddini denetler. Smoke fixture sentetiktir; bu bir gerçek log deneyi veya performans testi değildir.

Çıktı: `reports/hafta3_4_kapanis/week4_postgres.json`. `passed:true` ve `PASS_LOCAL_POSTGRES_SMOKE` olmadıkça canlı doğrulama tamamlanmamıştır. Gerçek tarayıcı demo ve PostgreSQL yük testi sonraki aşamalardır.

## 3. Hafta 3 — Django + Locust

Önce kısa pilot (8 senaryo × 1 tohum × 1 dakika):

```cmd
.\.venv\Scripts\python.exe -m scripts.close_week3_4 locust-pilot
```

Bu komut ayrı yerel Django sunucusunu 127.0.0.1:8001 adresinde başlatır, yalnız yerel kontrollü test uç noktalarını açar, gizlilik filtreli JSONL kaydı alır ve sunucuyu kapatır. Pilot gerçek HTTP çalışırsa `pilot_integrity_passed:true` görünebilir; `passed:false` kalır, çünkü 120.000 istek, 1.200 pencere ve 5 trafik tohumu koşulları karşılanmamıştır. Önceden kullandığın 8001 portu doluysa `--port 8002` ekle. Gerçek siteleri hedefleme.

Tam koşu (4 normal + 4 sapma; 5 bağımsız trafik tohumu; varsayılan 2 sanal kullanıcı):

```cmd
.\.venv\Scripts\python.exe -m scripts.close_week3_4 locust-full
```

Varsayılan süre 34 dakika × 40 koşu = 1.360 dakika (22 saat 40 dakika) yük üretimidir; kurulum, geçiş ve doğrulama buna dahil değildir. Bu süre gerçek dakika pencereleri içindir; simülasyondan üretilen sahte zaman damgalarıyla kısaltılmaz. Tam veri üretimi için 2 kullanıcı başlangıç varsayımıdır, 20 kullanıcı gereksinimi Hafta 9 yük testine aittir. Tam koşuyu gerektiğinde Ctrl+C ile durdurup aynı komutla sürdür. Tamamlanmış koşular SHA256 ile kontrol edilerek atlanır; tamamlanmamış koşu yeni baştan çalışır. Koşu ayarını değiştirmeden devam et. Ham loglar/Locust CSV'leri `reports/hafta3_4_kapanis/full_capture/` altında kalır. Dosyalar büyük olabilir; disk alanını ve bilgisayarın uyku ayarlarını kontrol et.

Kabulün sonradan yeniden hesaplanması:

```cmd
.\.venv\Scripts\python.exe -m scripts.close_week3_4 verify-locust
```

Bu işlem gerçek koşu manifestini, SHA256, gizlilikli JSONL, senaryo davranışı, dakika sınırlarını, ≥120.000 olay, ≥1.200 karışmamış pencere, sekiz senaryo, beş tohum ve kronolojik bölme şartlarını denetler. Sonuç `week3_locust.json`; bir kontrol geçmezse `TARGET_NOT_MET` veya `INCOMPLETE_OR_INVALID`. Dosya tutarlılığı tek başına bağımsız HTTP kökeni kanıtı değildir; orijinal Django ve Locust raporları saklanmalıdır.

## 4. Hafta 6 — gerçek yerel trafik üzerinde model karşılaştırması

YALNIZ tam Locust kabul raporu `passed:true` olduğunda, yeni veri setinde eski referans B0/B1/B1+D/B1+S/B2 deneyini çalıştırın. V9'daki araştırma sonuçlarını üzerine yazmaz.

```cmd
.\.venv\Scripts\python.exe -m scripts.week6_train_evaluate --jsonl reports/hafta3_4_kapanis/full_capture/prepared/locust_labeled_events.jsonl --manifest reports/hafta3_4_kapanis/full_capture/prepared/scenario_manifest.csv --out reports/hafta6_live_locust --models-out models/hafta6_live_locust
```

Bu kod aynı kronolojik ayrımı kullanır; model ve eşik test etiketiyle öğrenilmez. F1≥0,80 ve FPR≤0,05 sonuçları elde edilmeden hedefi sağlanmış işaretlemeyin. Önceki Y B2-Consensus ilk grupta F1 %99,31 / FPR %2,16; ikinci grupta F1 %57,69 / FPR %0,73. Etiketli B2+L ayrı deney olarak tutulur. Bu güncellemede yeni bilimsel F1 sonucu üretilmedi.

## 5. Bu paket hazırlanırken yapılan gerçek kontroller

- Önceki V9 ZIP'i temel alındı, araştırma kodları ve sonuçları korundu.
- Yerel çalışma/bağımlılık kontrolü çalıştırıldı; Django/Locust/psycopg eksik, Docker yok.
- 88/88 Python testi geçti; yeni testler eksik bağımlılıkların başarıya dönüştürülmemesini kontrol ediyor.
- Locust'un zaman profilleri koşu süresine uyumlu yapıldı. Tam koşu ve pilot ayrı kaydediliyor. Django veritabanı ve log dosyası izole. PostgreSQL smoke fixture'ı her koşuda yeni tohum kullanacak şekilde düzenlendi.
- Canlı PostgreSQL veya Locust çalıştırıldığı iddia edilmemiştir. Bu paket yerel doğrulama altyapısının güncellemesidir; Hafta 6 tamamen bitmiş sayılmaz.
