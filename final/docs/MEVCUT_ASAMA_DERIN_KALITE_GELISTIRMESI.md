# LogScope — Mevcut Aşamada Derin Kalite ve Güvenilirlik Revizyonu

**Tarih:** 29.10.2026  
**Öğrenciler:** Murat Astan (230291021) · Elif Feyza Ünal (230291033)  
**Kapsam:** Yeni haftaya veya yeni bir iş paketine geçilmedi. Hâlihazırdaki LogScope kodu, veri hattı, testleri, veri gizliliği, model açıklamaları, API ve React arayüzü sağlamlaştırıldı.

## 1. Gerçek kod değişiklikleri

| Alan | Önceki risk | Yapılan değişiklik | Kontrol |
|---|---|---|---|
| Şifre sıfırlama | Demo modu, **başka kayıtlı hesapların reset kodunu** anonim isteyene gösterebiliyordu | E-posta teslimi yokken yalnız önceden oluşturulmuş demo hesap için *yerel* test kodu; diğer hesaplarda reset kodu verilmez. Oturum açmış kullanıcı için mevcut parolayla güvenli değiştirme API'si ve Ayarlar ekranı eklendi; bütün oturumlar iptal edilir | Hesap devralma regresyon testi |
| Veri izolasyonu | API hesapları değişince tarayıcıdaki eski kullanıcı verileri yerel demoya kalabiliyordu | Tarayıcıda yalnız sentetik demo alarm durumu saklanır; kayıtlı hesaptan gelen veriler saklanmaz ve çıkışta temizlenir | Kaynak ve kullanıcı geçişi kontrolü |
| Demo sıfırlama | Yüklenmiş JSONL verileri/araştırma alarmları da silinebiliyordu; yeni hesapta `LS-` alarm id çakışması oluşabiliyordu | Yalnız yerel demo hesabı ve `source=demo` kayıtları sıfırlanır; JSONL, analizler, eğitim/deney alarmları korunur | Koruma / 403 testi |
| Trafik bütünlüğü | 200.000 olay sonrası kesilen veriler grafikte tam veri gibi gösterilebiliyordu | Limit aşımında açık HTTP 413; çalışma alanına ait `batch_id` ile tek aktarım seçimi, hem API hem React üzerinde | Sınır ve tenant testleri |
| Gerçek / demo karışması | Dashboard'da yüklü veri varken örnek rota sayıları ve örnek p95 gösterilebiliyordu | İçe aktarılan verinin olay/hata/rota toplamları gerçekten veritabanından hesaplanır. Gerçek p95 doğrulanamıyorsa `null`/"Ölçülmedi" döner; örnek zaman eğrisi gerçeğe karıştırılmaz | Dashboard regresyon testi |
| Tarih ve zaman | JSONL içindeki farklı saat dilimleri sözlüksel sıralamada farklı güne/dakikaya kayabiliyordu | İçe aktarılan olay zamanları UTC `Z` biçimine dönüştürülür | `+03:00`/`Z` testi |
| Mahremiyet | İzinli sentetik `session_ref` değeri doğrudan operasyonel veritabanında durabiliyordu | Aynı çalışma alanında gruplanabilir ancak kaynak değeri göstermeyen SHA-256 takma kimlik depolanır | İçe aktarma/oturum testi |
| Alarm kimliği | Alarm parmak izi zaman, UID, durum, gecikmeyi içeriyor; rota/metot/oturum değişirse aynı alarm id'siyle çakışabiliyordu | İstek metodu, rota ve oturum da parmak izine eklendi | Farklı kanıt regresyon testi |
| Veri kalitesi | Kayıt sayısı / benzersiz dakika / rota gibi kontroller kullanıcıya görünür değildi | `/api/data-quality` ve Veri Kaynakları kalite kartı: kayıt/dakika/rota, durum kodu dağılımı, 120k/1200 sayısal kontrolü ve **kanıtlanmayanlar** | API ve izin testi |
| Açıklanabilirlik | Alarm detayında çoğu zaman JSON metni kaçışlı görünür, inceleme geçmişi sunucudan açılmazdı; sinyaller olasılık sanılabiliyordu | Gerçek alarm detayını sunucudan getir, inceleme geçmişini göster; normal eğitim medyanına uzak üç özellik göster. "SHAP değil, kanıtlanmış saldırı değil" açıklaması | Model çıktı/regresyon + JSX kontrolü |
| M3 ve donmuş model | Önceden eklenmiş referans/rota adayları karışabiliyordu | Bu revizyon **test sonuçlarına göre yeni model seçmedi**. Eski ve deneysel artefakt ayrı kaldı. Sinyal dağılımı ve rota kayması uyarısı eklendi | Model tekrarlanabilirlik kontrolleri |
| Docker | API konteynerine `models/` klasörü ulaşmıyordu | `docker-compose.yml` altında `/app/models:ro` bağlandı | Kaynak testi; canlı Docker hâlâ açık |
| Grafik | Tek dakika veride `n−1=0` ve zaman aralığında gerçek dakika yerine son 60 satır kullanımı | Tek noktada ortalanmış grafik ve gözlenen son dakikaya göre 1/6/24 saat filtresi | JSX sözdizimi ve rota kontrolü |

**Gizlilik sınırı:** Çalışma alanı kapsamındaki SHA-256, girdi değerlerini arayüzde göstermeyen bir takma kimliktir; güçlü bir şifreli anonimleştirme veya tekrar tanımlamayı mutlak olarak önleme garantisi değildir. Gerçek kimlikli verilerle çalışmak için ek güvenlik incelemesi gerekir.

## 2. Yeni uçtan uca test (kıymetli, fakat GERÇEK LOCUST DEĞİL)

