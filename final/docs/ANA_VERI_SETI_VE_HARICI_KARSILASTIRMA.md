# LogScope – Ana veri seti ve akademik harici veri seti karşılaştırması

**Ekip:** Murat Astan (230291021) · Elif Feyza Ünal (230291033)

## 1) Proje önerisindeki değiştirilmemesi gereken koşullar

- **En az 120.000 gerçek Django/Locust HTTP isteği** (kontrollü localhost sistemi).
- **En az 1.200 belirsiz olmayan birer dakikalık gerçek zaman penceresi**.
- **Dört normal ve dört anormal senaryo**, **en az beş farklı tohum**.
- Eğitim/doğrulama/test **%60 / %20 / %20**, kronolojik ve oturum açısından sızıntısız.
- Başarı hedefleri: test F1 >= 0,80; normal FPR <= %5; 20 kullanıcıda API p95 <800 ms; panel p95 <=15 sn. Bunlar elde edilmiş sonuçlar değildir.

## 2) Şimdi oluşturulan ANA veri seti – **yalnız offline simülasyon**

`datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl` içinde **146.435** olay satırı ve `datasets/ana/logscope_ana_dakika_etiketleri.csv` içinde **1.200** sentetik dakika bulunur. Tohumlar **11, 23, 42, 71, 97**; her birinde 8 senaryo × 30 dakika; test tohumları eğitimdekilerle aynı değildir. Tohum bazında 3/1/1 ayrım: eğitim 720, doğrulama 240, test 240 dakika. Tüm loglar gizlilik için beyaz listeli 8 JSONL alanıyla kaydedilir. Etiket, senaryo adı, seed hiçbir model girdi satırında bulunmaz.

**YAPILMADI:** Bu 146.435 kayıt için gerçek HTTP isteği gönderilmedi; 1.200 dakika gerçek zaman ölçülmedi. Simülasyon zaman damgaları sahici Django sunucu saati değildir. `datasets/ana/ANA_VERI_SETI_KABUL_RAPORU.json`, veri hacmi/şema şartlarının çevrim dışı testlerde geçtiğini, **gerçek HTTP şartının hâlâ açık olduğunu** açıkça belirtir.

Ek dosyalar:
- `datasets/ana/logscope_ana_1200_pencere_ozellikleri.csv` – etiket içermeyen 10 sayısal özellikli analiz tablosu (1.200 satır).
- `datasets/ana/tohum_senaryo_ozeti.csv` – tohum ve veri ayrımı özeti.
- `datasets/ana/veri_karti_ve_kabul_ozeti.json` – kaynağın niteliği ve SHA-256 özetleri.
- `reports/ana_veri_model/model_comparison.json`, `.png` grafikleri ve `heldout_predictions.csv` – yalnız sentetik veri sonuçları.
- `reports/harici/dogrulanabilir_istek_duzeyi_karsilastirma.json` – dış kaynak verisi olmadan yalnız LogScope üzerinde gerçekleşmiş ortak-özellik taraması; harici metrikler bilinçli olarak **NOT_EVALUATED**.

### Simülasyon model sonuçları (testte 240 pencere)

| Model | F1 | Normal yanlış alarm oranı |
|---|---:|---:|
| B0 | 0,0000 | %5,00 |
| B1 (Isolation Forest) | 0,9417 | %5,83 |
| B1+D | 0,8850 | %5,00 |
| B1+S | 0,9412 | %5,00 |
| B2 | 0,8789 | %4,17 |

Bu veri **tasarım gereği kolay ayrıştırılabilen** yapay sapmalar içerir. B2'nin F1 eşiğini geçmesi gerçek veri başarımını göstermez; üstelik B1'in F1'i B2'den yüksektir. Ayrı tutulan etiketler ve sabit test bölümü çalışma protokolüne uygundur ama gerçek dünyada genellenebilirlik iddiası taşımaz.

### Çevrim dışı üretim ve tekrar

