# LogScope — Veri seti, model eğitimi, 2–6. hafta tamamlamaları

**Öğrenciler:** Murat Astan (230291021) ve Elif Feyza Ünal (230291033)  
**Amaç:** Django HTTP erişim loglarından, trafik ve oturum bağlamını hesaba katan açıklanabilir anomali araştırma prototipi. Saldırı teşhisi veya üretim güvenlik ürünü değildir.

## 1. Veri seti gerekiyor mu? Evet; nasıl ve neden?

Bu proje için görüntü sınıflandırma gibi etiketli büyük bir dış veri seti indirilmesi şart değildir. Çalışmanın tasarımı **kendi kontrollü Django uygulamasında gerçek HTTP istekleri üretmeye** dayanıyor. Böylece senaryoların ne zaman çalıştığını bildiğimiz için araştırma etiketlerini ayrı bir CSV'de tutabiliyoruz.

- **Django + güvenli middleware:** Yalnız `event_uid`, `occurred_at`, `http_method`, `route_template`, `status_code`, `duration_ms`, `session_ref`, `schema_version` alanları JSONL kaydedilir. IP, kimlik, gerçek parola, cookie, token, HTTP body, sorgu değeri tutulmaz.
- **Locust (yalnız localhost):** 4 normal trafik (durağan, giderek artan, kampanya, rota çeşitliliği) ve 4 anomali (503, yüksek gecikme, simüle 401 giriş hatası, seyrek rota) senaryosu. Yeni sürümde 401 olayı gerçekten üretilir, saat etkisini azaltmak için her seed içinde senaryolar deterministik karıştırılır.
- **Kabul:** En az **120.000 gerçek HTTP olayı**, **1.200 belirsiz olmayan bir dakikalık pencere**, **8 senaryo**, **5 farklı tohum**. Hazırlanmış ancak gerçekten koşturulmamış kod bu şartı karşılamaz.
- **İki ayrı dosya:** `locust_labeled_events.jsonl` yalnız gözlemler; `scenario_manifest.csv` ise dakika düzeyi `normal/anomaly`, `train/validation/test`, senaryo kimliği ve seed içerir. **Etiket veya seed hiçbir model özniteliği değildir.**
- **Eğitim testi:** Seed'lerin *gerçek başlama sırasına* göre ilk %60'ı eğitim, sonraki %20'si doğrulama, son %20'si test. Çakışan senaryo dakikaları hariç tutulur. Oturum kimliği bölümler arasında tekrar ediyorsa hata verilir.

### Hazır dosya ile gerçek veri aynı şey değil

`reports/hafta3/logscope_offline_seed42_1200m.jsonl` dosyasındaki **142.726 olay**, HTTP isteği gönderilmeden *istatistiksel olarak üretilmiştir*. 1.200 dakika, 720/240/240 bölünme ve sekiz senaryo vardır. Bu veri kod, şema, model ve rapor geliştirmek için yararlıdır, ancak gerçek Locust kabulünün ve dış geçerlilik incelemesinin yerine geçmez.

## 2. Hangi modeller gerçekten eğitiliyor?

| Katman | Eğitim/görev | Etiket gereksinimi |
|---|---|---|
| **M1 — K-Means** | Normal eğitim dakikalarındaki 10 özellikli trafik profillerini kümeler. Seçilen küme merkezlerine uzaklık hesaplar. | Normal eğitim pencereleri bilinir; test etiketi kullanılmaz |
| **M1 — DBSCAN** | Normal eğitim örneklerinde yoğunluk kümeleri ve çekirdek noktaları öğrenir. Testte yeniden fit edilmez, eğitim çekirdeklerine uzaklığa bakar. | Normal eğitim pencereleri bilinir |
| **M2 — Isolation Forest** | Normal eğitim dakikalarındaki istek hacmi, hata oranı, gecikme vb. özelliklerde olağandışılık puanı üretir. | Normal veriyle fit; anomali test etiketi yalnız değerlendirmede |
| **M3 — PrefixSpan** | Normal eğitim oturumlarındaki sık rota alt dizilerini öğrenir; yeni oturumların nadirliğini ölçer. | Normal eğitim oturumları; test etiketi kullanılmaz |
| **M4 — Karar birleşimi** | B1, B1+D, B1+S ve B2 puanları oluşturur. Eşikler yalnız **normal doğrulama** pencerelerinin %95 yüzdelik değerinden sabitlenir. | Doğrulama normal etiketleri eşiği kalibre etmek için; test kilitli |

