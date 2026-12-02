# LogScope V7 — zaman bazlı genelleme ve harici doğrulama

## Durum (2 Aralık 2026)

Bu paket V1–V6 tam projesini korur. V7, önceki Organization X son %20 test dönemini tekrar kullanmadan iki kronolojik geliştirme deneyi ve sabit eşikli harici doğrulama hazırlığı ekler. **F1 >= 0.80 hedefi doğrulanmadı.** Önceki en yüksek etiketli V6 sonucu (%72,64 F1 / %4,14 FPR) önceki tekrar kullanılmış X testine aittir. V7 bu sayıyla aynı test kümesinde kıyaslanamaz. V7 en iyi etiketli ortalama F1 %65,58 (FPR %4,56), normal-train B2 ortalama F1 %34,49 (FPR %4,92). Birinci dönemde FPR sınırı ihlal edildi; iki hedefi aynı anda karşılayan koşul yok. B2+L / diğer etiketli modeller B2 değildir.

**Yeni bağımsız gerçek veri eksik.** Organization X resmi MD5 ile eşleşir. Organization Y (390,8 MB) ve Biblio-US17 (1,14 GB) indirilemedi; DNS/ağ erişimi yok. Arşivlerin kendileri pakette değildir. Y kaynak kuralları henüz gerçek arşiv üzerinden denetlenmedi. X ve ana simülasyon pakette korunuyor.

## 1. Windows'ta çalıştırma

Mevcut proje yedeklenip üzerine birleştirilebilir. Yeni klasörde `python -m venv .venv` gerekir. Mevcut V4-V6 ortamında aşağıdaki kurulum gerekmez (eksikse çalıştır):

```cmd
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-v456.txt
.\.venv\Scripts\python.exe -m pip check
```

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v7.py
.\.venv\Scripts\python.exe scripts/verify_v7_results.py --dir reports/hafta06_v7/reproduction
```

Bu komut 177.977 istek ve 16.217 geliştirme dakikasından iki ileri-zaman deneyi üretir. Yerel çıktılar `reports/hafta06_v7/reproduction`. Referans sonuçları `reports/hafta06_v7/reference`. Tek model tohumu 42; bu iki farklı zaman dönemi, önceki beş tohumluk sabit bölme ile aynı deney değildir. Referans model sklearn 1.8.0 ile üretildi; farklı Python/sklearn sürümleri için yerel eğitimi yeniden çalıştır, paket içi joblib'i rastgele/harici bir dosyayla değiştirme.

## 2. Organization Y — ilk gerçek dış kaynak adımı

Resmi kaynak: https://zenodo.org/records/20001206 (DOI 10.5281/zenodo.20001206; MIT olarak listeleniyor).

```cmd
.\.venv\Scripts\python.exe scripts/dataset_manager.py download-y
.\.venv\Scripts\python.exe scripts/prepare_y_v7.py inspect
```

Y dosyası `datasets/harici/organization-y.zip` konumunda olmalı. `download-y` resmi MD5'i doğrular. `inspect` yalnız dosya envanteri ve ilk 100 satırın biçim sayımı çıkarır; etiket üretmez. Y sunucusu OpenLiteSpeed, X Apache. Arşiv ve YAML yapısı incelenmeden X etiket eşleştirme mantığı otomatik olarak Y'ye uygulanmamalıdır. En güvenli sonraki adım arşivin kendisini veya şema envanterini araştırma ortamına vermektir. Y kaynak etiketleri de kural temellidir; bağımsız insan doğrulaması değildir.

Y etiket eşleştirmesi uzman tarafından denetlendikten sonra iki girdi hazırla: `selected_members.json` seçilen erişim logu arşiv yollarının JSON listesi, `reviewed_labels.csv` ise `member,line,is_anomaly` başlıklı ve her seçilen log satırı için doğrulanmış 0/1 etiketi içeren CSV. Bilinmeyen biçimler, eksik veya yinelenen etiketler hata verir. `prepare_y_v7.py convert` yalnız ortak Apache-style common/combined formatlarını tanır; Y'de gerçekten uyumlu olduğu henüz doğrulanmadı. Uyum yoksa adaptör güncellenmelidir; tahmini etiket üretmeyin.

```cmd
.\.venv\Scripts\python.exe scripts/prepare_y_v7.py convert --selected-members selected_members.json --labels reviewed_labels.csv
```

### 2a. Dış kaynağa transfer — yeniden eğitim yok

```cmd
.\.venv\Scripts\python.exe scripts/run_external_v7.py --mode minute --input datasets/harici/organization-y-canonical.csv --model reports/hafta06_v7/reproduction/frozen_portable_hgb.joblib --out reports/hafta06_v7/y_frozen.json --provenance "Organization Y DOI 10.5281/zenodo.20001206; reviewed access-log label manifest"
```

X'te öğrenilen HGB ve X kalibrasyon eşiği sabit kalır. Bu **etiketli taşınabilir karşılaştırma**, B2 değildir. Her dakika için maksimum istek puanı ve herhangi bir pozitif isteğin dakika etiketini belirlemesi kullanılır. Başka bir dosya hash'i bağımsızlığı tek başına kanıtlamaz.

### 2b. Yeni kaynakta B0-B2 deneyinin tekrarı

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v7.py --canonical datasets/harici/organization-y-canonical.csv --provenance "Organization Y DOI 10.5281/zenodo.20001206; reviewed access-log label manifest" --out reports/hafta06_v7/y_replication
.\.venv\Scripts\python.exe scripts/verify_v7_results.py --dir reports/hafta06_v7/y_replication
```

