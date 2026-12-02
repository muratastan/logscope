# LogScope V9 — gerçek kayıt doğrulaması, B2-Consensus ve canlı API pilotu

## Önce bu durumu okuyun

V1–V8 kodları ve sonuçları korunmuştur. X ve Y gerçek web sunucusu kayıtlarıdır (Zenodo DOI 10.5281/zenodo.20001206). Kullanıcı tarafından verilen arşivlerin MD5 değerleri resmi kayıtla eşleşmiştir: X `b4bf79effa6f3ee1b9e53f278d916620`, Y `b1925ff7f043c391d501cfd404e0df10`. Kaynak etiketleri YAML kurallarından türetilmiştir; bizim HTTP alanı uyarlamamız birebir log2timeline çalıştırması değildir. Kural-negatif = kesin normal veya uzman doğrulaması demek değildir. Simülasyon ve gerçek HTTP arşiv deneyleri ayrı tutulur.

V8 yerel dört sunucu deneyinde B2+L F1 %98,98 / FPR %0,04; etiketli HGB %99,96 / %0,04. V8 X→Y sabit HGB aktarımında tüm Y için dakika F1 %0,81 / FPR %0,13. Dolayısıyla yerel başarı kaynaklar arası aktarım kanıtı değildir.

## 1. V9 model geliştirmesi

Normal eğitim kayıtlarından yanıt boyutunun çok ölçekli sıklığı, yakın normal yanıt profiline uzaklık, kaba URL yapısına koşullu uzaklık, istemci-dakika maksimumu ve dakika dağılımları hesaplanır. Doğrudan YAML eşleşmeleri, ham kullanıcı aracısı, durum kodu, ham kimlik veya URL metni model özelliği değildir. Kimlik sadece istemci gruplamak için kullanılır. Kaynak kuralları ile yanıt profilleri arasındaki dolaylı korelasyon devam edebilir. Eğitimde normal referansa kendi örneği de dahil olduğundan bazı yakınlık özellikleri normal eğitimde sıfır/sabit olabilir; bu durum K-Means'te farklı küme sayısını azaltabilir. Bu bir model geliştirme sınırlamasıdır; bağımsız doğrulama şarttır.

K-Means + DBSCAN yoğunluk, Isolation Forest izolasyon ve PrefixSpan dizi sinyalleri korunmuştur. Eğitim bölümü %60, doğrulama %20, test %20, gözlemlenen dakikalar kronolojik sıralıdır. Normal model bileşenleri yalnız kural-negatif eğitim dakikalarından öğrenir. Eşik ve yapılandırma seçimleri doğrulama F1'ini maksimize ederken genel FPR <= %3,5 ve en az 100 negatif dakika olan doğrulama alt bloklarında FPR <= %5 uygular. Test etiketi eşik seçiminde kullanılmaz. Test daha önce V8'de görüldüğü için ilk grubun sonucu keşifsel geliştirmedir.

| Deney | İstek | Test dakikası | F1 | FPR | Her iki hedef |
|---|---:|---:|---:|---:|---|
| Grup 1 (en küçük dört tam vhost), V9 B2, beş tohum ortalaması | 321.502 | 7.816 | %93,84 | %26,42 | 2/5 tohum |
| Grup 1, V9 B2-Consensus (5/5 oy) | 321.502 | 7.816 | %99,31 | %2,16 | Evet, bu geliştirme grubunda |
| Grup 2 (boyuta göre sıradaki dört tam vhost), V9 B2, beş tohum ortalaması | 557.452 | 7.774 | %57,69 | %0,73 | 0/5 tohum |
| Grup 2, V9 B2-Consensus (5/5 oy) | 557.452 | 7.774 | %57,69 | %0,73 | Hayır |

Consensus kararı: ayrı ayrı doğrulama üzerinde kalibre edilmiş beş modelin **tamamı** alarm verirse alarm. Ek etiketli sınıflandırıcı yok, yeni eşik yok; fakat tek özgün B2 ile aynı koşul değildir. Bu karar ilk grup sonuçları görüldükten sonra önerilmiştir, ilk grup bağımsız nihai test değildir. İkinci grupta aynı kural ve kod, ayrı yerel eğitim/doğrulama ile çalıştırıldı. Grup 2 V8 yerel dört sunucu model eğitiminin dışında olsa da Y'nin tamamı daha önce aktarım testinde kullanıldı; bu tam bağımsız yeni organizasyon değildir. Model yeniden eğitildiği için doğrudan dondurulmuş kaynak aktarımı da değildir. Sonuç, yöntemin başka Y sunucularında yerel olarak tekrarlanabilirliğinin düşük olduğunu gösterir. 

Grup 1 Consensus TN=2580, FP=57, FN=15, TP=5164; Recall %99,71. Grup 2 TN=1218, FP=9, FN=3889, TP=2658; Recall %40,60. Toplam 40 model-tohum testi, 1.200 doğrulama yapılandırması ve 311.800 dakika tahmini yeniden denetlendi. İki cohort içindeki ham URI içeren geçici CSV'ler bu pakete konulmamıştır.

## 2. Windows'ta çalıştırma