Bu yöntemler **sıfırdan derin sinir ağı eğitimi** veya GPU gerektirmez. `scikit-learn` ile `fit()` çağrıları ve PrefixSpan örüntü çıkarımı vardır. Normal olarak işaretli eğitim alt kümesinin seçilmesi, yaklaşımın *normal-veri temelli novelty detection* olduğunu gösterir; bunu tamamen etiketsiz gözetimsiz öğrenmeyle karıştırmayın.

**Öznitelikler:** log(istek/dakika), 4xx oranı, 5xx oranı, log(p50 ms), log(p95 ms), oturum/istek oranı, rota çeşitliliği, ortalama istek aralığı, eğitimde az görülen rota oranı, başarısız giriş oranı. Şu anda saat-günün sin/cos özelliği yok; deney sırası ve saat arasında yapay korelasyona yol açmamak için ayrıca incelenmelidir.

**Sızıntı kontrolü:** RobustScaler, sık rota referansı, K-Means, DBSCAN, Isolation Forest ve PrefixSpan yalnız normal **train** üzerinde öğrenilir. Alarm eşikleri yalnız **validation-normal** bölümünde seçilir. Bütün koşullar aynı sabit **test** üzerinde raporlanır. M3 geçmişi yetersiz pencerelerde kullanılmaz; birleşim ağırlıkları otomatik yeniden ölçeklenir.

## 3. Şu an gerçekten elde edilen 6. hafta deneyi

**Kaynak:** Tek offline sentetik JSONL (142.726 olay, 1.200 dakika). **Gerçek HTTP / Locust sonucu değildir.**

| Deney | Test F1 | Normal FPR |
|---|---:|---:|
| B0 | 0.0000 | %6.67 |
| B1 (IF) | 0.4250 | %5.00 |
| B1+D | 0.5122 | %1.67 |
| B1+S | 0.4348 | %5.00 |
| B2 | 0.5122 | %1.67 |

B2−B1 F1 farkı **+0,0872**. Ancak **F1≥0,80 hedefi sağlanmadı**. Sonuçları iyileştirmek için test üzerinden ağırlık/eşik seçilmemelidir. Başta özellik/oturum ve veri çeşitliliği, ardından yalnız *eğitim/doğrulama* üzerinde ayar; sonrasında tek test raporu gerekir.

Üretilen çıktılar:

- `reports/hafta6/model_comparison.json`: öznitelikler, normal eğitim sayısı, M1–M4 yapılandırması, B0–B2 sonuçları, hedef kontrolü, keşifsel hareketli-blok bootstrap aralıkları.
- `reports/hafta6/06_ablation_f1.png`, `07_B2_karisiklik_matrisi.png`, `08_test_precision_recall.png`: test karşılaştırması, B2 karışıklık matrisi, Precision–Recall eğrileri.
- `reports/hafta6/heldout_predictions.csv`: yalnız kilitli test dakikalarının etiketleri, M1–M3 skorları, B0–B2 kararları. Ham oturum/IP yoktur.
- `models/hafta6/research_week6.joblib`: **yalnız güvenilir yerel kullanım** için donmuş ölçekleyici, modeller, örüntüler ve eşikler. Joblib dosyası rastgele dış kaynaklardan açılmaz.
- `reports/hafta7/unlabeled_80min_scores.csv`: **ayrı** 80 dakikalık etiketsiz örnek dosyanın aynı donmuş modelle puanlanması.

**Dağılım kayması kanıtı:** 80 dakikalık kısa örnek, dakikada medyan **14** kayıt içeriyor; eğitimde normal dakikaların medyanı **114**. Bu yüzden 80/80 dakika B2 eşiğini aşıyor. Kod artık **distribution_shift_warning=true** verir. Bu sonucu 80 saldırı diye yorumlamayın. Modelin yeni trafik ortamına doğrudan genellenemediği görülmüş oldu; gerçek trafikle yeniden kalibrasyon ve saha doğrulaması gerekir.

## 4. VS Code'da hangi sırayla çalışacağız?