Önce `.venv` kurulu olmalıdır. Windows'ta `18_ANA_VERI_SETI_OFFLINE_URET_KONTROL_WINDOWS.bat` sırasıyla yeniden veri üretimi, denetim, B0-B2 eğitimi ve ortak request-level başlangıç kıyaslamasını çalıştırır. Tam veri yenilemesi gerekmezse:

```powershell
.\.venv\Scripts\python.exe -m scripts.verify_main_dataset
.\.venv\Scripts\python.exe -m scripts.week6_train_evaluate --jsonl datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl --manifest datasets/ana/logscope_ana_dakika_etiketleri.csv --out reports/ana_veri_model --models-out models/ana_veri_model
```

## 3) **Esas ana veri seti** – gerçek Django + Locust HTTP ile yapılacaklar

1. `00_KURULUM_WINDOWS.bat` ile Python/Django/Locust/pytest paketlerini indirin, örnek parolaları `.env` içinde değiştirin.
2. Yalnızca **localhost** üzerinde kontrollü Django uygulamasını başlatın: `.env` ayarına `LOGSCOPE_ENABLE_ANOMALY_ENDPOINTS=1` (sadece yerel deney) ve `01_DJANGO_WINDOWS.bat`.
3. `09_HAFTA3_LOCUST_WINDOWS.bat` ile 8 senaryo × 5 seed × 34 dakika matrisini koşun. Varsayılan süre **40 × 34 = 1.360 dakika (22 saat 40 dakika)**; ara verip aynı dosyayla sürdürebilirsiniz. Bu sırada 20 eşzamanlı Locust kullanıcısı kullanılır. Beklenen kayıt sayısı en az 120.000 olmalı; süre tek başına sayıyı garanti etmez. **Başka bir sunucuya saldırı veya yük testi yapmayın.**
4. `10_HAFTA3_ETIKET_KABUL_WINDOWS.bat` ile ayrı JSONL senaryolarını/etiketlerini hazırlayın, sınır dakikaları çıkartın; `reports/hafta3/live_locust_acceptance.json` dosyasındaki **tüm PASS** koşullarını ve Locust CSV kanıtlarını kontrol edin. Zaman pencereleri 1.200'ün altındaysa veya toplam istek sayısı 120.000'in altındaysa yeni yerel denemeler gerekir.
5. **Yalnız bu koşullar karşılandıktan sonra** `14_HAFTA6_CANLI_LOCUST_VERISI_EGITIM_WINDOWS.bat` ile gerçek logları kullanarak eğitin; F1/recall/FPR ve B2–B1 farklarını raporlayın.
6. `11_HAFTA4_POSTGRES_MIGRATION_WINDOWS.bat` ile yerel DB migrasyonlarını ve `17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat` ile canlı entegrasyonu ayrıca doğrulayın. Bunların tamamlandığı henüz kanıtlanmadı.

**Gerçek deneyde süreyi yapay zaman damgalarıyla 20 saate genişletmeyin.** Aksi durumda minimum *gerçek* birer dakikalık pencere ölçütü sağlanmış olmaz.

## 4) İkinci aşama – hazır veri setleri ve bilimsel olarak adil karşılaştırma

