# Ürün kabulü – manuel kontrol ve kanıt listesi

Her satır için **PASS / FAIL / BLOCKED / NOT RUN**, tarih, test edilen sürüm/commit, işletim sistemi, tarayıcı, sorumlu, beklenen ve gerçekleşen çıktı, kanıt dosyası kaydedilir. Kaynak kodunun varlığı başarı kanıtı değildir. Hatalar issue ile açılır; düzeltme sonrası aynı koşulda regresyon testi yapılır.

| ID | Kullanıcı / operatör görevi | Beklenen sonuç | Kanıt / durum |
|---|---|---|---|
| UAT-01 | Sunucu hesabına giriş/çıkış; yanlış parola | Doğru oturum; yanlış parola ve yetkisiz istek reddedilir | NOT RUN |
| UAT-02 | Geçerli, hatalı ve tekrarlı JSONL yükle | Sayılar doğru; hatalı ham içerik saklanmaz | NOT RUN |
| UAT-03 | Parçalı aktarım sırasında bağlantıyı kes, aynı dosyayı yeniden seç | Doğrulanmış parçalar tekrar yazılmaz; tamamlanmadan analiz yok | NOT RUN |
| UAT-04 | Tarih, rota ve aktarım filtrele | Sayım ile pencere/CSV tutarlı; boş durum anlaşılır | NOT RUN |
| UAT-05 | Donmuş model seç, aynı aktarımı iki kez analiz et | Kaynak/sürüm/eşik/gerekçe ve alarm idempotency görünür | NOT RUN |
| UAT-06 | Alarmı aç, karar ve not kaydet, sayfayı yenile | İnceleme kalıcı; farklı workspace kaydına erişim yok | NOT RUN |
| UAT-07 | CSV indir ve raporu PDF olarak yazdır | Dosya açılır, sütunlar/tarih/filtre kapsamı açık | NOT RUN |
| UAT-08 | Reviewer rolünde yükleme ve yönetimi dene | Yetkisiz API erişimi reddedilir | NOT RUN |
| UAT-09 | Yardım merkezi kılavuzunu aç ve örnek JSONL kullan | Bağımsız kullanıcı görevleri yardımsız tamamlar | NOT RUN |
| UAT-10 | API/worker yeniden başlat, kullanıcı verisini kontrol et | PostgreSQL kayıtları kalıcı; worker yeni işleri işler | NOT RUN |
| UAT-11 | Yedek al ve yeni ayrı DB'ye yükle | Sayımlar ve hash raporlanır, mevcut veri değişmez | NOT RUN |
| UAT-12 | Masaüstü ve mobil ekran, klavye ile gezinme | Temel ekranlar taşmaz; formlar/uyarılar okunur | NOT RUN |

## Yayın öncesi ek işler
- OWASP: oturum güvenliği, RBAC, çalışma alanı izolasyonu, girdi sınırları, gizli alan ve log kaydı, güvenli hata yanıtı. İzinli bağımlılık denetimi; açık veya şüpheli bulgular issue olarak kayıt altına alınır.
- Yalnız localhost / yetkili test sunucusu kullanılır. Gerçek dış erişim için TLS, güçlü sırlar, uygun firewall, kullanıcı yetkisi, veri saklama politikası ve yedekleme belirlenir. Örnek test uç noktaları herkese açık sunucuda kullanılmaz.
- F4 saat/rota bağlamı ve küme profili, F6 PrefixSpan örüntü kanıtı ve yetersiz geçmiş durumu, F7 güvenli kaynak örneğine izlenebilirlik ayrıca değerlendirilir. Model seçimi yeni bağımsız testten önce yapılır.
- Gerçek test çıktısı + grafik, altı sayfalık kılavuzun son ekranlarla uyumu, 15 dakikalık sunum, demo videosu, sürüm etiketi ve canlı URL. Ölçülmeyen bir değere PASS yazılmaz.
