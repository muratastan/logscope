# LogScope – Hafta 6/7 gelişmiş doğrulama (29 Ekim 2026)

**Proje ekibi:** Murat Astan (230291021) ve Elif Feyza Ünal (230291033).

## Bu revizyonda yapılanlar

1. `backend/research_training.py`: Tutulan test pencerelerinde **sekiz senaryonun her biri için** B0, B1, B1+D, B1+S ve B2 yakalama/yanlış alarm oranları. Bunlar genel F1'in yerini almaz; her senaryonun tek sınıflı alt örneklemlerine yanıltıcı F1 atanmaz.
2. `scripts/rolling_backtest.py`: Beş tarihsel tohum bloğundan **üç ayrı ileri-zaman test dönemi** (test seed 42, 71, 97). Bir önceki tohum doğrulama, daha önceki tohumlar eğitim, gelecek tüm veriler hariç. Her fold'da rota referansları, scaler, K-Means, DBSCAN, IF, PrefixSpan ve eşikler sıfırdan ve yalnız izinli geçmişten oluşturulur. Bu deney asıl **%60/%20/%20** testinin *ekidir*, yerine geçmez.
3. `scripts/run_locust_matrix.py`, `scripts/prepare_locust_dataset.py` ve `scripts/verify_live_runs.py`: Kaynak koşu segmenti SHA-256, UUID oturum kontrolü, run-manifest bağlantısı, HTTP sınıfı/durum testi ve UTC süre kontrolü. Bu kontroller yalnız verinin beyan edilen kaynaklarıyla tutarlı olduğunu gösterir; gerçek HTTP kökeninin dışarıdan bağımsız kanıtı değildir.
4. `backend/fullstack.py` ve React Model Merkezi: `/api/research/week6` artık hazırsa en güncel beş tohumlu **ana offline model raporunu** açar; ayrıca `/api/research/rolling-backtest` ile tarihsel test karşılaştırması sunar. Canlı Locust raporu üretildiğinde yerel olarak önceliklidir ve kökeni özellikle *beyan edilmiş* olarak işaretlenir.
5. **Hafta 7 uçtan uca donmuş model yolu:** `/api/ingested/analyze-trained` yüklenmiş anonim JSONL olaylarını, **yeniden eğitim yapmadan**, sabit yerel `.joblib` ile M1–M4/B2 puanlarına dönüştürür. Eşik aşımı veritabanına **ML-...** alarm kaydı olarak yazılır; model SHA-256 ve "doğrulanmış saldırı değil" uyarısı delile işlenir. Aynı model + dakika ikinci kez alarm yaratmaz. React **Veri Kaynakları** sayfasında yeni analiz düğmesi ve sonuç tablosu vardır; Alarm Merkezi'nden ML alarm detayı açılır.
6. `scripts/project_readiness.py`: Dosya varlığı, offline deney ve gerçek HTTP/React/PostgreSQL kabul koşullarını birbirinden ayırarak `reports/PROJE_KABUL_DURUMU.json` çıktısını üretir.

## Bağımsız simülasyon test sonuçları

Özgün ana veri: **146.435 simüle olay, 1.200 dakika, 8 senaryo, 5 seed**; gerçek HTTP = **0**. Sabit %60/%20/%20 ayrımında B2 test F1 = **0,8789**, normal FPR = **%4,17**. İleri-zaman doğrulama testleri:

| Yöntem | Ortalama F1 (3 dönem) | En düşük F1 | Ortalama normal FPR | Her iki hedefi karşılayan test dönemi |
|---|---:|---:|---:|---:|
| B1 | 0,8575 | 0,6957 | %2,78 | 1/3 |
| B1+D | 0,8605 | 0,8406 | %2,50 | 3/3 |
| B1+S | **0,9061** | 0,8704 | %3,06 | 3/3 |
| B2 | 0,8680 | 0,8558 | %2,50 | 3/3 |

