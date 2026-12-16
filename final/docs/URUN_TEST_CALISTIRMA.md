# LogScope | Ürün testlerini çalıştırma

Bu belge birleşik kaynak sürümü içindir. Kurulum ve mevcut projeyi güncelleme için kökte BASLA_FINAL.md dosyasını okuyun. Ayrı eski yama ZIP dosyaları gerekmez.

## 2. Yerel test ve Docker

```cmd
.\.venv\Scripts\python.exe -m pytest -q tests/test_product_resumable.py tests/test_product_performance_metrics.py tests/test_v11_registry.py tests/test_v11_api.py
cd frontend
npm run build
cd ..
docker compose -f docker-compose.hafta8.yml config --quiet
docker compose -f docker-compose.hafta8.yml up -d --build postgres api
curl http://127.0.0.1:8000/api/health
```

Docker Desktop açık olmalı. Mevcut 8000 portundaki yerel API'yi kapatın. Sağlık yanıtında storage=postgresql beklenir. Uygulama http://127.0.0.1:8000/ adresinde; kılavuz Yardım Merkezi'nde veya /kullanici-kilavuzu.html adresinde. Önce normal demo hesabınızla giriş yapıp 15.856 kaydınızın hâlâ mevcut olduğunu doğrulayın. Yeni testler izole QA çalışma alanları oluşturur; mevcut çalışma alanını sıfırlamaz.

## 3. Ürün testleri: sırayla çalıştırın

İzole okuma yük testinde .env içinde LOGSCOPE_AUTO_ANALYZE=0 olmalı; ayar değişirse api konteynerini yeniden oluşturun. İşçi testi ayrı yapılır. Gerçek PostgreSQL servisiniz ve veri setiniz gereklidir. Test verisi varsayılan olarak mevcut offline 5-tohum JSONL dosyanızdır; performans fixture'ı yeni gerçek saldırı verisi değildir. Tam yük testi en az 120.000 geçerli kayıt ister. Uzun testleri kullanıcıya ait diğer servisler boşken, yalnızca yetkili localhost üzerinde çalıştırın.

```cmd
.\.venv\Scripts\python.exe -m scripts.product_runtime_qa
.\.venv\Scripts\python.exe -m scripts.week9_validate privacy
.\.venv\Scripts\python.exe -m scripts.product_performance smoke --quick
.\.venv\Scripts\python.exe -m scripts.product_performance load
.\.venv\Scripts\python.exe -m scripts.product_performance stress --max-users 80
.\.venv\Scripts\python.exe -m scripts.product_performance spike
.\.venv\Scripts\python.exe -m scripts.product_performance soak --soak-minutes 60
.\.venv\Scripts\python.exe -m scripts.product_replay --minutes 20
.\.venv\Scripts\python.exe -m scripts.product_coverage
```

Load: 20 eşzamanlı sanal istemci, aynı QA oturumu, en az 600 saniye gözlenen tam kullanıcı sayısı, >=1000 istek, API p95 <800 ms, sıfır hata (ek muhafazakâr ölçüt). Stress: 20→40→60→80 (sınır daha düşük seçilebilir); spike: 5→50→5; soak: 20 kullanıcı ve 60 dakika (ek önerilen profiller). Aşırı hata görülürse yük otomatik kesilebilir. Stress/spike/soak sonuçları kapasite gözlemi olup her koşul için p95 <800 ms zorunlu kabul edilmez. --quick ve --minutes 2 yalnız teknik pilot, resmi kabul değildir. Replay: 20 kayıtlı dakikanın gerçek zaman hızında oynatılması, kapanıştan React DOM görünürlüğüne p95 <=15 s; bu yeni gerçek HTTP toplama değildir.

Raporlar reports/urun_testleri/performance, replay, runtime, coverage dizinlerine yazılır. CPU/RAM host ölçümü ile Docker hizmet sayaçlarını karıştırmayın. Tarayıcı testleri ve tam yük burada çalıştırılmamıştır; gerçek ölçümler sizde oluşur.

## 4. Veri kurtarma ve işçi testi

Yedek testi öncesinde API/worker üzerinde kayıt yazmayı durdurun; PostgreSQL açık kalsın. Test ayrı yeni bir restore veritabanı oluşturur, mevcut veritabanına geri yükleme yapmaz. Özel .dump dosyası varsayılan olarak kullanıcı ev dizininde LogScope_private_backups klasöründe oluşur. GitHub'a yüklemeyin. Restore DB test kanıtı için bırakılır; disk alanını kontrol edin.

```cmd
.\.venv\Scripts\python.exe -m scripts.product_backup
```

İşçi testi için .env içinde LOGSCOPE_AUTO_ANALYZE=1 ve LOGSCOPE_WORKER_MODEL=reference ayarlayın. V11 yalnız bağımsız kabul kanıtı oluştuğunda açıkça seçilir.

```cmd
docker compose -f docker-compose.hafta8.yml --profile worker up -d --build api worker
.\.venv\Scripts\python.exe -m scripts.week8_worker_smoke
```

## 5. Nihai model ve ürün kabulü

Bağımsız V11 model testi için eski pilot veriyi testte tekrar kullanmayın. Tam 8 senaryo, 5 tohum, >=120.000 kontrollü HTTP isteği ve >=1200 tam pencere toplanmalı. Ayrıntılar docs/HAFTA07_10_TEST_PLANI.md dosyasında. Tam capture hazır olduğunda scripts.week7_v11 çalıştırılır. Eşiği son testten sonra tekrar ayarlamayın.

```cmd
.\.venv\Scripts\python.exe -m scripts.week7_v11
.\.venv\Scripts\python.exe -m scripts.product_acceptance
```

reports/urun_testleri/acceptance_matrix.json orijinal F1–F8 ve NF1–NF4 isterlerini değerlendirir. OPEN veya PARTIAL kalanlar gerçek kanıtla kapatılır. Otomatik kapsam %70, yük p95 <800 ms, panel p95 <=15 s, model F1 >=.80/FPR <=.05 hedefleri peşinen sağlanmış değildir. Kullanıcı kabulü, gerçek tarayıcı ekran görüntüleri, OWASP ve bağımlılık taraması, saat/rota bağlamlı profil, alarm izlenebilirliği, gerçek canlı dağıtım ve final video/release ayrıca tamamlanmalıdır.

Kullanıcı kılavuzu: docs/LogScope_Kullanici_Kilavuzu.docx (6 sayfa). Ürün içinde HTML sürümü de var. Gerçek ekran görüntüleri ve v1.0 numarası son kabulden sonra eklenebilir. Mevcut ödeme, gerçek e-posta ve ticari plan ekranları prototip özelliğidir; aktif hizmet değildir.
