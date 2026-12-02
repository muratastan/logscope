> **Tam VS Code paketi notu:** Asagidaki yontem ve komutlar onceki bagimsiz deney paketini anlatir. Bu birlesik surumde veri dosyalari `datasets/` altindadir, gercek ZIP dahildir ve kok dizindeki `README_BASLA.md` ile `scripts/run_target_experiments.py` kullanilmalidir. Onceki raporlar `reports/hafta06_hedef_odakli/` altinda saklanir.

# LogScope - Hafta 06 hedef odakli deney paketi

## Durum
- Bu paket proje mimarisindeki B0 (trafik hacmi sabit esik), B1 (Isolation Forest), B1+D (IF + K-Means/DBSCAN), B1+S (IF + PrefixSpan), B2 (tum moduller) kosullarini ayri bir deney betiginde uygular.
- `results_offline/`: bu oturumda mevcut 146.435 **OFFLINE SIMULASYON** olay ve 1.200 dakikada uretilen deneyler. Gercek kurum verisi degildir. Onceki test seti proje gelistirmelerinde kullanildigindan bu sonuclar yeni bagimsiz test kaniti degildir.
- 5 model tohumu kullanilir; bu, ayni test veri setinde model rastlantisalligi kontroludur, 5 bagimsiz dis veri seti veya 5 yeni Locust kosusu degildir.
- M1, M2, M3 normal egitim verisinden ogrenilir. Skaler, rota sozlugu, PrefixSpan ve gecis sozlugu yalniz normal train verisinden kurulur. Yeni esik ve pozitif hibrit agirliklari yalniz etiketli validation uzerinde FPR <= %5 kosulunda F1 maksimizasyonu ile secilir. Bu, onceki yalniz normal validation kalibrasyonundan farkli, acikca belirtilen yari denetimli bir kalibrasyon adayidir.
- Test tahminleri dosyadan yeniden sayilarak kontrol edildi. B2 ile B1+D/B1+S esit sonuca ulasmistir: B2'nin ek katkisinin kanitlandigi iddia edilmez.
- B0 sadece istek hacmine bakar; normal kampanya artislari ve hacmi degismeyen anomali turleri yuzunden bu veride TP=0 olabilir. Bu tek basina veri sizintisi kaniti degildir. Cok degiskenli Robust Z ayri bir kontrol olarak incelenmelidir.
- API p95 ve panel p95 performansi bu betikte test edilmemistir; Django/Locust canli testleri ve yeni bagimsiz dis veri testi aciktir.

## Kurulum ve mevcut deneyin tekrari
Python 3.11 veya daha yeni (hashlib.file_digest kullanilir).

```
python -m pip install -r requirements.txt
python hedef_deney.py --mode offline --events data/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl --labels data/logscope_ana_dakika_etiketleri.csv --out results_reproduction
```

## Gercek dis veri deneyini calistirma
Onerilen kaynak: Web Server Log Dataset (Zenodo, DOI 10.5281/zenodo.20001206).
https://zenodo.org/records/20001206
https://zenodo.org/records/20001206/files/organization-x.zip?download=1

Bu oturumda ham ZIP indirilemedi, dolayisiyla kaynagin YAML semasi veya ham dosyalari incelenmedi. ZIP dogrudan bu betigin girdisi degildir. Ham loglar ve kaynak etiket kurallari incelendikten sonra iki CSV hazirlanmalidir. Model girdileri ve etiketler ayri tutulur. Kaynak kurallarindan turetilen etiketler mutlak gercek degildir; model ozellikleri ile kural ortusmesi raporlanmalidir.

1. `events.csv`: `event_id,timestamp,session_id,route,status,method,duration_ms`
   - `event_id`: tekil olay kimligi; UTC veya saat dilimi iceren ISO 8601 timestamp.
   - `session_id`: anonimlestirilmis, gercek oturum kimligi veya belgelemis oturum vekili (IP+User-Agent oturumla ayni sey degildir). Oturum sirasi yoksa B2 sonucu gecersizdir. Ayni saniyedeki sirasi belirsiz diziler dislanir.
   - `route`: sorgu parametresi olmayan, kisisel veri icermeyen rota sablonu. Gercek URL ve oturum kimlikleri ciktiya yazilmaz.
   - `status`: HTTP status; `method`: HTTP method; `duration_ms`: olculduyse doldurulur, olculmediyse tum satirlarda bos birakilir; uydurulmaz.
2. `labels.csv`: `event_id,is_anomaly` (0 normal, 1 anomalik), kaynaktan bagimsiz olarak belirlenmis etiketler.
3. Tum olaylar kullanilir, ornekleme yapilmaz. Gozlemlenen dakika pencereleri kronolojik %60/%20/%20 bolunur; iki bolume tasan oturumlari iceren pencereler etiketlerine bakilmadan dislanir ve sayilari raporlanir. Sinif dengesi ve bolum sayilari kontrol edilir. Dislanma sonrasi oranlar degisebilir.
4. Dis veri pencere etiketi: dakikada en az bir etiketli anomali varsa 1. Bu, olay bazli F1 ile ayni metrik degildir.
5. Calistir:

```
python hedef_deney.py --mode external --events events.csv --labels labels.csv --out results_external
```

Gercek veri kaynaginin guvenirligi, oturum vekilinin gecerliligi, dislanan pencereler, M3 kapsami, etiket kurallarinin ozelliklerle cakismasi ve nihai testin daha once kullanilmamis olmasi raporlanmalidir. Eger iki sinif testte yoksa, validation anomalisi yoksa veya PrefixSpan ogrenilemiyorsa betik basarisiz olur; sayi uydurmaz. 120.000 istek ve 1.200 pencere hedefleri ayri kontrol edilir. %80 F1 ve %5 FPR bir garanti degil, kabul kriteridir.

## Ciktilar
- `report.json`: veri denetimi, SHA256, her tohumun validation/test metrikleri, esik ve agirliklar, ortalamalar, kapsam.
- `metrics_by_seed.csv`: model ve tohum bazinda metrikler, TP/TN/FP/FN.
- `test_predictions.csv`: model ve pencere tahminleri; gercek rota/oturum kimligi icermez.
- `figures/`: offline deney karsilastirma ve B2 confusion matrix.

Bu paket mevcut GitHub deposunun uzerine otomatik yazmaz. Mevcut proje klasorune ayri `weeks/hafta06/hedef_odakli/` deneyi olarak eklenebilir. Frozen uretim modelinin yerine gecmez.

Ek kontrol: `results_offline/external_schema_smoke.json` gercek harici veri basarisi degildir. Ayni offline kayitlar CSV semasina donusturulerek, gecikme olcumu olmayan dis veri yolunun calistigi test edilmistir.
