# LogScope · VS Code'da Tek Proje / Başlangıç Deposu

**Fırat Üniversitesi — Yapay Zekâ ve Veri Mühendisliği Tasarımı**

**EN GÜNCEL: Mevcut aşamada derin kalite geliştirmesi (yeni haftaya geçmeden):** [`docs/MEVCUT_ASAMA_DERIN_KALITE_GELISTIRMESI.md`](docs/MEVCUT_ASAMA_DERIN_KALITE_GELISTIRMESI.md). İlk kontrol: `MEVCUT_ASAMA_DERIN_TEST_WINDOWS.bat`. 68 Python testi ve 146.435 çevrim dışı olayla gerçek FastAPI–SQLite–donmuş model–alarm duman testi geçmiştir; canlı Django/Locust/PostgreSQL ve React üretim derlemesi ayrı kabul ister.


**Mevcut aşama için son kod düzeltmeleri:** [`docs/MEVCUT_ASAMA_GELISTIRME_VE_KALITE_RAPORU.md`](docs/MEVCUT_ASAMA_GELISTIRME_VE_KALITE_RAPORU.md). Bu revizyonda ileri haftaya geçilmedi; kaynak UID izolasyonu, batch bazlı puanlama, alarm tutarlılığı ve deneysel rota modeli eklendi. **Gerçek Django/Locust ve PostgreSQL kabulü hâlâ açık.**

Bu repo, dersteki öneri formunun Django → anonim JSONL → PostgreSQL → FastAPI → React ve M1–M4 mimarisini uygulamaya dökmek için hazırlanmıştır. Proje henüz müşteri ortamında kullanıma hazır değildir.

## VS Code'da ilk yapacağınız işler

1. ZIP'i çıkarıp **`logscope.code-workspace`** dosyasını açın.
2. `docs/KURULUM_WINDOWS_VSCODE.md` adımlarını izleyin.
3. **Önce Django**'yu `http://127.0.0.1:8001/` adresinde açın; katalog/arama/form HTML şablonlarını görün.
4. **Sonra FastAPI**'yi `http://127.0.0.1:8000/api/docs` adresinde açın.
5. **Sonra React**'i `http://127.0.0.1:5173/` adresinde açın. Menüden 19 ekranı gezin.
6. **Son olarak PostgreSQL**'i Docker ile başlatın; `LOGSCOPE_USE_POSTGRES=1` yaparak API'yi bağlayın.

## Dosya yapısı

```text
LogScope_VSCode_Projesi/
├── .vscode/                 VS Code görevleri, debugger ve eklenti önerileri
├── frontend/                React + JSX/HTML + CSS, 19 ürün ekranı
│   └── src/{pages,components,services}/
├── backend/                 FastAPI, SQLAlchemy, M1-M4 analiz kodu
│   ├── fullstack.py          API
│   └── analysis.py           ML deney ve yüklenmiş JSONL analizi
├── django_demo/             Kontrollü Django trafik üretim sitesi
│   ├── templates/            Gerçek HTML şablonları
│   ├── static/               CSS
│   ├── events/middleware.py  Anonim JSONL erişim kaydı
│   └── loadtest/locustfile.py 8 senaryo
├── db/                      PostgreSQL araştırma SQL'i ve veri sözlüğü
├── diagrams/drawio/         22 teknik diyagram, gruplar halinde
├── docs/                    Kaynak öneri, 10 haftalık plan, kurulum
├── ornek_veri/              Sentetik örnek JSONL
├── prototip/                Çevrimdışı açılabilen 19 ekran HTML demo
├── tests/                   API ve klasör testleri
├── scripts/                 Yerel servis başlatıcıları
├── docker-compose.yml      PostgreSQL ve isteğe bağlı API container
├── .env.example             Güvenli ayar şablonu
└── logscope.code-workspace  VS Code tek çalışma alanı
```

## Çalışan kısımlar ile planlananları ayırın

- **Mevcut:** 19 React sayfa bileşeni ve 19 ekranlık HTML demo; önceki yerel FastAPI+SQLite testleri; sentetik M1–M4 hesaplamaları; Django HTML şablonları ve mahremiyet filtreli JSONL middleware kaynak kodu.
- **Kurulum doğrulaması gereken:** React `npm run build`, Django/Locust canlı testleri, PostgreSQL Docker başlatma.
- **Henüz yapılmamış araştırma koşulları:** Gerçek Django/Locust ile 120.000 istek; 5 tohumlu kontrollü eğitim/test tekrarları; PostgreSQL canonical model–API tam entegrasyonu; p95 yük testleri; F1≥0.80 hedefinin sağlanması.

