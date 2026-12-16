# LogScope Hafta 7–10 geliştirme ve doğrulama planı

## Hafta 7 — V11 ve MVP
V10 pilot eşiği ve geçmiş deneyler korunur. V11, test sonucuna bakılmadan tanımlanan
geçiş örüntülü B2 adayıdır. K-Means/DBSCAN/IF/PrefixSpan hattı korunur.
Gerçek kontrollü HTTP: 40 koşu, 5 tohum, 8 senaryo, orijinal Locust CSV ve SHA-256,
en az 120.000 istek ve 1.200 tam, belirsiz olmayan dakika.
Üç eğitim, bir doğrulama, bir test tohumu; kronolojik ayrım. Normal eğitim pencereleriyle
model öğrenilir; normal doğrulama pencereleriyle eşik seçilir. V10 aynı testte
sabit 0,825 eşikle değerlendirilir. Test açıldıktan sonra aynı veriyle aday/eşik değiştirilmez.
V11 kabul hedefini tutturamazsa panelde etkinleştirilmez.
Organization X/Y gerçek web logları ayrı dış karşılaştırma kanıtıdır; zayıf etiketler saldırı
gerçeği değildir. Biblio-US17 zorunlu değildir.

## Hafta 8 — Dağıtım
Çok aşamalı Docker image içinde React üretim derlemesi + FastAPI; PostgreSQL ve
ayrı worker. Yalnız yeni başarılı aktarımlar ve açık opt-in. İş kuyruğu kalıcıdır,
yetki yeniden kontrol edilir; 3 deneme ve 30 dakika lease. Çökme sonrası alarm
kimliği idempotent; analiz audit kaydı tekrar edebilir (exactly-once iddiası yok).
.env ve mevcut pg_data volume korunur. Model, sürüm ve SHA-256 kontrolü;
JSONL şema 1.0. Yerel portlar loopback'e bağlıdır. Canlı internet yayını için gerçek
sunucu, erişim denetimi, TLS, yedekleme ve güvenlik incelemesi gerekli.
Django DEBUG test servisi halka açılmaz.

## Hafta 9 — Performans ve güvenlik
Locust 20 kullanıcı ile en az 600 saniye gözlenen tam kullanıcı yükü, p95 <800 ms.
React tarayıcı DOM güncellemesi (en az 10 örnek), p95 <=15 sn.
İki ölçüm ayrı yürütülür; tarayıcı ölçümü 20 eşzamanlı browser iddiası değildir.
Performans fixture'ı en az 120k kayıt; offline fixture gerçek HTTP eğitim kanıtı değildir.
Testler ayrı QA workspace oluşturur. OWASP manuel inceleme maddeleri:
kimlik doğrulama/oturum, RBAC ve çapraz workspace, CSRF/origin, parametrik sorgular,
girdi allowlist/limit, gizli ayarlar, bağımlılık taraması, rate limit, veri saklama/silme,
yedek ve geri yükleme. Seçilmiş otomatik güvenlik testleri tam OWASP denetimi değildir.

## Hafta 10 — 15 dakikalık final sunumu ve teslim
1. 0–2 dk: problem, veri güvenliği, sistem mimarisi.
2. 2–5 dk: B0/B1/B1+D/B1+S/B2, V6–V11 ve ölçülmüş ayrık test sonuçları.
3. 5–10 dk: yeni JSONL aktarımı, worker, trafik, açıklanabilir alarm, CSV, model kaynağı.
4. 10–13 dk: Locust API p95, DOM p95, güvenlik ve kabul matrisi.
5. 13–15 dk: sınırlılıklar, sonraki çalışma, sorular.

Nihai rapor: veri kaynağı/protokol, yöntem, ablasyon, karmaşıklık matrisleri,
senaryo bazlı hata analizi, performans, güvenlik, ister matrisi ve kullanıcı kılavuzu.
Gerçek çalışır demo videosu ve v1.0 etiketi yalnız kabul kanıtları incelendikten sonra.
