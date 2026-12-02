# LogScope V8 — Organization Y gerçek veri ve genelleme

## Sonuç / kabul durumu

**Organization Y kaynağında yerel etiketli B2+L koşulu beş model tohumu boyunca F1 >= 0.80 ve FPR <= 0.05 koşullarını sağladı. Özgün B2 ve bağımsız kaynak aktarımı için bu iki hedef birlikte henüz doğrulanmadı.** B2+L etiketli yardımcı HGB öğrenmesi içerir; B2 yerine gösterilemez. Y'nin YAML etiketleri kaynak kurallarına dayalıdır, bağımsız uzman doğrulaması değildir. Aynı Y değerlendirme dönemi yeni V8 karşılaştırmalarında kullanıldığı için bu sürümün yerel sonuçları keşifsel geliştirme sonuçlarıdır.

### Kaynak ve kapsam

- Kaynak: Web Server Log Dataset, Zenodo, DOI [10.5281/zenodo.20001206](https://doi.org/10.5281/zenodo.20001206). Kaynak sayfasındaki Y MD5 `b1925ff7f043c391d501cfd404e0df10` kullanıcı arşiviyle eşleşti. Arşiv SHA256 raporda kayıtlı.
- 163 erişim logu, 7.426.129 ham satır; 7.422.436 geçerli istek, 4.580.732 kural-pozitif istek; 5 ayrıştırma hatası ve 3.688 geçersiz HTTP isteği. Diğer log türleri (auth, syslog, error) bu HTTP deneyine dahil edilmedi. Rotasyon kayıtları arasında kesin tekrar temizliği yapılmadı. Gözlemlenen 57.455 dakika (tüm erişim logları); yalnız sanal sunucular 44.787 dakika. Boş dakikalar yok.
- Kurallar log2timeline için yazılmıştır. V8 orta duyarlılık kurallarında büyük/küçük harf duyarsız literal eşleşme, strict web kuralında açık HTTP alanı uyarlaması kullanır; kaynak etiketlemenin birebir log2timeline çalıştırması değildir. HTTP dışı kurallar dışlanmıştır; eşleşmeyen kayıtlar kural-negatif, bağımsız olarak doğrulanmış normal değildir.
- X'te dondurulmuş V7 HGB (model ve eşik sabit) tüm 163 erişim dosyasında dakikalık F1 %0,81 / FPR %0,13; yalnız sanal sunucularda F1 %0,74 / FPR %0,20. Bu B2 değildir, kaynaklar arası aktarım karşılaştırmasıdır. Yeni Y kaynağında X modeli/eşikleri ayarlanmadı.
- Y içi yerel deney için etiket ve sonuçlardan bağımsız, açılmış bayt büyüklüğüne göre dört en küçük tam sanal sunucu seçildi (8 dosya, 321.502 istek, 39.076 gözlemlenen dakika, 17.068 pozitif dakika). Bu bütün Y değildir. Kronolojik 23.445 / 7.815 / 7.816 dakika (%60/%20/%20). Testte 5.179 pozitif, 2.637 negatif dakika. Normal-train referansı yalnız eğitimdeki kural-negatif dakikalardan öğrenildi. İstemci grup anahtarı host+IP+UA'nın hash'i; doğrudan kimlik, ham UA, yöntem, durum kodu veya etiket kuralı öznitelik değildir. İstemci geçmişi split sınırlarında sıfırlanır. Gerçek oturum bilgisi yoktur. URL yapısı ve yanıt boyutu etiket kurallarıyla dolaylı korelasyon taşıyabilir.

| Deney (Y dört sunucu, aynı dakika test dönemi) | F1 | FPR | İki hedef |
|---|---:|---:|---|
| V7 B2 | %13,72 | %3,87 | 0/1 |
| V8 davranış B2 | %21,65 | %3,12 | 0/5 |
| V8 yanıt nadirliği B2 | %90,25 | %42,03 | 0/5 |
| V8 B2+N | %90,41 | %41,28 | 0/5 |
| V7 etiketli HGB | %99,96 | %0,04 | 1/1 |
| V7 etiketli maskeli yol birleşimi | %99,97 | %0,04 | 1/1 |
| V8 B2+L | %98,98 | %0,04 | 5/5 |

V8 davranış: 156 dakika özniteliği, 50 istemci-dakika özniteliği, 211.716 istemci-dakika grubu, normal-train PrefixSpan (4 örüntü), test kapsaması %99,99. Normal yanıt profili: normal eğitimde 490 yanıt boyutu kategorisi, 120.995 normal-train istek, PrefixSpan (2 örüntü); doğrulama pozitif isteklerinin %99,75'i görülmemiş boyutta, negatiflerin %98,37'si görülmüş boyutta. Normal boyut frekansları eğitimden öğrenilir; kendi eğitim örneğinde bir eksiltme kullanılır. Yanıt nadirliği B2'nin K-Means, DBSCAN, Isolation Forest ve PrefixSpan bileşenlerinde kullanılır; B2+N ek sinyalli ayrı koşuldur. Yüksek F1'e rağmen testte ciddi FPR sıçraması vardır. V8 davranış kalibrasyonunda FPR <= .05; yanıt modelinde önceden belirlenen .04 güvenlik payı ile seçim; test hedefi .05. Testten eşik seçilmedi. V7 ve V8 yerel deneyleri aynı test dönemini tekrar kullandığı için bağımsız nihai değerlendirme değildir. Beş tohum aynı dönemdir, beş bağımsız veri seti değildir. Biblio-US17 yoktur. API/React/PostgreSQL canlı performansı yeniden doğrulanmadı; üretim modeline dokunulmadı.

## Windows / VS Code

1. ZIP'i çıkart, `LogScope_Tam_VSCode` kök klasörünü aç. Küçük proje paketini kullanıyorsan elindeki orijinal `organization-y.zip` arşivini **açmadan** `datasets/harici/organization-y.zip` konumuna kopyala. Büyük Y dahil pakette bu dosya hazır. Ham URI içeren ara CSV yerel olarak üretilir; GitHub'a yükleme.
2. Mevcut `.venv` kullanılabilir; yeni klasörde `python -m venv .venv` ve aşağıdaki kurulumu yap. Dondurulmuş model sklearn 1.8.0 ile oluşturuldu. Farklı sürümde joblib uyumsuzluğu olabilir. Tam referans ortamına en yakın kurulum için:

```cmd
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-v8-reference.txt
.\.venv\Scripts\python.exe -m pip check
```

3. Hepsini tekrar çalıştır:

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v8.py
```

Sadece tüm Y üzerinde sabit X aktarımını çalıştır:

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v8.py --suite transfer
```

Sadece yeni normal yanıt profili deneyini çalıştır:

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v8.py --suite response
```

Sadece yerel etiketli B2+L/normal-train davranış koşullarını çalıştır:

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v8.py --suite behavior
```

Arşivi taşımak istemezsen `--archive "C:\dosyalar\organization-y.zip"` seçeneği kullanılır. Dondurulmuş model yerel sklearn sürümünde açılamazsa önce V7'yi yerel ortamda yeniden eğit ve `--frozen-model reports/hafta06_v7/reproduction/frozen_portable_hgb.joblib` kullan; bu durumda referans model hash'i değişebilir. `--workers 2` daha az RAM kullanır. `--seeds 42` hızlı deneme, beş tohum varsayılandır. Çıktılar `reports/hafta06_v8/reproduction` altında; paket içindeki referans sonuçlar `reports/hafta06_v8/transfer`, `y_replication`, `behavior`, `response` klasörlerinde korunur. Çalışma ortamında Linux/Python test edildi, Windows üzerinde tekrar yürütülmedi.

## Kontroller

84 Python testi geçti. Transferin 163 dosya / 7.422.436 istek sayımları, 451.035 host-dakika tahmini ve dakika metrikleri yeniden denetlendi. Yerel V7: 11 model, 85.976 tahmin, 75 kalibrasyon denemesi. V8 davranış: 50 model-tohum testi, 390.800 tahmin, 1.045 kalibrasyon denemesi. V8 yanıt: 30 model-tohum testi, 234.480 tahmin, 1.525 kalibrasyon denemesi. 711.256 yerel test tahmini toplamı; F1, FPR, confusion matrix yeniden hesaplandı. Referans `verification.json` ve her deneyin `metrics.csv`, `summary.csv`, `audit.json`, `predictions.csv` dosyalarına bak. Transfer istek düzeyindeki sayımlar akışta toplanmış, tek tek istek tahminleri dışarı verilmemiştir. Kaynak verileri ve ham URI içeren ara dosyaları izin koşullarını kontrol etmeden paylaşma.
