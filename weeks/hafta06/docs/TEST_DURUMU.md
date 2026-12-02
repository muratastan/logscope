# LogScope — 2–6. hafta test ve doğrulama durumu (29 Ekim 2026)

## Bu çalışma ortamında gerçekten çalıştırıldı

- `python -m pytest -q`: **42 test geçti**. FastAPI+geçici SQLite, kimlik doğrulama/roller, anonim JSONL alan sözleşmesi, eğitim/test ayrımı, 5 seed Locust manifesti hazırlama ve dış etiketli gerçek JSONL model eğitimi testlerini içerir.
- `python -m scripts.week2_5_audit`: statik iş paketleri için testler **geçti** (27 tablo/225 alan/41 ilişki ve 19 ekran rota kaynak kontrolü).
- `cd frontend && npm run check:jsx`: **8 JavaScript/JSX kaynak dosyası, sözdizimi hatası yok**.
- `cd frontend && npm run check:routes`: **19/19** ekran rotası kaynak seviyesinde mevcut.
- `python -m scripts.week6_train_evaluate ...`: **142.726 offline sentetik JSONL olayı / 1.200 dakika** ile B0/B1/B1+D/B1+S/B2 yeniden eğitildi, testte karşılaştırıldı; veriler `reports/hafta6/` ve `models/hafta6/`.
- Yeni raporda **B2 test F1=0,5122, normal FPR=%1,67**; F1≥0,80 hedefi **sağlanmadı**. Sonuç yalnız çevrim dışı simülasyondur.
- Donmuş modele ayrı **80 dakikalık etiketlenmemiş sentetik JSONL** verildi: **80/80 uyarı**, eğitim trafiği medyanı 114 istek/dakika, yeni veri 14 istek/dakika. Sistem artık dağılım kayması uyarısı verir. Bu durum gerçek 80 saldırı anlamına gelmez.
- `backend/research_pg.py` canonical importer'da birden çok seed'in oturumlarını karıştırma hatası giderildi. Zaman sırasıyla split, JSONL/manifest sayı eşleme, UID bütünlük testleri eklendi.

## Bu ortamda henüz doğrulanamadı (tamamlandı sayılmaz)

- `python django_demo/manage.py test events`: Django burada kurulu değil; pip paket indirme DNS erişimi nedeniyle başarısız. Testler kaynakta ve CI'da bulunuyor.
- PostgreSQL Docker canlı migration/CRUD/canonical import: Docker ve psycopg burada erişilebilir değil. `17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat` ve `scripts/smoke_postgres_integration.py` yazıldı; GitHub Actions job'unda tetiklenecek, ancak CI sonucu henüz yok.
- React `npm install` / `npm run build`: bu ortamda paket kaynağına bağlantı kurulamadı; `vite` burada mevcut değil. Statik JSX/rota testi başarılı olmak **gerçek React build testiyle aynı değildir**.
- HTML demo 19 ekran gerçek Chromium tarayıcı QA: tarayıcı localhost ve file URL ziyaretleri ortam erişim ilkesi tarafından engellendi. Kaynak doğrulaması tarayıcı testi değildir.
- Gerçek Django + Locust 8 senaryo × 5 seed × 34 dakika, 120k+ HTTP isteği ve 1200+ gerçek dakika **henüz koşturulmadı**. Yalnız hazırlayıcı/kabul mantığı küçük dosya fixture'larıyla test edildi.
- Ayrı canonical `logscope.*` ve operasyonel `public.ui_*` API tablolarının tek ORM altında birleştirilmesi **açık**. Hafta 6 raporu FastAPI'de salt-okunur ayrı bir endpoint ile görüntülenir; bu bir ORM birleşimi değildir.
- API p95 <800ms / React panel p95 ≤15s / 20 eşzamanlı kullanıcı hedefleri **ölçülmedi**.

## Tekrarlama komutları

```powershell
# Proje kökünde (Windows)
16_HAFTA2_6_TEST_VE_DERLEME_WINDOWS.bat
17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat
13_HAFTA6_OFFLINE_JSONL_EGITIM_WINDOWS.bat
# Gerçek Locust 09+10 başarıyla tamamlandıysa:
14_HAFTA6_CANLI_LOCUST_VERISI_EGITIM_WINDOWS.bat
15_HAFTA7_YENI_LOG_SKORLA_WINDOWS.bat
```

Tüm sonuçlar dersin kendi yük testinde elde edildi gibi anlatılmamalıdır. Ayrıntılar: `docs/HAFTA6_VERISETI_MODEL_EGITIMI_VE_KABUL.md`.

## Ek doğrulama – 5 tohumlu ana offline veri seti

- `scripts.build_main_dataset`: **146.435 sentetik olay / 1.200 mantıksal dakika / 8 senaryo / 5 tohum** oluşturuldu. Bu hâlâ **0 gerçek Django/Locust HTTP isteği** demektir.
- `scripts.verify_main_dataset`: veri hacmi, senaryolar, 720/240/240 ayrımı, UID benzersizliği, anonim alanlar ve dakika sayıları kontrolü **PASS (yalnız offline)**.
- `scripts.export_main_features`: 1.200 satır ve etiket barındırmayan 10 sayısal özellik sütunu üretildi.
- `scripts.week6_train_evaluate` yeni ana veri seti: B1 F1=0,9417/FPR=%5,83; B2 F1=0,8789/FPR=%4,17. **Yalnız kolaylaştırılmış simülasyon testidir, gerçek başarı belgesi değildir.**
- `scripts.compare_external_datasets`: aynı request-level özelliğiyle **LogScope simülasyonu** denendi. Harici CSIC 2010 ve Biblio-US17 veri dosyaları çevrim dışı çalışma ortamında bulunmadığından `NOT_EVALUATED`; **gerçek harici karşılaştırma henüz yapılmadı**.
- `python -m pytest -q`: **42/42 test geçti**. Gerçek Django testleri, Locust, PostgreSQL canlı entegrasyonu ve npm build hâlâ açık.

Ayrıntılar: `docs/ANA_VERI_SETI_VE_HARICI_KARSILASTIRMA.md`.

## 29 Ekim 2026 – Son ek kontroller

- `PYTHONPATH=. pytest -q --junitxml=reports/validation/pytest_results.xml` : **49 geçti**. Yeni kapsam: donmuş model → HTTP API → SQLite alarm kalıcılığı ve tekrar çalıştırma, rol ile korunan model/kronolojik raporlar, Locust SHA-256 ve UUID, 3-fold eğitim/test bölünmesinin geleceği kullanmaması.
- `frontend/` dizininde `npm run check:jsx` : 8 JS/JSX kaynağı / 0 söz dizimi hatası; `npm run check:routes`: **19/19 rota** statik doğrulaması.
- Ana simüle model B2 F1: **0,8789**, normal FPR: **%4,17** (önceki test sayısı değişmedi). Üç ileri-zaman simüle değerlendirmede B2 ortalama F1 **0,8680**; B1+S ortalama **0,9061**. Bu nedenle B2'yi her durumda en başarılı göstermeyin.
- Tarayıcıyla offline HTML görsel QA denemesi **loopback isteğinin ortam tarafından engellenmesi** nedeniyle çalıştırılamadı. React production derlemesi (npm bağımlılıklarının indirilmesi), canlı Django/Locust 120k, Docker/PostgreSQL ve p95 servis testleri hâlâ doğrulanmadı.
- Gerçek HTTP ve kaynak doğrulaması için `09` → `10`; yeni üç fold için `20`; kalite kontrolleri için `21`; donmuş model ve alarm için `22` numaralı Windows betiklerini kullanın.
