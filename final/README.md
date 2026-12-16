# LogScope - V1.0 release candidate

Elif Feyza Unal ve Murat Astan | Firat Universitesi

Django HTTP log uretimi, FastAPI, PostgreSQL, React ve V11 (K-Means, DBSCAN, Isolation Forest, PrefixSpan tabanli baglam duyarliligi).

## 🌐 Canlı Uygulama (Live Demo)

LogScope, Railway üzerinde FastAPI, React ve PostgreSQL altyapısıyla çalışmaktadır.

- [🚀 LogScope canlı uygulamasını aç](https://logscope-api-production.up.railway.app/)
- [Sistem sağlık kontrolü](https://logscope-api-production.up.railway.app/healthz)

> Analitik panel için yetkili kullanıcı hesabı gereklidir. Deneme ortamının erişilebilirliği ve kapasitesi sağlayıcı limitlerine bağlıdır. Lütfen canlı sunucuda izinsiz yük testi yapmayın.

## Calistirma (yerel, yeni kurulum)

Iki katkici paketini ayni `final/` dizininde birlestirin. `final` dizininde Windows CMD ile `copy .env.example .env` calistirin (mevcut .env varsa uzerine yazmayin). Uc parola/secret yer tutucusunu kendi guclu degerlerinizle degistirin. V11 runtime surumlerini koruyun.

```cmd
docker compose -f docker-compose.hafta8.yml --profile worker up -d --build
```

Yerel uygulama: http://127.0.0.1:8000/ . Bu komutlar yeni, izole kurulum icindir; mevcut uretim veritabanini hedeflemeyin. Yerel kurulumun bu aday paketten yeniden calistirilmasi yayin oncesi ayrica dogrulanmalidir.

## Model ve kanitlar

Canli model `models/hafta7_v11/research_week6.joblib`, kabul belgesi `reports/hafta07_10/v11/acceptance.json`. V13-V17 arastirma adaylaridir, canli V11 ile ayni model olarak sunulmaz. Kontrollu HTTP deneyleri gercek dunya saldirisi dogrulamasi degildir. Ham loglar, harici veri setleri ve veri tabani yedekleri bu kamuya acik aday paketinde yer almaz; yeniden egitim icin veri kaynaklarinin lisansi ve erisimi ayri saglanmalidir. Eski istege bagli model dosyalari da disaridadir.

## Canli dagitim ve QA

`railway_deploy/` ayri dagitim baglamidir. Railway degiskenleri panelde gizli tutulur. Bu aday dizin otomatik olarak dagitilmaz. Canli QA scriptlerinin sabit uretim adresi kamuya acik kopyada `logscope.example.invalid` olarak degistirilmistir; sadece sahip oldugunuz ve izinli test ortaminda, kaynak limitlerine uyarak konfigurasyon yapin. Veri yukleme testleri yerel izinli ham veri arsivini gerektirir.

Performans kanitlari secilmis toplu ozetlerdir. Basarisiz veya yarim kalan deneyler basarili olarak etiketlenmemelidir. Disk kapasitesi nedeniyle 500 bin ve 1 milyon canli kayit deneyleri tamamlanmamistir. Temel guvenlik smoke testi kapsamli OWASP denetimi degildir.

Bu aday paket otomatik gizlilik filtresinden gecirilir; model, gorseller, veri lisanslari ve kod icin manuel yayin onayi yine gereklidir. GitHub'a otomatik gonderim yoktur.