1. `00_KURULUM_WINDOWS.bat`, `.env` özel parolalar, sonra Django `01_...` / FastAPI `02_...` / React `03_...`.
2. `16_HAFTA2_6_TEST_VE_DERLEME_WINDOWS.bat`: Python, Django, React kaynak+üretim derlemesi. **Kendi Windows bilgisayarınızda** bağımlılıklar kurulmalı ve gerçekten PASS görünmeli.
3. `04_POSTGRES_WINDOWS.bat`, `.env LOGSCOPE_USE_POSTGRES=1`, `17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat`: gerçek PostgreSQL canonical tablolar + API. `.env` şifreleri GitHub'a gönderilmez.
4. **Ön çalışma:** `13_HAFTA6_OFFLINE_JSONL_EGITIM_WINDOWS.bat` ile kodu ve raporu tekrar üretin; bu yalnız simülasyon kaydıdır.
5. **Gerçek veri:** Django test uçlarını yalnız localhost'ta açın (`LOGSCOPE_ENABLE_ANOMALY_ENDPOINTS=1`), sonra `09_HAFTA3_LOCUST_WINDOWS.bat`. Varsayılan 8×5×34 dakika **yaklaşık 22 saat 40 dakika** sürer; script kaldığı yerden devam eder. 120k+ olay sayısı tek başına yeterli değildir, 1200 benzersiz dakika ve tüm splitler de gerekir.
6. `10_HAFTA3_ETIKET_KABUL_WINDOWS.bat`: JSONL ve manifest hazırlanıp **dosya içerikleriyle bağımsız sayım doğrulanır**. PASS olmadan gerçek deney başarılı sayılmaz.
7. `14_HAFTA6_CANLI_LOCUST_VERISI_EGITIM_WINDOWS.bat`: sadece kabul geçmiş canlı kayıtları fit/validation/test/B0–B2 ile değerlendirir. `reports/hafta6_live/` ve `models/hafta6_live/` ayrılır.
8. `15_HAFTA7_YENI_LOG_SKORLA_WINDOWS.bat`: eğitimde görülmemiş yeni JSONL'yi **donmuş** modelle skorlar. Sonuçlarda dağılım kaymasını kontrol edin; etiket yoksa F1 hesaplanmaz.
9. Model Merkezi sayfasında `GET /api/research/week6` üzerinden mevcut offline raporu, varsa öncelikli `hafta6_live` raporunu görebilirsiniz. Bu salt-okunur rapor; operasyonel `ui_*` tabloları ile canonical `logscope.*` araştırma şeması henüz aynı ORM değildir.

## 5. İki kişilik çalışma paylaşımı (öneri)

| İş | Murat | Elif | Ortak kabul kanıtı |
|---|---|---|---|
| Kontrollü Django + 8 Locust senaryosu | Geliştirme / çalışma | Etiket ve gizlilik incelemesi | 120k+ gerçek HTTP, 1200+ dk, 5 seed PASS |
| PostgreSQL / API / entegrasyon | Migration ve local Docker | API ve panel incelemesi | PG smoke PASS, UI istekleri çalışıyor |
| M1–M4 ve deneyler | Veri kontratı / veri kalitesi | Model eğitim / ablation / değerlendirme | Test F1/FPR, PR-AUC(AP), bootstrap, örüntü ve eşik kanıtı |
| React / Model Merkezi / demo | API sözleşmesi | Arayüz ve gösterim | npm run build, tarayıcı QA, 19 rota |
| Rapor / kaynakça / sunum | Teknik doğrulama | Sonuç yorumu ve grafikler | GitHub PR onayı + 15 dk sunum |

**Kod incelemesi:** Her değişiklik issue+PR ile ilerlesin; yazan kişi dışındaki öğrenci onay versin. Test başarılarını tarih ve terminal çıktısıyla kaydedin.

## 6. Hangi koşullar hâlâ açık?

| Denetim | Bu teslim ortamında durum |
|---|---|
| Python araştırma/API/şema testleri | **35 test PASS** |
| 19 React rota/JSX statik kontrolleri | **PASS** |
| 142.726 olaydan ayrı gerçek JSONL ML eğitimi | **PASS (offline sentetik)** |
| Etiketsiz kayıtla donmuş model skorlaması | **PASS** (dağılım kayması uyarısıyla) |
| 27 tablo PostgreSQL + canlı API entegrasyon testi | **Kod ve CI testi hazır; burada Docker/psycopg olmadığı için çalıştırılamadı** |
| Django middleware birim testleri | **Kod/test hazır; burada Django modülü kurulamadı** |
| Locust 120k gerçek HTTP + 1200 dakika + 5 seed | **Henüz yürütülmedi** |
| npm install, React `npm run build` | **Bu ortamda ağ erişimi yok; gerçek derleme doğrulanmadı** |
| 19 ekran görsel tarayıcı QA | **Tarayıcı erişimi ortam kısıtlamasıyla engellendi** |
| Canonical araştırma tabloları ile operasyonel `ui_*` ORM birleşimi | **Henüz tamamlanmadı; aynı PostgreSQL içinde ayrı katmanlar olarak çalışır** |
| F1≥0,80 / 20 kullanıcı p95 / panel p95 hedefi | **Henüz gerçekleşmiş değil** |

En önemli bilimsel ilke: Gerçekleştirilmemiş canlı deneyleri, doğrulanmamış testleri veya tutmayan F1 hedefini **tamamlandı** olarak işaretlemeyin.