Şu komut çalıştırıldı:

```powershell
python -m scripts.smoke_offline_dataset_api --out reports/validation/offline_full_api_smoke.json
```

Kaynak: `datasets/ana/logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl` (30.709.671 bayt, çevrim dışı simülasyon).

Sıra: **Gerçek FastAPI TestClient ile 30,7 MB JSONL gönderimi → geçici SQLite'a toplu yazma → kayıt/dakika kalite sorgusu → bütün 1.200 pencerede M1–M4 donmuş model skorları → 520 alarmın tabloya kaydı.**

| Ölçü | Gözlenen |
|---|---:|
| Kabul edilen olay | 146.435 |
| Reddedilen olay | 0 |
| Benzersiz UTC dakika | 1.200 |
| Rota şablonu | 9 |
| Puanlanan pencere | 1.200 |
| Oluşturulan / kalıcı alarm | 520 / 520 |
| Veri yükleme (tek makine, 1 istek) | 3,73 sn |
| Kalite + pencere özeti | 1,29 sn |
| Model skoru + alarm yazımı | 3,25 sn |

**Bu süreler sadece yerel geliştirme makinesindeki tek istemcili işlem süreleridir; API p95 / 20 kullanıcı yük testi değildir.** 520 çıktı *model uyarısıdır*, doğrulanmış saldırı sayısı değildir. Dağılım kayması uyarısı mevcuttur. Yükleme API testi, gerçek Django web sunucusuna veya Locust'a trafik gönderildiği anlamına gelmez.

İncelenebilir kanıt: `reports/validation/offline_full_api_smoke.json`.

## 3. Test sonuçları

- `python -m pytest -q tests`: **68 test başarılı** (önceki 59 + 9 yeni). Testler; UID/oturum gizliliği, UTC normalizasyonu, başka çalışma alanına erişim engeli, şifre sıfırlama/yenileme güvenliği, demo reset veri koruma, veri kalitesi, alarm parmak izi, modelin UID/oturum yeniden adlandırılması ve olay sırasına karşı sabit sonuç üretmesi, zamanı farklı UTC ofsetlerinde gösterme ve Docker model bağını kapsar.
- `npm --prefix frontend run check:jsx`: 8 JS/JSX kaynak dosyası / 0 sözdizimi hatası.
- `npm --prefix frontend run check:routes`: 5 kamu + 13 panel + 1 dinamik alarm ayrıntısı = 19 rota.
- `npm install --offline`: **ENOTCACHED** (React npm paketleri bu ortamın önbelleğinde yok), bu yüzden **React üretim derlemesi ve tarayıcı görsel testi PASS değildir**.
- Django, Locust ve psycopg/Docker/PostgreSQL servisleri bu çalışma ortamında kurulu olmadığından bunların canlı testleri PASS değildir.

## 4. Gerçek kabul durumuyla karıştırmayın

**Teklifteki ana veri eşiği:** En az **120.000 gerçek Django HTTP olayı**, en az **1.200 belirsiz olmayan dakika**, **4 normal + 4 sapma senaryosu**, **5 seed**, senaryoya göre etiketli manifest, kronolojik **%60/%20/%20** bölünme. Kendi simülasyonumuz sayı olarak 120k/1200'e ulaşmaktadır; fakat gerçek HTTP/Locust kaynak doğrulaması henüz **açık**tır.

**Makine öğrenmesi sonuçları:** Referans ve deneysel rota adayının önceki sentetik F1 sonuçları aynen korunmuştur. Yeni testleri bu sonuçlara bakarak iyimser ayarlama yapmak için kullanmadık. Haricî CSIC/Biblio-US17 dosyaları bu revizyonda yüklenmedi ve bu veri setleri için yeni F1 ölçümü üretilmedi.

**Diğer açık işler:** canlı PostgreSQL 27 araştırma tablosu ile `ui_*` operasyon şeması eşlemesi, React `npm run build` ve tarayıcıda 19 ekran, gerçek kullanıcı yükü altında p95 API/panel gecikmesi, gerçek 120.000+ HTTP koşusu. Ayarlarda `retention_days` **planlanan politikadır**; otomatik veriyi silme çalışan bir görev değildir ve bu sürümde gerçek otomatik saklama garantisi verilmemelidir.

## 5. Mevcut aşamada Windows doğrulama sırası

1. `logscope.code-workspace` dosyasını VS Code ile açın.
2. `.env.example` dosyasından `.env` oluşturup örnek parolaları değiştirin, sonra `00_KURULUM_WINDOWS.bat` ile paketleri kurun.
3. `MEVCUT_ASAMA_DERIN_TEST_WINDOWS.bat` ile pytest, veri/API duman testi ve kuruluysa React kaynak/derleme kontrollerini çalıştırın.
4. `01_DJANGO_WINDOWS.bat`, `02_FASTAPI_WINDOWS.bat`, `03_REACT_WINDOWS.bat` yerel servislerini başlatın.
5. **Veri Kaynakları** ekranındaki veri kalitesi kartını kontrol edin, bir JSONL yükleme grubunu seçin; **Alarm Merkezi**'nde özellik sapmaları ve gerçek inceleme geçmişini açın.
6. Docker hazırsa `17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat` ile canlı PostgreSQL kontrolünü ayrıca çalıştırın. Bu test geçmedikçe "PostgreSQL tamamlandı" denmez.

**Karar:** Projeyi yeni haftaya taşımadan güvenlik, performansın doğrulanabilirliği, gerçek veri/gösterim ayrımı ve model inceleme deneyimi bakımından sağlamlaştırdık. Üretime hazır veya siber saldırıyı doğrulayan bir sistem olduğunu iddia etmiyoruz.
