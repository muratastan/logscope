# LogScope — mevcut aşamanın sağlamlaştırılması

**Çalışma:** Murat Astan (230291021) · Elif Feyza Ünal (230291033)  
**Kapsam:** Mevcut LogScope kodunu ve veri/model/arayüz entegrasyonunu geliştirme. **Yeni iş haftasına veya sonraki teslim paketlerine geçilmedi.**  
**Durum:** Akademik deney prototipi; gerçek trafikte doğrulanmış saldırı tespit sistemi değildir.

## 1. Yapılan gerçek kod düzeltmeleri

| Konu | İlk durum | Değişiklik / doğrulama |
|---|---|---|
| Çalışma alanı izolasyonu | `ui_events.uid` global unique olduğu için aynı kaynak UID başka kullanıcıda reddedilebiliyordu | Olay UID'si depolama öncesi çalışma alanına özgü SHA-256 özeti oluyor. Eski, ham UID kayıtlarının yeniden içe aktarılmasını da aynı çalışma alanında tekrar saymayan geriye uyum kontrolü eklendi |
| Donmuş modelde kesilen veriler | İlk 200.000 olay sessizce seçiliyordu | 200.000 sınırına gelince HTTP 413; ayrıca kullanıcı bir içe aktarma grubunu (`batch_id`) seçebiliyor. Sahipliği olmayan grup için 404 |
| Alarm kapsamı | Model yalnız ilk 100 alarmı veriyordu | En fazla 5.000 dakikalık girdide bütün anormal dakikalar korunur, ilk 100'e kesilmez |
| Alarm idempotentliği | Aynı dakika değişen veriyle yeniden puanlandığında eski alarm kimliğine çarpabiliyordu | Model SHA-256 + dakika + olay içerik parmak izi ile alarm kimliği üretiliyor. Aynı kanıt ikinci kez kaydedilmiyor; kanıt değişirse yeni değerlendirme ayrılıyor |
| Alarmın açıklanabilirliği | Gösterim rota sapmasının nedenini her zaman belirtmiyordu | Eğitimin normal rotalarından farklı şablonlar, oturum sırası sayısı ve ilgili alanlar uyarı kanıtına ekleniyor; bunlar doğrulanmış saldırı etiketi değildir |
| Nadir rota / M3 | PrefixSpan, aynı dakikadaki örüntülerle sınırlıydı | Deneysel modelde beş dakikalık oturum sürekliliği ve normal eğitimden öğrenilmiş ardışık rota geçişi sinyali eklendi. Eğitim / doğrulama / test sınırlarında geçmiş aktarılmaz |
| Model sürümleri | Referans model tek kaynak olarak kullanılıyordu | Eski `week6-v1` modeli korunuyor; yeni rota geçişi adayı `week6-v2` olarak ayrı artefakt, ayrı sonuçlar ve açık API seçeneğiyle çalışıyor |
| React | Donmuş model yalnız tüm yüklenen kayıtları inceliyordu | Veri kaynaklarında yükleme grubu ve referans/deneysel model seçimi; Model Merkezi'nde yan yana araştırma karşılaştırması |
| Test betiği | JSX kontrolü çalışılan dizine ve Linux'a özel TypeScript yoluna bağlıydı | Kontrol scripti kendi bulunduğu dizini kullanıyor; yerel veya genel TypeScript kurulumuyla çalışıyor |

## 2. Ölçümler — sadece önceden incelenmiş **sentetik** 5-tohum veri seti

Her iki varyant aynı adla kaydedilmiş 146.435 olay / 1.200 dakika / 8 senaryo / 5 tohumlu çevrim dışı simülasyonla değerlendirildi.

| Metrik | Referans B2 v1 | Deneysel B2 v2 |
|---|---:|---:|
| Test F1 | 0,8789 | 0,9270 |
| Test precision | 0,9515 | 0,9558 |
| Test recall | 0,8167 | 0,9000 |
| Normal yanlış alarm oranı | %4,17 | %4,17 |
| Nadir rota yakalama | 8/30 (%26,7) | 18/30 (%60,0) |

**Yanlış bir kesinlik yaratmamak için:** Bu yeni aday, önceki testteki nadir rota zaafı bilindikten sonra geliştirilmiştir. Bu nedenle iyileşme **post-hoc/keşifseldir**; dokunulmamış yeni bir bağımsız test veya gerçek Locust HTTP başarımı değildir. Ayrıca eski B1 Isolation Forest test F1'i 0,9417 olup **yeni B2'nin F1'inden hâlâ yüksektir**. Bu bulgu gizlenmemelidir. Yeni model `models/mevcut_asama_rota_adayi/` altındadır; referans otomatik değiştirilmemiştir.

