# Harici veri seti envanteri (2026-12-02)

| Kaynak | Durum | Boyut | Amaç |
|---|---|---|---|
| Organization X | ZIP pakette; kullanıcının sağladığı arşiv | ~2.1 MB | V1-V6 aynı kronolojik veri üzerinde geliştirme |
| Organization Y | Pakette yok; ağ/DNS erişimi başarısız | ~390.8 MB | Yeni kaynakta bağımsız tekrarlama; format ve etiket doğrulaması bekliyor |
| Biblio-US17 | Pakette yok; resmi arşivden erişim/indirme gerekli | ~1.14 GB | İstek düzeyi harici karşılaştırma; zaman/oturum bilgisi bulunmuyor |
| LogScope ana simülasyonu | `datasets/ana` içinde | 146435 kayıt, 1200 pencere | Kontrollü 4+4 senaryo; canlı HTTP değil |

## Kaynaklar
- Organization X/Y: https://zenodo.org/records/20001206 ; DOI 10.5281/zenodo.20001206 ; kaynak lisansı MIT. X MD5 `b4bf79effa6f3ee1b9e53f278d916620`, Y MD5 `b1925ff7f043c391d501cfd404e0df10`. Kaynak YAML kural etiketleri bağımsız uzman doğrulaması değildir.
- Biblio-US17: https://idus.us.es/items/53034f60-d215-44b0-a198-eb8a5229218e ; https://dtstc.ugr.es/neus-cslab/recursos/ds-biblio/ ; DOI 10.12795/11441/148254 ; CC BY-NC-ND 4.0. 47 milyondan fazla istek; CLEAN ve ATTACK kümeleri kaynak tarafından ayrı sağlanır. Tarih ve sıra belirteci var, kesin zaman damgası ve oturum yoktur. Kaynak koşullarını kontrol et; dönüştürülmüş veri setlerini yayınlama.
- Makale: https://doi.org/10.1186/s42400-024-00336-3

## Windows VS Code
```
.\.venv\Scripts\python.exe scripts/dataset_manager.py check
.\.venv\Scripts\python.exe scripts/dataset_manager.py download-y
.\.venv\Scripts\python.exe scripts/dataset_manager.py inspect-y
.\.venv\Scripts\python.exe scripts/dataset_manager.py biblio-source
```
Y indirildikten sonra biçim, tarih, etiket kapsamı ve ortak alanlar incelenmeden X'in Apache ayrıştırıcısı uygulanmamalıdır. `inspect-y` yalnızca dosya envanteri oluşturur; Y üzerinde model sonucu üretmez. X'e özel etiket dönüştürmesini Y'ye kopyalayıp başarı bildirmek bilimsel olarak doğru değildir. Biblio-US17 orijinal `Biblio-US17.tar.gz` arşivini yetkili erişimle bu klasöre kaydet. Biblio kıyaslaması istek düzeyindedir; dakika F1 ile eşit kabul edilmez.

**Gizlilik:** Kamuya açık GitHub'a ham logları, arşivleri veya kayıt düzeyindeki türetilmiş sonuçları yükleme. Kaynakların anonimleştirme ve yeniden paylaşım koşulları ayrıca denetlenmelidir. Yeni sayısal özniteliklerde URI metni, IP, kullanıcı aracısı, kural eşleşmesi ve etiket bulunmaz.

Biblio arşivi yerelde mevcut olduğunda, belgelenen `.cl` / `.att` dosya biçimine dayanan ayrı, akış tabanlı istek düzeyi GaussianNB referans deneyi:
```
.\.venv\Scripts\python.exe scripts/run_biblio_requests.py
```
Varsayılan tüm CLEAN ve ATTACK kayıtlarını işler; `--cap-per-file 1000` yalnız küçük teşhis çalıştırmasıdır, tam veri sonucu değildir. Günleri kronolojik ayırır, normal/atak sınıflarını kaynak dosya türünden alır, eşiği yalnız doğrulamada belirler. Gerçek Biblio arşivi erişilemediğinden bu kod gerçek veri üzerinde doğrulanmamıştır; belge formatıyla oluşturulan sentetik test arşivi yalnız ayrıştırma ve akışı sınar. İstek düzeyi sonuçlarını B2'nin dakika düzeyi F1'iyle doğrudan karşılaştırma. Organization Y için şimdilik yalnız indirme ve arşiv denetimi hazırdır; bağımsız gerçek veri deneyi tamamlanmadı.