Bu farklı bir protokoldür: Y içinde kronolojik %60 eğitim / %20 kalibrasyon / %20 değerlendirme. B2'nin normal-train bileşenleri (K-Means, DBSCAN, Isolation Forest, PrefixSpan) korunur. Dış kaynakta aynı yapının yeniden öğrenilmesi transfer testi ile karıştırılmamalı. Girdi büyükse bellek gereksinimi artar; 390 MB sıkıştırılmış gerçek Y üzerinde kaynak ve çalışma süresi doğrulanmadı. PrefixSpan kullanılabilecek yeterli tarihçe yoksa B2 deneyini tamamlanmış sayma. Kanonik şema: `event_id,timestamp,client_id,request_target,response_bytes,is_anomaly`. Zaman damgası saat dilimi içermeli, istemci belirteci anonimleştirilmiş olmalı, etiketler bağımsız kaynak/uzman tarafından sağlanmalı. Ham URI içeren yerel CSV'yi GitHub'a yükleme.

## 3. Biblio-US17 — istek düzeyinde ayrı dış kaynak

Resmi kaynak: https://idus.us.es/items/53034f60-d215-44b0-a198-eb8a5229218e ve makale https://doi.org/10.1186/s42400-024-00336-3. Kaynak, gerçek kütüphane sunucusu kayıtları ve yarı otomatik/uzman denetimli etiketleme bildirir. Tam zaman damgası ve oturum kimliği yoktur; bu nedenle dakika B2 için uygun değildir. Orijinal `Biblio-US17.tar.gz` arşivini izinli biçimde indirip `datasets/harici` içine koy. Arşivi açmak gerekmez.

```cmd
.\.venv\Scripts\python.exe scripts/run_external_v7.py --mode biblio --input datasets/harici/Biblio-US17.tar.gz --model reports/hafta06_v7/reproduction/frozen_portable_hgb.joblib --out reports/hafta06_v7/biblio_frozen.json --provenance "Biblio-US17 original CLEAN/ATTACK source labels"
```

Bu X'e ait dondurulmuş **istek** eşiğini kullanır, yeni kaynakta fit veya kalibrasyon yapmaz. CLEAN/ATTACK (.cl/.att) kayıtları akış halinde okunur; RAW kayıtların tamamı ile aynı popülasyon değildir. Gerçek arşiv okunmadı, belgelenmiş formatın sentetik smoke testi yapıldı. `--cap-per-file` yalnız hızlı tanı içindir; tam değerlendirmede 0 (varsayılan). Önceki Biblio yerel eğitim karşılaştırması `scripts/run_biblio_requests.py` de pakette korunur. Biblio isteğe ait F1, B2 dakika F1 ile birleştirilemez.

## 4. V7 yöntemi ve sınırları

- İki kronolojik geliştirme bölümü: X'in gözlemlenen dakikalarının ilk %40'ı eğitim, sonraki %10'u kalibrasyon, sonraki %10'u tanı; ikinci bölüm ilk %60 eğitim, sonraki %10 kalibrasyon, sonraki %10 tanı. Önceki %80–100 test penceresi etiketlenmedi ve değerlendirilmedi. Daha önceki çalışmalarda bu geliştirme verisi görülmüş olduğundan yeni bağımsız holdout değildir.
- V7 normal-train referansı, normal dakika etiketlerinden öğrenilir; genel URL karakter sınıfları/n-gram nadirliği ve yanıt şekli, trafik hacmi/istemci-rota özellikleri, K-Means/DBSCAN yoğunluğu, Isolation Forest ve PrefixSpan. İstemci tarihçesi bölüm sınırlarında sıfırlanır. Gerçek oturum kimliği yoktur. V1-V6 ile aynı oturum dışlama protokolü kullanılmaz; sonuçlar doğrudan kıyaslanamaz.
- Etiketli HGB ve SGD karakter modeli ayrı modeller. Maskelenmiş path n-gram modeli gerçek yol metni parçalarının hash'ini kullanır; sorgu değerleri ve host kullanılmaz. Kural etiketleriyle içerik özellikleri arasında ilişki nedeniyle circularity riski vardır. Hiçbir kaynak kuralı, kural eşleşmesi, kimlik, status veya method doğrudan öznitelik değildir. Etiketli model özgün B2 değildir. SGD bazı koşullarda 30 iterasyon sonunda yakınsamadı; uyarılar kaydedildi, sonuçlar ön tanı olarak okunmalı.
- Dış modelde yalnız 24 sayısal genel yapısal özellik; eşiği X'te seçilip donduruldu. Dış doğrulama sonuçları henüz mevcut değil. API ve panel performansı bu araştırma deneyleriyle doğrulanmış değil. Üretim modeli değiştirilmedi.
- Referans kontrolleri: 22 model-dönem, 150 kalibrasyon adayı, 44.594 tahmin; yeniden hesaplama ve kronoloji denetimi başarılı. 79/79 Python testi; sentetik kanonik tam akış smoke testi ayrıca başarılı. Bu teknik testler araştırma başarı hedefi değildir.
