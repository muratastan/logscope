# LogScope V4-V6 + ek deneyler — tam VS Code çalışma alanı

## 1. Windows kurulum

ZIP'i çıkart. İçindeki `LogScope_Tam_VSCode` klasörünü VS Code'da aç. Yeni klasöre çıkardıysan terminalde `python -m venv .venv` çalıştır. Önceki çalışma alanının yedeğini alarak üstüne birleştirirsen mevcut `.venv` kullanılabilir. Python 3.12 ortamı uygundur; referans deneyler Linux/Python 3.13 ortamında çalıştırılmıştır. CatBoost ve LightGBM iki yeni kütüphanedir. Yeni klasör için veya eski ortamı güncellemek için:

```cmd
.\.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements-v456.txt
.\.venv\Scripts\python.exe -m pip check
```

## 2. Deneyler

```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v456.py
```

Bu komut Organization X'in paket içindeki orijinal ZIP dosyasını hazırlar ve dört deney grubunun tamamını 42, 11, 23, 71, 97 model tohumlarında çalıştırır. Önceki V1-V3 verileri ve deneyleri korunur. Bu yeni model deneyleri için FastAPI, Django veya PostgreSQL'i çalıştırmak gerekmez. Komut CPU üzerinde eğitim yaptığı için önceki V3'e göre daha uzun sürebilir; sonuç dizini `reports/hafta06_v456/reproduction/`.

Daha kısa veya seçili çalışma:
```cmd
.\.venv\Scripts\python.exe scripts/run_f1_v456.py --suite core
.\.venv\Scripts\python.exe scripts/run_f1_v456.py --suite event
.\.venv\Scripts\python.exe scripts/run_f1_v456.py --suite event-b2
.\.venv\Scripts\python.exe scripts/run_f1_v456.py --suite profile
.\.venv\Scripts\python.exe scripts/run_f1_v456.py --suite core --seeds 42 --validation-only
```
`--validation-only` test metriklerini raporlamaz. Tek tohumla yapılan hızlı kontrol beş tohumluk çalışma yerine geçmez. Hazır referans çıktılarının tamamı `reports/hafta06_v456/` altında mevcuttur.

## 3. Deney koşulları ve bilimsel sınırlar

- V4: V3 davranış özellikleri + istek yapısı, HTTP yanıt boyutu, normal-train metadata sıklığı; 596 aday sayısal öznitelik. K-Means, DBSCAN, Isolation Forest ve PrefixSpan normal eğitim kayıtlarına dayanır. B0-B2 ablation korunur.
- V5: normal-train trafik hacmi dilimlerine göre puan kalibrasyonu ve pozitif ağırlıklarla adaptif füzyon, 1/3/5 dakikalık geçmiş puanları. Sabit V4 seçeneği de karşılaştırılır. En iyi yapı yalnız doğrulama F1 ve FPR <= %5 ile seçilir. Referans koşullarında adaptif adaylar sabit V4'ü geçemedi; sabit seçenek seçildi.
- V6: HGB, CatBoost, LightGBM ve geç füzyon B2+L. Eğitim etiketleri kullanılır; özgün normal-train B2 değildir. 5 farklı özellik kümesi, derinlik ve geçmiş pencere adayları; ilk model tohumunda doğrulamada seçilen sınıflandırıcı yapılandırması diğer tohumlarda sabitlenir.
- V5-E: K-Means, DBSCAN, IF istek düzeyinde normal-train öğrenimi; maksimum ile dakika puanı; PrefixSpan dakika dizisi ve bağlam füzyonu. B2+Z_E, ayrıca Robust Z hacim sinyalini içerir (ayrı model).
- V6-E: Kaynak kuralından türetilen istek etiketleriyle üç sınıflandırıcı; dakika maksimum ve geçmiş puanları. L_event_ensemble etiketli öğrenme, B2 değil.
- V6-P: normal-train yanıt profili nadirliği, istemci-dakika yanıt çeşitliliği ve 3 eğitim bloğunda olay modeli çapraz tahmini. Olay öğrenicisi kendi tahmin ettiği eğitim bloğunu görmez; normal eğitimden öğrenilen frekans referansları ise tüm eğitim bölümüyle ortak, bloklara özel yeniden öğrenilmemiştir. Dış doğrulama/test etiketleri öğrenme ve seçimde kullanılmaz. Bu nedenle blok-içi tam bağımsız özellik öğrenimi iddia edilmez. L_profile_* sonuçları ayrı etiketli karşılaştırmalardır.

Kural etiketleri bağımsız insan denetimi değildir. Kesin oturum yerine anonimleştirilmiş istemci yaklaşımı kullanılır; yanıt süresi yoktur. Önceden görülmüş Organization X test dönemi yeniden kullanılmıştır. Tüm sonuçlar retrospektif geliştirme sonuçlarıdır, nihai bağımsız dış doğrulama değildir. Beş model tohumu beş bağımsız trafik veri seti anlamına gelmez. Daha önce görülen testin sonucu seçime doğrudan girdi olarak verilmez; yine de önceki test sonuçlarından geliştirme yönü etkilenmiş olabilir. Yeni bağımsız veri gereklidir. Canlı Locust, API p95 ve panel gecikme hedefleri bu model araştırmasıyla doğrulanmış değildir. Mevcut FastAPI üretim modelinin üzerine deneysel modeller yazılmamıştır.

## 4. Dosyalar

Her referans dizininde `validation_trials.csv`, `selected_validation.csv`, `metrics.csv`, `summary.csv`, `predictions.csv`, `audit.json` vardır. `reports/hafta06_v456/summary_all.csv` bütün koşulların birleşik özeti; `verification.json` yeniden hesaplama ve hedef denetimi; `recomputed_metrics.csv` tahminlerden ayrı hesaplama; `f1_comparison.png` F1 grafiği. Sonuçların bütünlüğünü denetle:

```cmd
.\.venv\Scripts\python.exe scripts/verify_v456_results.py
```
Tam beş tohumluk tekrar çalışmasından sonra:
```cmd
.\.venv\Scripts\python.exe scripts/verify_v456_results.py --reproduction
```

## 5. Veri setleri

`datasets/ana` içindeki 146.435 kayıtlık simülasyon ve `datasets/harici/organization-x.zip` pakette. Organization X resmi MD5 değeri ile eşleşti. Organization Y (~390.8 MB) ve Biblio-US17 (~1.14 GB) bu ortamda indirilmedi, pakette yok. Y için `scripts/dataset_manager.py download-y` ve `inspect-y`, Biblio için kaynak sayfası ve belgelenmiş formatta ayrı `scripts/run_biblio_requests.py` referans kodu eklendi. Y formatına özgü adaptör henüz doğrulanmadı. Biblio gerçek dosyasına erişim yok; sentetik biçim smoke testi gerçek Biblio sonucu değildir. Biblio istek düzeyi, B2 dakika düzeyi; sonuçlar eşdeğer değildir. Ayrıntılar: `datasets/harici/VERI_KAYNAKLARI.md`. Ham kayıtları ve özel arşivleri herkese açık depoya yükleme.