| Kaynak | İçerik | LogScope'a göre eksikler | Deney |
|---|---|---|---|
| [CSIC 2010](https://petescully.co.uk/research/csic-2010-http-dataset-in-csv-format-for-weka-analysis/) – [orijinal veri depo kaynağı](https://github.com/msudol/Web-Application-Attack-Datasets/tree/master/OriginalDataSets/csic_2010) | 36.000 normal eğitim isteği, 36.000 normal test isteği, 25.065 anormal test isteği | Yanıt süresi, dakika zaman damgası ve oturum kimliği bulunmaz | Ortak HTTP method/path-şekli temel modeli |
| [Biblio-US17 veri sayfası](https://dtstc.ugr.es/neus-cslab/recursos/ds-biblio/) – [makale](https://doi.org/10.1186/s42400-024-00336-3) | 47 milyondan fazla gerçek web isteği, CLEAN ve ATTACK dizinleri | Mahremiyet için zaman damgası, IP ve oturum bilgisi çıkarılmış; yanıt süresi yok | Ortak HTTP method/path-şekli temel modeli; örneklem büyüklüğü raporlanır |

**Çok önemli:** Hazır veri setlerinde dakika bazlı trafik, p95 yanıt süresi, gerçek oturum dizileri olmadığı için mevcut **B2 (10 özellikli birer dakika modeli) doğrudan bu veri setlerine uygulanamaz.** Gerçek var olmayan alanları tahmin edip doldurmayın. Bunun yerine üç veri kaynağında aynı ortak özelliklerle **istek düzeyinde, ayrıca eğitilen bir IsolationForest temeli** karşılaştırın. Bu ayrı deneyin F1 değerleri LogScope'un dakika tabanlı B2 F1 değerleriyle eşdeğer değildir.

### Dış veriyi ekleme

Araştırma koşullarına uygun dosyaları **resmî kaynaktan** indirip belirtilen yerlere koyun. Dış kaynakların tümünü ana ZIP'e lisans/kota ve boyut nedeniyle eklemedik:

```text
datasets/harici/
  CSIC_2010/
    normalTrafficTraining.txt
    normalTrafficTest.txt
    anomalousTrafficTest.txt
  Biblio-US17/
    CLEAN/
       ... kaynak CLEAN kayıtları ...
    ATTACK/
       ... kaynak ATTACK kayıtları ...
```

`19_HARICI_VERI_SETI_KARSILASTIR_WINDOWS.bat "datasets\harici\CSIC_2010" "datasets\harici\Biblio-US17"` çalıştırın. Veriniz yalnız CSIC ise Biblio yolunu belirtmeyin. Kaynak dosya yoksa araç test sonucu üretmez ve çıktıya `NOT_EVALUATED` yazar. CSIC için tekil HTTP istek başlığından örnek oluşturulur; kaynak CSV'sindeki çoklu özellik satırlarını tekil istekmiş gibi saymayın. Biblio için temiz ve saldırı kayıtlarından etiketi bilinen örnekleme yapılır. Gerekirse taranan satır sayısını `--max-biblio-scan` ile sınırlayın; bu örneklemin temsil sınırlılığını raporlayın.

Dış verinin ham istek yolu ve query/body bilgisi raporlara yazılmaz. Ayrı veri setlerinde normal kayıtlarla model öğrenilir, doğrulama normallerinde eşik kalibre edilir; testte normal + anormal istekler üzerinde precision/recall/F1/FPR/AP ölçülür. Beş tohumlu LogScope simülasyonunun ve dış kaynak testlerinin **aynı problem düzeyindeki karşılaştırmaları** `reports/harici/dogrulanabilir_istek_duzeyi_karsilastirma.json` dosyasında saklanır.

## 5) Akademik raporda doğru cümleler

- **Doğru (şimdi):** “Kontrollü trafik üretiminin geliştirme aşamasında 146.435 simüle olay ve 1.200 sentetik birer dakikalık pencere, beş tohum ve sekiz senaryoyla oluşturularak veri işleme hattı sınandı.”
- **Yanlış (şimdi):** “Django/Locust üzerinden 146.435 gerçek HTTP isteği başarıyla kaydedildi.”
- **Doğru (gerçek deneyden sonra):** “Gerçek istek sayıları, dakika bazlı kabul denetimi, her koşunun Locust CSV kaydı ve senaryolara göre performans sonuçları eklerde sunulmuştur.” (Yalnız gerçek kontroller geçerse.)
- **Yanlış:** “CSIC ve Biblio üzerinde doğrudan tam B2 eğitildi ve aynı F1 ölçüsüyle karşılaştırıldı.”

Bu protokolü bozacak veri sızıntısı, resmî olmayan ham veriye ‘gerçek' etiketi verilmesi veya sonradan test etiketine göre eşik ayarı yapılması kabul edilmez.