ZIP'i ayrı klasöre çıkarın. Var olan `.venv` ve `organization-y.zip` dosyanızdan yararlanabilirsiniz. Büyük Y arşivini tekrar indirtmemek için yeni pakete koymadık. Orijinal arşivi açmadan `datasets/harici/organization-y.zip` konumuna kopyalayın veya `--archive` ile tam yol verin. X ve önceki simülasyon ZIP'te hazırdır.

```cmd
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-v8-reference.txt
.\.venv\Scripts\python.exe scripts/run_v9_y.py --suite reference
.\.venv\Scripts\python.exe scripts/run_v9_y.py --suite replica
```

Mevcut sanal ortamda gerekli paketler varsa yeniden kurulum gerekmez. Windows üzerinde tam yeniden yürütme yapılmadı; referans deneyler Linux/Python 3.13.5/sklearn 1.8.0 ile gerçekleştirildi. Sabit sklearn sürümü önceki joblib uyumluluğu için korunmuştur. Çıktılar `reports/hafta06_v9/reproduction`, referanslar `reports/hafta06_v9/reference` ve `replica`. Ham kanonik CSV geçici dizinde üretilip silinir. `--archive "C:\dosyalar\organization-y.zip"` ile dosyayı taşımadan çalıştırın.

## 3. Gerçek HTTP API performansı

FastAPI/Uvicorn gerçek TCP loopback HTTP sunucusu, geçici SQLite veritabanı ve 146.435 çevrimdışı simülasyon olayının gerçek HTTP yüklemesi kullanıldı. 20 ayrı eşzamanlı HTTP istemcisi aynı QA çalışma alanı/oturumu üzerinden okuma yaptı. İlk 300 isteklik pilotta genel p95 818,49 ms, dashboard p95 1025,25 ms. Büyük sorgular için çalışma alanı ve son committed batch kimliğine bağlı, en çok 16 girişli 30 saniyelik önbellek eklendi. Alarmlar ve inceleme durumları canlı kaldı. Yeni veri yüklendiğinde batch revizyonu değişir. Ardından 1.200 istekli pilotta 0 hata, genel p95 222,63 ms; dashboard 272,48, alarms 192,14, windows 233,71, quality 193,35, health 93,57 ms. Okuma uç noktalarında 800 ms hedefi kısa pilotta sağlandı; ilk soğuk windows isteği 868,99 ms idi. Süre 6,82 sn, hedef plandaki 10 dk henüz ölçülmedi. Bu ölçüm PostgreSQL, Locust, gerçek üretim trafiği ya da bütün yazma/eğitim uç noktalarını kapsamaz. İçe aktarma süresi ayrı raporlandı. API gözlem gecikmesi (commit sonrası hemen GET) beş örnekte p95 125,00 ms; bu tarayıcı panel gecikmesi değildir.

```cmd
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-v9-qa.txt
.\.venv\Scripts\python.exe scripts/benchmark_v9.py --rounds 60
.\.venv\Scripts\python.exe scripts/benchmark_v9.py --seconds 600 --out reports/hafta06_v9/api_10min_local.json
```

Son komut gerçek 10 dakikalık 20 istemci ölçümünü yapar. Yalnız localhost, geçici DB; gerçek kullanıcı hesabı veya kişisel veri kullanmaz. Referans raporu korumak için `--out` ile yeni yol verin. Uzun ölçüm sonucunu görmeden 10 dk kabul hedefi karşılanmış sayılmaz.

## 4. React, panel gecikmesi ve PostgreSQL/Django/Locust

React `refresh()` içindeki tanımsız `quality` değişkeni düzeltildi. Aktif panelde 5 saniyelik dashboard/alarm yenileme eklendi; yeni kayıt görülünce genel bakış grafiği ve veri kalitesi de yenilenir. Eski oturumun sonuçlarının yeni oturuma taşınmasını önlemek için oturum kuşağı kontrolü eklendi. Genel istek/hata toplamı, sınırlandırılmış grafiğin toplamı yerine sunucu özeti kullanır. JSX/JS kaynak parse kontrolü (8 dosya) ve 19 rota envanteri geçti. Gerçek React derlemesi ağ/DNS nedeniyle npm paketleri alınamadığından burada çalıştırılamadı. Tarayıcı ölçüm kodu HTML fallback'i kabul etmez; gerçek `frontend/dist` şarttır.

```cmd
cd frontend
npm install
npm run build
cd ..
.\.venv\Scripts\python.exe -m playwright install chromium
.\.venv\Scripts\python.exe scripts/check_panel_latency_v9.py --full-fixture
```

Bu komut gerçek tarayıcı DOM güncellemesini ölçer. Tarayıcı p95 <= 15 sn ancak üretilen rapor bunu gösterirse doğrulanır; burada henüz çalıştırılmamıştır. PostgreSQL ve Django/Locust bağımlılıkları bu ortamda indirilemedi, Docker/PostgreSQL hizmeti yok. Windows'ta yerel `.env.example` üzerinden kişisel olmayan güvenli geliştirme değerleri belirleyin; `.env` ve ham veriyi GitHub'a yüklemeyin. Canlı PostgreSQL için önce yerel Docker Compose PostgreSQL'i başlatıp `.env` içindeki `LOGSCOPE_USE_POSTGRES=1` ayarını yapın, sonra aşağıdaki komutları çalıştırın:

