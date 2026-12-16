
# 🔍 LogScope | Context-Aware Anomaly Detection

**Bağlam Duyarlı HTTP Log Analizi ve Açıklanabilir Anomali Tespit Sistemi**

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Django](https://img.shields.io/badge/Django-092E20?logo=django&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?logo=docker&logoColor=white)
![Railway](https://img.shields.io/badge/Railway-131415?logo=railway&logoColor=white)
![Version](https://img.shields.io/badge/Version-1.0_RC-blue)
![F1](https://img.shields.io/badge/V11_F1-89.08%25-success)

## 👥 Proje Ekibi

| Öğrenci Numarası | Ad Soyad |
|---|---|
| 230291021 | Murat Astan |
| 230291033 | Elif Feyza Ünal |

**Fırat Üniversitesi — Mühendislik Fakültesi**  
2026–2027 Akademik Yılı

## 📌 Proje Hakkında

LogScope, web uygulamalarında üretilen HTTP erişim loglarını yapay zekâ ve makine öğrenmesi yöntemleriyle analiz eden, bağlam duyarlı anomali tespiti gerçekleştiren ve açıklanabilir alarmlar üreten bir araştırma prototipi ve web tabanlı yazılım ürünüdür.

Geleneksel anomali tespit sistemlerinden farklı olarak yalnızca trafik hacmini değil; rota dağılımlarını, yanıt sürelerini, hata oranlarını ve kullanıcıların oturum içindeki sayfa geçiş örüntülerini birlikte değerlendirir.

Projenin temel amacı, normal trafik artışları ile şüpheli davranışları birbirinden ayırarak yanlış alarm oranını azaltmak ve sistem yöneticilerine açıklanabilir karar desteği sağlamaktır.

## 🌐 Canlı Uygulama

LogScope, Railway üzerinde FastAPI, React ve PostgreSQL altyapısıyla dağıtılmıştır.

- 🚀 [LogScope Canlı Uygulaması](https://logscope-api-production.up.railway.app/)
- 🟢 [Sistem Sağlık Kontrolü](https://logscope-api-production.up.railway.app/healthz)
- 🎨 [Figma Arayüz Tasarımı](https://www.figma.com/design/kIRsA8TcwvZBXdt3IeBIWB/LogScope-%7C-SaaS-%C3%9Cr%C3%BCn-Sitesi-ve-Etkile%C5%9Fimli-Panel-Tasar%C4%B1m%C4%B1?node-id=0-1&p=f)

> Analitik panele erişim için yetkili kullanıcı hesabı gereklidir. Canlı ortamın erişilebilirliği ve kapasitesi altyapı sağlayıcısının kaynak limitlerine bağlıdır.

## 📊 Proje Başarıları

| Ölçüt | Hedef | Ölçülen Sonuç |
|---|---:|---:|
| Anomali tespiti F1 skoru | ≥ %80 | **%89,08** |
| Yanlış alarm oranı (FPR) | ≤ %5 | **%0** |
| Precision | — | %100 |
| Recall | — | %80,30 |
| Average Precision | — | %99,46 |
| API yanıt süresi (p95) | < 800 ms | **380 ms** |
| Panel güncelleme gecikmesi (p95) | ≤ 15 sn | **7,04 sn** |
| Arşivlenen test kapsamı ölçümü | ≥ %70 | **%87,35** |
| Başarılı yazılım testleri | — | 145/145 |
| Temel canlı güvenlik testleri | — | 27/27 |

**Değerlendirme kapsamı:** Model sonuçları 262 pencerelik ayrılmış kontrollü test kümesine, API performansı 120.000 kayıtlı veritabanında 20 kullanıcılı yük testine aittir. Panel ve test kapsamı değerleri ayrı deneylerde ölçülmüştür.

## 🚀 Temel Özellikler

- Gizlilik odaklı JSONL log üretimi
- Bağlam duyarlı hibrit anomali tespiti
- Dakika ve rota düzeyinde trafik analizi
- Kullanıcı oturum örüntülerinin değerlendirilmesi
- Açıklanabilir alarm mekanizması
- Etkileşimli analitik kontrol paneli
- Veri kaynağı ve model yönetimi
- Alarm inceleme ve filtreleme
- Raporlama ve dışa aktarma
- Kullanıcı yetkilendirme ve oturum yönetimi
- PostgreSQL tabanlı kalıcı veri depolama
- Arka plan analiz işlemleri
- Docker tabanlı yerel kurulum
- Railway üzerinde canlı dağıtım

## 🧠 Yapay Zekâ Mimarisi

| Modül | Yöntem | Görev |
|---|---|---|
| M1 | K-Means ve DBSCAN | Trafik profilleme ve rota davranışlarının analizi |
| M2 | Isolation Forest | Çok değişkenli anomali skoru üretimi |
| M3 | PrefixSpan ve geçiş örüntüleri | Kullanıcı oturum davranışlarının analizi |
| M4 | Hibrit karar mekanizması | Analitik sinyallerin birleştirilmesi ve alarm üretimi |

Canlı uygulamada V11 modeli kullanılmaktadır. V13–V17 sürümleri araştırma, model karşılaştırması ve genelleme deneylerini kapsamaktadır.

## 🏗️ Sistem Mimarisi

```mermaid
flowchart TD
    A[Django Web Uygulaması] --> B[Gizlilik Odaklı Loglama]
    B --> C[JSONL Veri Kaynağı]
    C --> D[FastAPI Veri Alımı]
    D --> E[(PostgreSQL)]
    E --> F[Özellik Çıkarımı]
    F --> G[K-Means ve DBSCAN]
    F --> H[Isolation Forest]
    F --> I[PrefixSpan ve Geçiş Analizi]
    G --> J[V11 Hibrit Karar Katmanı]
    H --> J
    I --> J
    J --> K[Açıklanabilir Alarmlar]
    K --> E
    E --> L[FastAPI Analitik Servisi]
    L --> M[React Analitik Panel]
```

## 📂 Veri Seti ve Deneysel Çalışmalar

Django ve Locust kullanılarak kontrollü HTTP trafik deneyleri gerçekleştirilmiştir.

| Veri Özelliği | Değer |
|---|---:|
| Toplam HTTP olayı | 1.326.828 |
| Kullanılabilir dakika penceresi | 1.304 |
| Trafik senaryosu | 8 |
| Rastgelelik tohumu (seed) | 5 |
| Deney koşusu | 40 |
| Ayrılmış test penceresi | 262 |

Normal kampanya trafiği, zamana bağlı trafik artışı, rota dağılımı değişimleri, gecikme anomalileri, başarısız girişler, nadir rota davranışları ve HTTP 5xx hataları değerlendirilmiştir.

Eğitim, doğrulama ve test ayrımı uygulanmış; model eşikleri test kümesinden bağımsız olarak belirlenmiştir.

## 🔬 Model Karşılaştırması ve Ablation Analizi

| Model | F1 Skoru | Yanlış Alarm Oranı |
|---|---:|---:|
| B0 – Hacim tabanlı temel yöntem | %0 | %5,38 |
| B1 – Temel anomali modeli | %66,00 | %1,54 |
| B1+D – Yoğunluk katkısı | %67,34 | %0 |
| B1+S – Sıralı örüntü katkısı | %88,33 | %1,54 |
| **B2 – V11 hibrit model** | **%89,08** | **%0** |

![V11 Model Karşılaştırması](final/reports/hafta07_10/v11/selected_model/06_ablation_f1.png)

### V11 Karışıklık Matrisi

![V11 Karışıklık Matrisi](final/reports/hafta07_10/v11/selected_model/07_B2_karisiklik_matrisi.png)

[Ayrıntılı V11 kabul ve değerlendirme sonuçları](final/reports/hafta07_10/v11/acceptance.json)

Bu sonuçlar kontrollü HTTP deneylerine aittir ve gerçek dünyadaki tüm saldırı türlerine karşı başarı garantisi oluşturmaz.

## ⚡ Performans ve Dayanıklılık Testleri

Canlı Railway ortamında farklı kullanıcı yükleri ve veri hacimleri altında performans deneyleri yürütülmüştür.

| Test | Koşul | p95 | Durum |
|---|---|---:|---|
| Pilot | 5 kullanıcı | 370 ms | PASS |
| Load | 20 kullanıcı / 10 dakika | 340 ms | PASS |
| Stress | 50 kullanıcı | 480 ms | PASS |
| Spike | 20 kullanıcılı ani yük | 560 ms | PASS |
| Soak | 20 kullanıcı / 1 saat | 410 ms | PASS |
| Volume + Load | 120.000 kayıt / 20 kullanıcı | 380 ms | PASS |

120.000 kayıtlı veritabanında gerçekleştirilen 20 kullanıcılı testte 6.633 API isteği hatasız tamamlanmıştır.

Bir saatlik Soak testinde toplam 40.285 istek gerçekleştirilmiş ve istek hatası gözlenmemiştir.

SQL sorgu optimizasyonu ve önbellek mekanizmalarıyla analitik API performansı iyileştirilmiştir.

## 🔐 Güvenlik ve Veri Gizliliği

- Hassas erişim bilgilerinin log kayıtlarından dışlanması
- Kullanıcı kimlik doğrulaması
- Yetkilendirilmiş API erişimi
- Güvenli oturum çerezleri
- Origin ve erişim kontrolleri
- Çalışma alanı izolasyonuna yönelik yerel testler
- Ortam değişkenleriyle gizli bilgi yönetimi
- PostgreSQL yedekleme ve geri yükleme

Canlı ortamda gerçekleştirilen 27 temel güvenlik kontrolünün tamamı başarılı olmuştur.

360.000 kayıt içeren veritabanının yedekleme ve izole ortamda geri yükleme işlemi doğrulanmıştır.

Bu kontroller kapsamlı OWASP denetimi veya penetrasyon testi yerine geçmez.

## 🛠️ Teknoloji Yığını

| Katman | Teknolojiler |
|---|---|
| Log üretimi | Django, Middleware |
| Backend | Python, FastAPI |
| Frontend | React |
| Veritabanı | PostgreSQL |
| Makine öğrenmesi | Scikit-learn, NumPy, Pandas |
| Örüntü madenciliği | PrefixSpan |
| Model saklama | Joblib |
| Yazılım testleri | Pytest |
| Yük testleri | Locust |
| Tasarım | Figma |
| Konteyner altyapısı | Docker, Docker Compose |
| Canlı dağıtım | Railway |
| Sürüm kontrolü | Git, GitHub |

## 📁 Proje Yapısı

```text
logscope/
├── weeks/               # Haftalık geliştirme çalışmaları
├── final/
│   ├── backend/         # Analitik API ve servisler
│   ├── frontend/        # React kullanıcı arayüzü
│   ├── django_demo/     # HTTP log üretimi
│   ├── datasets/        # Veri kartları ve veri hazırlama
│   ├── db/              # Veritabanı şemaları
│   ├── models/          # Makine öğrenmesi modelleri
│   ├── experiments/     # Araştırma ve model deneyleri
│   ├── reports/         # Metrikler ve deney kanıtları
│   ├── scripts/         # İşlem ve analiz araçları
│   ├── tests/           # Yazılım testleri
│   ├── railway_deploy/  # Canlı dağıtım altyapısı
│   ├── design/          # Tasarım kaynakları
│   ├── diagrams/        # Sistem diyagramları
│   ├── docs/
│   │   └── teslim/      # Final teslim belgeleri
│   └── README.md
└── README.md
```

## 💻 Yerel Kurulum

### Gereksinimler

- Git
- Docker Desktop
- Docker Compose

### Kurulum

```bash
git clone https://github.com/muratastan/logscope.git
cd logscope/final
```

Windows CMD üzerinden, mevcut `.env` dosyanız yoksa:

```cmd
copy .env.example .env
```

`.env` dosyasındaki parola ve gizli değerleri kendi güvenli değerlerinizle yapılandırın.

```bash
docker compose -f docker-compose.hafta8.yml --profile worker up -d --build
```

Yerel uygulama adresi:

http://127.0.0.1:8000/

Bu komutlar izole yerel kurulum içindir. Birleştirilmiş yayın adayının temiz ortamda son kurulum doğrulaması ayrıca gerçekleştirilmelidir.

[Ayrıntılı teknik kurulum ve çalıştırma açıklamaları](final/README.md)

## 📚 Final Teslim Belgeleri

| Belge | PDF | Word |
|---|---|---|
| Final Proje Raporu | [PDF](final/docs/teslim/LogScope_Final_Proje_Raporu.pdf) | [DOCX](final/docs/teslim/LogScope_Final_Proje_Raporu.docx) |
| Kullanıcı Kılavuzu | [PDF](final/docs/teslim/LogScope_Kullanici_Kilavuzu.pdf) | [DOCX](final/docs/teslim/LogScope_Kullanici_Kilavuzu.docx) |

- [Final kaynak kodları](final/)
- [Deney sonuçları ve teknik kanıtlar](final/reports/)
- [Haftalık geliştirme çalışmaları](weeks/)
- [Teknik dokümantasyon](final/docs/)

## ⚠️ Sınırlılıklar ve Gelecek Çalışmalar

- 500.000 ve 1.000.000 kayıt deneyleri mevcut depolama kapasitesi nedeniyle tamamlanamamıştır.
- 100 eşzamanlı kullanıcı ve 50 kullanıcılı ani yük deneylerinde hedef performans doğrulanamamıştır.
- Farklı kurumlara ait bağımsız gerçek trafik verileri üzerinde ek doğrulama gerekmektedir.
- Kapsamlı güvenlik denetimi ve uzun süreli üretim izleme çalışmaları gelecek geliştirmeler arasındadır.
- Gizlilik ve veri lisansları nedeniyle ham log arşivleri ve veritabanı yedekleri kamuya açık depoda paylaşılmamaktadır.

## 🎓 Sonuç

LogScope, HTTP log üretiminden veri işleme ve makine öğrenmesine, açıklanabilir anomali tespitinden web arayüzüne ve canlı dağıtıma kadar uçtan uca geliştirilmiş bir araştırma prototipidir.

Kontrollü deneylerde hedeflenen model başarımı, yanlış alarm oranı, API performansı ve panel gecikmesi kriterleri karşılanmıştır.

---

**LogScope | Fırat Üniversitesi | 2026**

*Murat Astan & Elif Feyza Ünal*