Kaynak doğrulama: `reports/ana_veri_model/model_comparison.json` ve `reports/mevcut_asama_rota_adayi/model_comparison.json`. Deneysel raporda kaynak JSONL ve etiket dosyasının SHA-256'sı mevcuttur. Eski raporda bu ek kanıt olmadığı için iki modelin dosyaları yalnız isim bazında eşleştirilebiliyor; API `source_identity_verified=false` döndürüyor.

## 3. Test ve sınırlar

- **59 Python testi başarılı**, mevcut testler ve yeni regresyon testleri; yükleme ve kullanıcı izolasyonu, eski UID uyumu, batch yetkisi, sessiz kesme engeli, model seçimi, parmak izi ile alarm kimliği, 100+ alarmı koruma, M3 zamansal sınırları ve ayrı deneysel artefakt kontrolleri dahil.
- **React kaynak denetimi:** 19/19 rota bulundu; 8 JS/JSX kaynak dosyasında sözdizim hatası yok. Bu, derleme veya tarayıcıda görsel doğrulama anlamına gelmez.
- **Mevcut simülasyon** veri kartı ve manifest kabul kriterleri sağlanır; gerçek HTTP = **0 (bu teslim ortamında)**.
- `npm install` girişimi `EAI_AGAIN` DNS hatasıyla tamamlanamadığı için React `npm run build` doğrulanmadı.
- Django/Locust kütüphaneleri, Docker/PostgreSQL hizmeti bu ortamda olmadığı için bunların canlı koşusu ve API p95 / panel p95 ölçümleri yok. Dosyaları çalıştırılabilir hâle getirmekle bunları gerçekten koşmuş olmak farklı şeylerdir.
- Haricî CSIC ve Biblio-US17 karşılaştırmalarında yeni sonuç üretilmedi; ilgili kod ve kaynak yolları önceki projede olduğu gibi saklandı.

## 4. Nasıl açılacak?

1. `LogScope.code-workspace` ya da `logscope.code-workspace` dosyasını VS Code'da açın (dosya adı paket içindeki hâliyle).
2. `00_KURULUM_WINDOWS.bat` ile Python/React bağımlılıklarını kurun; `.env` içindeki örnek parolaları değiştirin.
3. `MEVCUT_ASAMA_KALITE_KONTROL_WINDOWS.bat` ile Python testleri, offline veri kabulü ve kuruluysa React build kontrolünü çalıştırın.
4. `01_DJANGO_WINDOWS.bat`, `02_FASTAPI_WINDOWS.bat`, `03_REACT_WINDOWS.bat` ile yerel servisleri başlatın.
5. **Veri Kaynakları** bölümünde JSONL yükleme grubu seçin, referans veya deneysel donmuş model ile puanlayın. **Model Merkezi** bölümünde eski ve yeni sentetik sonuçların ayrı uyarılarla gösterildiğini kontrol edin.
6. Veri kaynağı canlı Locust ise, 120.000+ gerçek HTTP / 1.200+ gerçek dakika / 8 senaryo / 5 farklı seed kabulünü `09...` ve `10...` betikleriyle doğrulamadan “gerçek deney tamamlandı” demeyin.

## 5. Mevcut aşamada açık kalan asıl işler

- Gerçek Django–Locust trafiğinin **en az 120.000 HTTP isteği**, **en az 1.200 gerçek gözlem dakikası**, 8 senaryo ve 5 seed ile toplanması;
- canlı PostgreSQL/operasyonel `ui_*` şeması ile 27 tabloluk araştırma şemasının eşlenme/kurulum doğrulaması;
- React'in `npm install`, `npm run build` ve tarayıcıda 19 ekran akışının doğrulanması;
- referans ve rota adayının **yeni ve bağımsız veri** üzerinde değerlendirilmesi ve gerçek p95 yük testleri;
- CSIC 2010/Biblio-US17 istek düzeyinde karşılaştırmalarının özgün dosyalarla ölçülmesi.

**Bu noktada yeni hafta geliştirmesi başlatılmadı.** Çalışma yalnız mevcut kodun güvenilirliği, deney ayrımı, açıklanabilirlik ve tekrarlanabilirlik üzerine yapılmıştır.