Bu sonuçlar **simülasyonun özelliklerine duyarlıdır**. Deneyler eğitim verilerinde örtüşür; üç fold bağımsız beş gerçek deney veya %95 güven aralığı değildir. Teste bakılarak sonradan model eşikleri değiştirilmemelidir. B2'nin en iyi F1'i vermemesi bir sonuçtur; saklanmamalıdır.

## Windows çalıştırma sırası

- `00_KURULUM_WINDOWS.bat` – bağımlılıkları ve yerel `.env` oluşturun, varsayılan parolaları değiştirin.
- `21_KALITE_KAPISI_WINDOWS.bat` – Python testleri, ana simülasyon kabulü, React statik söz dizimi ve rota envanteri.
- `20_HAFTA6_KRONOLOJIK_KARSILASTIR_WINDOWS.bat` – üç ileri-zaman dayanıklılık deneyi. Çıktı: `reports/rolling_backtest/`.
- `01_DJANGO_WINDOWS.bat` ve `09_HAFTA3_LOCUST_WINDOWS.bat` – **yalnız yerel** Django/Locust gerçek HTTP verileri; 40 koşuluk tam matris uzun sürer ve kaldığı yerden ilerler.
- `10_HAFTA3_ETIKET_KABUL_WINDOWS.bat` – 40 koşunun orijinal dosya SHA-256/UUID/senaryo doğrulaması; sonra 120.000 gerçek HTTP / 1.200 belirsiz olmayan dakika / 5 seed / 8 senaryo ve kronolojik ayrım kabulü.
- `14_HAFTA6_CANLI_LOCUST_VERISI_EGITIM_WINDOWS.bat` – gerçek HTTP kökenli kayıtlar ayrı çıktı/model dizinine eğitim.
- `02_FASTAPI_WINDOWS.bat`, `03_REACT_WINDOWS.bat` – React > Veri Kaynakları > JSONL Yükle > **Eğitilmiş modelle puanla** > Alarm Merkezi > ML alarm detayı.
- `22_HAFTA7_DONMUS_MODEL_ALARM_TEST_WINDOWS.bat` – yeni SQLite / HTTP API uçtan uca kabul testi.
- `17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat`, `16_HAFTA2_6_TEST_VE_DERLEME_WINDOWS.bat` – kendi Windows bilgisayarınızda Docker/PostgreSQL ve React build doğrulaması.

## Henüz tamamlanmış sayılmayan işler

Bu çalışma ortamında Django, Locust, psycopg, Docker ve npm paketlerini indirmek mümkün olmadı; ağ bağlantısı ve browser loopback izni yoktur. Bu yüzden gerçek Django HTTP, canlı PostgreSQL migration, gerçek React build, 20 kullanıcı API p95 ve panel güncelleme gecikmesi **doğrulanmamıştır**. Kodlarda entegre testler ve CI taslağı vardır; sonuçları Windows/CI ortamında ayrıca kaydedin.

**Haricî CSIC 2010 / Biblio-US17**: Kaynaklar hazır olmayınca F1 uydurulmadı. Bu veri setleri ortak istek-seviyesi özellikleri için ayrık bir deneydir; dakika/süre/oturum içeren B2 araştırmasıyla doğrudan kıyaslanmaz.

## Gözden kaçan sapma türü: nadir rota

Sabit birincil offline testte `anomaly_rare_route` senaryosunun **30 penceresinden yalnız 8'i B2 alarmı** aldı (yakalama **%26,67**). Aynı testte B1 23/30, B1+S 22/30 yakaladı; 5xx, gecikme ve başarısız giriş senaryolarında B2 30/30 tespit etti. Dolayısıyla toplam F1 ≥0,80 sonucunu tüm sapma türlerinde aynı başarı varmış gibi sunmak yanlıştır. Sonraki geliştirme için nadir rota ve kısa oturum özelliklerinin *eğitim/doğrulama aşamasında* iyileştirilmesi, ardından **dokunulmamış yeni bir test setinde** sınanması gerekir. Mevcut test sonuçlarına göre eşik ayarlamak yeni test üzerinde ölçüm yanlılığı oluşturur.