19 ekranın tıklama haritası: [docs/19_EKRAN_HARITASI.md](docs/19_EKRAN_HARITASI.md).

Detaylı haftalık yol haritası: **[docs/HAFTA_HAFTA_YOL_HARITASI.md](docs/HAFTA_HAFTA_YOL_HARITASI.md)**.

---

## Yeni: 2–5. hafta bütünleşik çalışma paketi

**Başlangıç:** `HAFTA2_5_KURULUM_VE_TESLIM_TR.md`.

**Kanıt ve sınırlar:** `docs/hafta2_5/HAFTA2_5_TESLIM.md`. W3 çevrim dışı veri `reports/hafta3/`, W5 yöntem karşılaştırması `reports/hafta5/`, SQLite API uçtan uca test özeti `reports/hafta4/e2e_local_smoke.json`.

**Test:** `08_HAFTA2_5_TEST_WINDOWS.bat`. Gerçek localhost Locust matrisi: `09_HAFTA3_LOCUST_WINDOWS.bat`, kabul raporu: `10_HAFTA3_ETIKET_KABUL_WINDOWS.bat`. Canonical PostgreSQL migration: `11_HAFTA4_POSTGRES_MIGRATION_WINDOWS.bat`.

**Kodun önemli ayrımı:** 27 tabloluk `logscope.*` **araştırma** PostgreSQL şeması ile `ui_*` **operasyonel API** şeması şu anda birlikte bulunur. `scripts/import_canonical_postgres.py` araştırma veri aktarımını yapar; bunlar henüz tek ORM altında birleştirilmedi. Başarım hedefleri doğrulanmış sonuç değildir.

---

## 29 Ekim 2026 — Yeni Hafta 6 eğitimi ve 2–5. hafta onarımları

**Öncelikle okuyun:** [`docs/HAFTA6_VERISETI_MODEL_EGITIMI_VE_KABUL.md`](docs/HAFTA6_VERISETI_MODEL_EGITIMI_VE_KABUL.md).

Önceki paketteki sentetik agregat model denemesine ek olarak, artık **gerçek JSONL satırlarını yeniden toplayıp özellik çıkaran** ve senaryo etiketli CSV ile **B0/B1/B1+D/B1+S/B2'yi sabit kronolojik testte** ölçen araştırma hattı vardır: `backend/research_training.py`, `scripts/week6_train_evaluate.py`.

- `13_HAFTA6_OFFLINE_JSONL_EGITIM_WINDOWS.bat`: verilen **offline simülasyon** JSONL ile tekrarlanabilir eğitim, `reports/hafta6/` raporları ve yerel `models/hafta6/` artefaktı.
- `14_HAFTA6_CANLI_LOCUST_VERISI_EGITIM_WINDOWS.bat`: yalnız **kabul testini geçen gerçek Locust kayıtları** için `reports/hafta6_live/` / `models/hafta6_live/`.
- `15_HAFTA7_YENI_LOG_SKORLA_WINDOWS.bat`: donmuş modelle yeni **etiketsiz** kayıtları puanlama ve dağılım kayması kontrolü.
- `16_HAFTA2_6_TEST_VE_DERLEME_WINDOWS.bat`: Python + Django + React test ve build. `17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat`: canlı PostgreSQL kontrolü.
- `GET /api/research/week6`: giriş yapmış kullanıcıya offline veya hazırsa canlı JSONL araştırma karşılaştırmasının **salt-okunur** özetini gösterir; Model Merkezi paneline bağlandı.

**Doğrulanmış (önceki paket):** 35 Python testi, 19 React rota envanteri/JSX statik kontrol, 142.726 offline JSONL yeniden eğitimi ve 80 dakika donmuş model puanlama. **Doğrulanmamış:** gerçek Locust 120k+/1200 dakika, canlı PostgreSQL, Django testleri, npm React build ve tarayıcı QA (bu ortamda gerekli paket/ağ hizmetleri sağlanamadı). Bu ayrım `docs/TEST_DURUMU.md` içinde kayıtlıdır.

