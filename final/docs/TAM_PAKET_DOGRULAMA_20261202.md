# LogScope tam paket dogrulamasi - 02.12.2026

## Bu birlestirmede degisenler

29 Ekim tam uygulama kodu ve kalite guncellemesi korunmustur. 2 Aralik hedef odakli simulasyon ve Organization X deneyleri `experiments/hafta06/` altinda birlestirildi; ayni `hedef_deney.py` iki veri yolunda kullanilir. Ham harici arsiv kullanici tarafindan saglandi. Yeni komut `scripts/run_target_experiments.py` veri yollarini otomatik cozer. `.bat` dosyalari kaldirildi; komut referanslari tarihsel metin olarak saklandi. Onceki uygulama model dosyalari degistirilmedi. Yeni deney raporlari, mevcut Model Merkezi'nde otomatik yayinlanan raporlarin yerine gecmez.

## Yeniden calistirma kaniti

- Klasor denetimi: 14/14, 27 SQL tablo, 225 alan, 41 iliski.
- Python: 68/68 test gecti; JUnit raporu `reports/validation/pytest_tam_paket_20261202.xml`.
- Birlesik kokten simulasyon ve Organization X deneyleri ayri ayri tekrar calistirildi. Her iki deneyde veri denetimi, metrik ozetleri, metrik CSV ve test tahmin CSV onceki deneyle ayni cikti (CSV bayt duzeyinde ayni).
- Ham Organization X arsivinin SHA256 degeri onceki denetim ile ayni.
- Makine tarafindan okunabilir kontrol ve gercek ortam paket surumleri: `reports/validation/tam_paket_dogrulama_20261202.json`.

## 5 model tohumu ortalamalari

| Kosul | Simulasyon F1 | Simulasyon FPR | Organization X F1 | Organization X FPR |
|---|---:|---:|---:|---:|
| B0 | 0,00% | 0,83% | 58,24% | 4,90% |
| B1 | 95,12% | 5,83% | 32,74% | 3,83% |
| B1+D | 99,59% | 0,83% | 31,21% | 4,02% |
| B1+S | 99,59% | 0,83% | 31,74% | 3,94% |
| B2 | 99,59% | 0,83% | 31,01% | 4,14% |

Simulasyon: 146.435 olay, 1.200 pencere; 240 test penceresi. Organization X: 213.205 HTTP olay, 20.272 gozlemlenen dakika; bolumleri asan oturumlar nedeniyle 67 pencere dislandi, 4.043 test penceresi kaldi. Gercek loglarda etiketler kaynak YAML kurallarindan turetilmis zayif etiketlerdir. Oturumlar vekil, gecikme yok, M3 test kapsami %4,82. B0 tek degiskenli Robust Z kontroludur. 5 model tohumu bagimsiz 5 canli trafik kosusu degildir. Etiketli validation ile ayar yapilir; bu yari-denetimli kalibrasyon adayidir. Test artik goruldugunden sonraki gelistirmeler icin yeni kilitli test gereklidir.

## Kabul durumu

- Simulasyonda F1 >= %80, FPR <= %5 saglandi.
- Organization X B2 FPR <= %5 saglandi, F1 >= %80 saglanmadi.
- Canli Django/Locust, PostgreSQL, React production build/tarayici, API p95 ve panel p95 bu birlestirmede yeniden dogrulanmadi; tam urun kabul edilmedi.
- Yeni arastirma adayi mevcut API uretim modeline otomatik yuklenmedi.
