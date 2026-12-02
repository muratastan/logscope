> **Tam VS Code paketi notu:** Asagidaki yontem ve komutlar onceki bagimsiz deney paketini anlatir. Bu birlesik surumde veri dosyalari `datasets/` altindadir, gercek ZIP dahildir ve kok dizindeki `README_BASLA.md` ile `scripts/run_target_experiments.py` kullanilmalidir. Onceki raporlar `reports/hafta06_hedef_odakli/` altinda saklanir.

# LogScope - Organization X gercek veri deneyi

## Windows / VS Code
1. Bu ZIP'i ayri bir klasore cikartin. Indirdiginiz `organization-x.zip` dosyasini cikartmadan `gercek_veri.py` ile ayni klasore kopyalayin.
2. VS Code'da bu klasoru acin ve Terminal > New Terminal secin.
3. Python 3.11 veya daha yeni kurulu olmali. PowerShell'de sirayla:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe gercek_veri.py --zip organization-x.zip --out yeni_sonuclar
```

Python komutu yoksa ilk satirda `py -3 -m venv .venv` kullanin. Django, PostgreSQL veya GPU gerekmiyor. Zip'i komutla belirtin; ham arsivi elle acmayin. Paket ham kaynak ZIP'i icermiyor; kullanicinin yukledigi dosya kullanilir.

## Sonuclar
`gercek_sonuclar/` bu oturumda uretilen ve tahminlerden yeniden dogrulanan 25 deneyin ciktilaridir. `yeni_sonuclar/` bilgisayarinizda yeniden olusur. `veri_denetimi.json` kaynak ve etiket denetimi; `model/report.json` butun metrikler; `model/metrics_by_seed.csv` karsilastirma; `model/test_predictions.csv` test tahminleri. `hazir_veri/` yeniden uretilecek olup pakete dahil edilmemistir.

213.205 HTTP kaydi, 20.272 gozlemlenen dakika, 11.411 kural-pozitif olay, 67 bolumler arasi oturum gecisi nedeniyle dislanan dakika. 4.043 test penceresi (3.573 normal varsayilan, 470 kural-pozitif). Bes model tohumu: 11,23,42,71,97. Ortalama B0 F1/FPR: %58,24/%4,90; B1 %32,74/%3,83; B1+D %31,21/%4,02; B1+S %31,74/%3,94; B2 %31,01/%4,14. F1 >= %80 hedefi saglanmadi; B2 FPR <= %5 hedefi 5/5 model tohumunda saglandi. B2, B1'in ustune cikamadi.

## Metodoloji ve sinirlar
- Arsivdeki tum 15 Apache web-access dosyasi (dondurulmus gzip dosyalari dahil) islenir. 213.205 satirin hepsi ayristirildi. Auth/syslog/error dosyalari kullanilmaz.
- Kaynak YAML, log2timeline icin yazilmis kurallar iceriyor; gercek bagimsiz etiket listesi yok. Kurallar Apache alanlarina uyarlanmistir (kod ve HTTP yontemi alan bazli, diger dizgiler harf duyarsiz, AND). Bu tam log2timeline tekrari degil; etiketler zayif etiketlerdir. Eslesmeyen kayitlar normal varsayilir. HTTP durum/rota davranisi etiketlerle ortusebilir. Bu, kesin bagimsiz saldiri dogrulamasi degildir.
- Ham sorgu, User-Agent, IP veya URL model girdisine verilmez. Rota ve istemci anahtari ozetlenir. IP + User-Agent, 30 dakika bosluk veya azami 30 dakika sure ile vekil oturum olusturur; gercek kullanici oturumu degildir. Hash anonimlik garantisi degildir. Gercek veri ve hazir CSV'leri izin olmadan yayinlamayin.
- Kronolojik %60/%20/%20 gozlemlenen dakika bolumu. Sinir asan oturumlara ait 67 pencere etiket kullanmadan dislanir. Modeller normal varsayilan egitimde ogrenilir; esik ve agirliklar etiketli dogrulamada secilir. Test sonucuna gore parametre ayarlamasi yapilmadi.
- Dakika etiketi: en az bir kural-pozitif olay. Bu, istek bazli metrik degildir. Gecikme olcumu yoktur; uydurulmaz. Eszamanli zaman damgasi nedeniyle sirasi belirsiz diziler dislanir; test M3 kapsami %4,82. Dolayisiyla PrefixSpan/B2 harici dogrulamasi zayif; hedef tamamlanmis degil.
- B0 mevcut tek degiskenli trafik hacmi Robust-Z kontroludur; cok degiskenli Robust-Z ile ek karsilastirma bu deneyin disindadir. Bes model tohumu, bes bagimsiz veri seti veya Locust kosusu degildir.
- Bu test artik goruldugu icin sonraki model iyilestirmelerinin bagimsiz teyidi icin yeni, kilitli harici test gerekir. API ve panel gecikme hedefleri bu betikte test edilmez.