---

## 29 Ekim 2026 – Ana veri seti ve haricî araştırma karşılaştırmaları

**İlk okunacak belge:** [`docs/ANA_VERI_SETI_VE_HARICI_KARSILASTIRMA.md`](docs/ANA_VERI_SETI_VE_HARICI_KARSILASTIRMA.md).

`datasets/ana/` içinde **146.435 offline simüle olay, 1.200 sentetik dakika, 8 senaryo ve 5 tohum** bulunur; dış etiket CSV'si, özellik tablosu, veri kartı, SHA256 ve bağımsız kontrol raporu eklenmiştir. `reports/ana_veri_model/` yeni 5 tohumlu B0-B2 eğitim çıktıları içerir. **Gerçek Django/Locust HTTP deneyi henüz çalıştırılmamıştır**; öneri formundaki 120k gerçek HTTP ve 1200 gerçek dakika hedefleri için `09` ve `10` numaralı betikler hâlâ zorunludur.

Windows'ta tekrar üretim `18_ANA_VERI_SETI_OFFLINE_URET_KONTROL_WINDOWS.bat`; hazır CSIC ve Biblio-US17 dosyaları indirildikten sonra ek karşılaştırma `19_HARICI_VERI_SETI_KARSILASTIR_WINDOWS.bat`. Henüz indirilmemiş haricî veri setleri için metrik **üretilmedi**. Ortak özellikler yalnız **istek düzeyi** olduğu için bu F1, dakikalık B2 F1'inden ayrı raporlanmalıdır.

**Son paket doğrulaması:** Ana simüle veri seti ve harici veri okuma modüllerinin testleri eklendikten sonra `pytest -q` **42/42** geçti.

---

## 29 Ekim 2026 – Gelişmiş sürüm (Hafta 6 ve 7 araştırma entegrasyonu)

Yeni geliştirmeler için **[`docs/HAFTA7_GELISTIRME_VE_DOGRULAMA.md`](docs/HAFTA7_GELISTIRME_VE_DOGRULAMA.md)** belgesinden başlayın.

- `20_HAFTA6_KRONOLOJIK_KARSILASTIR_WINDOWS.bat`: 5 simülasyon tohumundan üç **ileriye dönük** eğitim/doğrulama/test dönemi; etiket ve gelecek veri sızıntısı önlenir.
- `21_KALITE_KAPISI_WINDOWS.bat`: Python testleri, simülasyon veri kabulü ve React kaynak denetimi.
- `22_HAFTA7_DONMUS_MODEL_ALARM_TEST_WINDOWS.bat`: FastAPI + yüklenmiş JSONL + **önceden eğitilmiş sabit M1-M4/B2** + SQLite alarm detayı uçtan uca testi.
- React **Veri Kaynakları → Eğitilmiş modelle puanla ve alarmları kaydet** özelliği gerçek API endpoint'ini (`POST /api/ingested/analyze-trained`) kullanır. Eşik aşımı alarmları tekrar üretilemez şekilde sürümlü `ML-...` kimliğiyle saklanır; *tekrar eğitim yapılmaz*.
- `GET /api/research/week6` en yeni ana 5-tohumlu simülasyon raporunu, `/api/research/rolling-backtest` üç test dönemi karşılaştırmasını ve sekiz ayrı senaryo için performansı sunar.
- `10_HAFTA3_ETIKET_KABUL_WINDOWS.bat` orijinal Locust kaynak dosyalarını **SHA-256, UUID, zaman ve senaryo** açısından kontrol eder; 120.000 gerçek HTTP ve 1.200 dakika kabulü hâlâ **AÇIK**.
- `reports/PROJE_KABUL_DURUMU.json` otomatik bir proje kabul kanıtıdır; dosya veya statik kod varlığını canlı test sanmaz.

**Bu revizyonun yerel test kanıtı:** `reports/validation/pytest_results.xml` içindeki **49 başarılı Python testi**; ayrıca 19 React ekranı için statik JSX/rota denetimleri geçti. Django/Locust, Docker/PostgreSQL, npm production build, görsel tarayıcı testi ve performans p95 bu ortamda yapılmadı. **Bu sonuçlar tam teslim/üretim kabulü değildir.**