```cmd
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-dev.txt
docker compose up -d postgres
.\.venv\Scripts\python.exe -m scripts.apply_postgres_migrations
.\.venv\Scripts\python.exe -m scripts.smoke_postgres_integration
```

Canlı Locust için test uçlarını yalnız yerel demo sunucusunda etkinleştirin (`LOGSCOPE_ENABLE_ANOMALY_ENDPOINTS=1`, localhost dışında açmayın). İlk terminalde `scripts/run_django.py`, ikinci terminalde `python -m scripts.run_locust_matrix --minutes-per-case 34 --users 20`, ardından `python -m scripts.verify_live_runs` çalıştırılır. Bu 8 senaryo x 5 bağımsız trafik tohumu matrisidir; 40 uzun koşu gerektirir, 1.200 dakikanın gerçekten toplanması ayrı kabul ölçütüdür. `--resume` davranışı mevcut script'te varsayılan. Beş model tohumu beş trafik tohumu yerine geçmez. Orijinal proje hedefi, kendi gerçek HTTP senaryo koşusu dahil, hâlâ tamamen doğrulanmadı.

## 5. Biblio-US17

Resmi kayıt: https://idus.us.es/items/53034f60-d215-44b0-a198-eb8a5229218e ; 1,14 GB arşiv için resmi erişim talebi: https://idus.us.es/items/53034f60-d215-44b0-a198-eb8a5229218e/request-a-copy?bitstream=17b2ff3b-90ea-48a4-8ecd-a12edc394361 . Kaynak lisansı CC BY-NC-ND 4.0. İzin olmadan arşivi dağıtmayın. Kaynak, 2017'de 6,5 ay gerçek üniversite kütüphanesi trafiğinden seçilmiş anonimleştirilmiş HTTP alanlarını içerir. İstek düzeyi CLEAN/ATTACK ayrımı bulunur; dakika/oturum verisi değildir. Arşiv elde edilmedi; Biblio sonucu yoktur. İzinli kopya edinildiğinde `datasets/harici/Biblio-US17.tar.gz` konumuna koyun ve `python scripts/run_biblio_requests.py` çalıştırın. Bu istek düzeyi ayrı baseline'dır, B2 dakika F1'i değildir.

## 6. Son kabul durumu

- Gerçek kaynak arşiv doğrulaması ve yerel gerçek log deneyleri: tamam.
- V9 B2-Consensus, ilk Y grubunda iki hedef: karşılandı (keşifsel geliştirme).
- İkinci Y grubunda iki hedef / kaynaklar arası genelleme: karşılanmadı.
- 20 istemci API p95: 1.200 istekli kısa SQLite pilotu geçti; 10 dk ve soğuk başlatma geneli açık.
- React canlı panel, PostgreSQL, canlı Django/Locust matrisi, Biblio: eksik; kod ve çalışma talimatı var, sonuç uydurulmadı.
- Üretim modelini B2+L veya V9 ile değiştirmedik. V9 araştırma kodudur.

## 7. Ek yerel etiketli öğrenme ve dondurulmuş aktarım

Grup 2'de V8 davranış mimarisini beş model tohumu ile yeniden eğittik (aynı 557.452 gerçek kayıt, 7.774 test dakikası). B2: F1 %13,86, FPR %4,97; B2+L: F1 %99,55, FPR %2,93, iki hedef 5/5; HGB: F1 %99,61, FPR %3,50. Bu yerel etiketli öğrenmedir, bağımsız aktarım değildir.

Yalnız grup 1 eğitim verisinden eğitilmiş etiketli HGB'nin eşiği grup 1 doğrulamada sabitlendi. Grup 2 veya X etiketleri yalnız metrik hesabında kullanıldı.

| Dondurulmuş HGB | F1 | FPR |
|---|---:|---:|
| Grup 1 yerel test | %99,96 | %0,04 |
| Grup 1 → Grup 2 (tüm 38.867 dakika) | %57,63 | %0,49 |
| Grup 1 → X (daha önce kullanılan ilk %80, 16.217 dakika) | %13,13 | %2,74 |

Bunlar farklı organizasyonda genelleme hedefinin hâlâ açık olduğunu doğruluyor. X ve Y'nin önceki kullanımları nedeniyle üçüncü bağımsız veri kaynağının yerine geçmez. Tüm yerel model sonuçları ve dondurulmuş aktarım tahminleri ayrı CSV'lerden yeniden denetlendi.

```cmd
.\.venv\Scripts\python.exe scripts/run_v9_y.py --suite replica_behavior
.\.venv\Scripts\python.exe scripts/run_v9_y.py --suite transfer
```

86/86 Python testi başarılı; JSX 8/8 kaynak dosya parse kontrolü ve 19 rota envanteri başarılı. Ağ/bağımlılık engelleri nedeniyle gerçek React derlemesi, PostgreSQL, canlı Locust ve Biblio çalıştırılmadı.
