# LogScope - F1 V3 gelistirmesi

## Windows / VS Code
Mevcut LogScope_Tam_VSCode klasorune ZIP icerigini cikartin. Mevcut .venv korunur. V2 kurulu olmasa da V3 yamasinda gerekli V2 ozellik kodu bulunur. organization-x.zip, tam projede datasets/harici/ altinda zaten vardir.

Terminal (CMD veya PowerShell):

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v3.py
```

Yalniz dogrulama (test metrikleri olusturulmaz):

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v3.py --validation-only
```

Yapilan iki yeni ozellik testi:

```cmd
.\.venv\Scripts\python.exe tests/test_f1_v3.py
```

Yeni bagimlilik yoktur. Kurulu deney ortami kullanilir. Sonuclar `reports/hafta06_f1_v3/reproduction/model/` klasorune yazilir. `reference/` klasoru bu surumde gercekten hesaplanan sonuclari icerir; eski V1/V2 sonuclari korunur.

## Deney yontemi ve sonuclar

213.205 HTTP istegi; 20.272 gozlenen dakika, 67 sinir-oturumu etkileyen dakika dislama sonrasi 20.205 dakika. Kronolojik train/validation/test ayrimi, normal egitim verisinden ogrenilen rota frekanslari ve 131 ozellik. 5 model tohumu (11,23,42,71,97). KMeans referansi seed 42 ile sabit; Isolation Forest ve etiketli karsilastirmalarin tohumu degisir. PrefixSpan, eszamanli rotalari siralamak yerine frekans-bandli siralanmamis bir kume olarak kodlar, 120 oruntu cikarir. Test kapsami %4.82'den %98.86'ya cikmistir. Secim: yalniz dogrulama F1 maksimum, FPR <= 5% kisiti. 

B2 V1: F1 %31.01, FPR %4.14. B2 V2: F1 %45.89, FPR %4.22. B2 V3: F1 %54.60, FPR %4.65, recall %50.81 (5 tohum ortalamasi). En yuksek B2 test FPR %5.07, dolayisiyla her tohumda FPR hedefi karsilanmaz. B0: F1 %58.24, FPR %4.90. Hedef F1 >= %80 saglanmamistir ve B2, B0'i gecmemistir. B2+L (etiketli birlestirme), L_HGB ve L_RF ayri deney kosullaridir; ozgun B2'nin basarisi olarak sunulmamalidir.

45 karisiklik matrisi, 181.935 test tahmin satirindan tekrar hesaplanmis ve metrics.csv ile eslesmistir. Iki yeni ozellik testi gecmistir. Canli uygulama veya tum proje testleri bu surumde yeniden kosulmamistir. Uygulamanin mevcut model dosyalari degistirilmemistir.

## Bilimsel sinirlar
- Test donemi onceki deneylerde goruldugu icin V3 retrospektif gelistirmedir, bagimsiz nihai test degildir.
- Etiketler kaynak YAML kurallarindan uretilmistir, bagimsiz uzman etiketleri degildir. HTTP durum/metot ozellikleri etiket kurallariyla iliskili olabilir. Ham URL, UA, IP, kural kimligi model ozelligi degildir.
- Gercek oturum kimligi yoktur; oturumlar yaklasik uretilir. PrefixSpan V3 rotalarin frekans bantlarina dayali oruntuleri ogrenmektedir; orijinal rota dizisi anlamiyla ayni degildir.
- F1 >= 0.80, FPR <= 0.05 hedeflerinin saglandigi iddia edilmez. Yeni, bagimsiz etiketli veri ile nihai test gereklidir.
- Gercek HTTP veri arsivini kamuya acik depoya yuklemeden once veri lisansini ve paylasim kosullarini kontrol edin.
