# LogScope - Organization X iyilestirme deneyi (v2)

Bu ek paket mevcut LogScope_Tam_VSCode_20261202 projesi icindir. ZIP icerigini mevcut proje ana klasorune cikarin. Onceki deney kodu ve sonuclari degistirilmez. Kurulu sanal ortam yeterlidir.

Windows CMD:

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_improvement.py
```

Referans sonuclari: reports/hafta06_f1_v2/reference/summary.csv ve metrics.csv. Yeniden calistirma: reports/hafta06_f1_v2/reproduction/model/. Kaynak kod 29 ozellik cikarir, 3 ozellik grubu, 2 Isolation Forest orneklem boyutu ve agirlik kombinasyonlarini dener. Parametre ve esik secimleri yalnizca kronolojik dogrulama verisinde FPR <= %5 kosuluyla yapilir. Bes model tohumu kullanilir. Orijinal B0 korunur; B0_multi cok degiskenli robust sapma referansidir, klasik MAD tabanli Z-score degildir. Onceki test seti kullanildigindan yeni sonuclar retrospektif olup bagimsiz nihai test sayilamaz. Oturumlar yaklasik, etiketler kural tabanlidir. HTTP durum kodlari etiket kurallariyla ortusebilir; secilen B2 ozellik grubu durum kodlarini kullanmaz. M3 kapsama sorunu devam eder. Yeni B2 ortalama F1 %45.89, FPR %4.22; %80 F1 hedefi karsilanmadi. Ham veri pakete yeniden eklenmemistir. Uretilen veri ve tahminleri herkese acik yayinlamadan once lisans ve gizlilik kosullarini kontrol edin.
