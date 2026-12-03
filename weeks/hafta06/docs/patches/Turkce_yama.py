
from pathlib import Path
import shutil
import re
from datetime import datetime

root = Path.cwd()
src = root / "frontend" / "src"

if not src.is_dir():
    raise SystemExit("LogScope ana klasorunde calistirin.")

backup = root / ("turkce_yedek_" + datetime.now().strftime("%Y%m%d_%H%M%S"))

layout = """
Alarm Detayi|Alarm Detayı
Ornek calisma alani|Örnek çalışma alanı
Calisma Alani|Çalışma Alanı
Calisma alani|Çalışma alanı
Uygulama menusu|Uygulama menüsü
Demo Workspace|Demo çalışma alanı
Urun prototipi|Ürün prototipi
Simulasyon verisi|Simülasyon verisi
Yardim|Yardım
Cikis|Çıkış
Sonuclar temsili demodur; egitilmis model dogrulugu iddiasi degildir.|Sonuçlar temsili demodur; eğitilmiş model doğruluğu iddiası değildir.
>Urun<|>Ürün<
>Giris<|>Giriş<
>Kayit<|>Kayıt<
"""

common = """
Veri bulunamadi|Veri bulunamadı
Gerekce / Rota|Gerekçe / Rota
"""

pages = """
Aciklanabilir Log Analizi|Açıklanabilir Log Analizi
Her alarmin|Her alarmın
baglami gorun.|bağlamı görün.
HTTP trafigini, anomali sinyallerini ve kullanici davranis oruntulerini tek panelde birlestiren analitik urun prototipi.|HTTP trafiğini, anomali sinyallerini ve kullanıcı davranış örüntülerini tek panelde birleştiren analitik ürün prototipi.
Etkilesimli demoyu kesfet|Etkileşimli demoyu keşfet
Baglam duyarlı analiz|Bağlam duyarlı analiz
Alarm gerekceleri|Alarm gerekçeleri
Grafikler ve metrikler tanitim icin sentetiktir.|Grafikler ve metrikler tanıtım için sentetiktir.
Genel bakis / Demo workspace|Genel bakış / Demo çalışma alanı
>Ornek<|>Örnek<
Acik alarm|Açık alarm
Basarisiz giris artisi|Başarısız giriş artışı
Uc sinyal. Tek, anlasilir karar.|Üç sinyal. Tek, anlaşılır karar.
Ayri analitik modellerden gelen sinyallerin alarm gerekcesine donusturulmesi.|Ayrı analitik modellerden gelen sinyallerin alarm gerekçesine dönüştürülmesi.
Olustur · Analiz et · Incele|Oluştur · Analiz et · İncele
JSONL uretimi, sinyal analizi, hibrit karar ve insan incelemesi. Bu surum bir arastirma prototipidir.|JSONL üretimi, sinyal analizi, hibrit karar ve insan incelemesi. Bu sürüm bir araştırma prototipidir.
Nasil calisir?|Nasıl çalışır?
Dokumantasyon|Dokümantasyon
Canli demoyu ac|Canlı demoyu aç
Kayit ol|Kayıt ol
Giris yap|Giriş yap
>Giris<|>Giriş<
>Urun<|>Ürün<
LogScope'a giris|LogScope'a giriş
Demo calisma alanini acarak trafik ve alarmlari inceleyin.|Demo çalışma alanını açarak trafik ve alarmları inceleyin.
Sunucu icin demo sifresi|Sunucu için demo şifresi
Sifremi unuttum|Şifremi unuttum
Yerel demo girisi gercek kimlik dogrulama degildir. Sunucu girisi icin backend'i calistirin.|Yerel demo girişi gerçek kimlik doğrulama değildir. Sunucu girişi için backend'i çalıştırın.
Ucretsiz prototip|Ücretsiz prototip
JSONL ornekleri|JSONL örnekleri
Teklif uzerine|Teklif üzerine
Takim rolu tasarimi|Takım rolü tasarımı
Bildirim kurallari|Bildirim kuralları
Rapor paylasimi|Rapor paylaşımı
Ozel teklif|Özel teklif
Coklu alan|Çoklu alan
Saklama politikalari|Saklama politikaları
Entegrasyon gelistirme|Entegrasyon geliştirme
Urun planlamasi|Ürün planlaması
Fiyatlar ve odeme altyapisi henuz aktif degildir. Bunlar ticari arayuz taslaklaridir.|Fiyatlar ve ödeme altyapısı henüz aktif değildir. Bunlar ticari arayüz taslaklarıdır.
Araştırma prototipi uzerinden olceklendirilebilir urun yaklasimi.|Araştırma prototipi üzerinden ölçeklendirilebilir ürün yaklaşımı.
Demoyu ac|Demoyu aç
Iletisime gec (demo)|İletişime geç (demo)
Alarm kayitlarini rota, onem ve inceleme durumuna gore yonetin.|Alarm kayıtlarını rota, önem ve inceleme durumuna göre yönetin.
filtrelenmis kayit|filtrelenmiş kayıt
ID, rota veya gerekce ara...|ID, rota veya gerekçe ara...
Aramanizla eslesen alarm bulunamadi.|Aramanızla eşleşen alarm bulunamadı.
'Tumu'|'Tümü'
>Tumu<|>Tümü<
Abonelik ve faturalandirma|Abonelik ve faturalandırma
Ticari plan ve fatura gorunumleri; gercek odeme altyapisi aktif degildir.|Ticari plan ve fatura görünümleri; gerçek ödeme altyapısı aktif değildir.
Demo ortami kredi karti veya odeme bilgisi toplamaz. Asagidaki paket gorunumu urun tasarimidir.|Demo ortamı kredi kartı veya ödeme bilgisi toplamaz. Aşağıdaki paket görünümü ürün tasarımıdır.
Ucretsiz arastirma prototipi|Ücretsiz araştırma prototipi
Ucretlendirme ve ticari sozlesme etkin degildir.|Ücretlendirme ve ticari sözleşme etkin değildir.
Planlari gor|Planları gör
Odeme yontemi|Ödeme yöntemi
Kayitli kart bulunmuyor. Bu prototip odeme bilgisi saklamaz.|Kayıtlı kart bulunmuyor. Bu prototip ödeme bilgisi saklamaz.
Fatura gecmisi|Fatura geçmişi
Henuz fatura olusturulmadi. Faturalandirma gercek urun yayina alindiginda acilacaktir.|Henüz fatura oluşturulmadı. Faturalandırma gerçek ürün yayına alındığında açılacaktır.
"""

targets = {
    src / "components" / "Layout.jsx": layout,
    src / "components" / "Common.jsx": common,
    src / "pages" / "Pages.jsx": pages
}

changes = {}

for path, replacements in targets.items():
    if not path.exists():
        print("Bulunamadi:", path)
        continue

    original = path.read_text(encoding="utf-8-sig")
    updated = original
    count = 0

    pairs = [
        line.split("|", 1)
        for line in replacements.strip().splitlines()
        if "|" in line
    ]

    for old, new in sorted(pairs, key=lambda x: -len(x[0])):
        count += updated.count(old)
        updated = updated.replace(old, new)

    if updated != original:
        changes[path] = updated
        print(path.name, "-", count, "duzeltme")

index = root / "frontend" / "index.html"

if index.exists():
    original = index.read_text(encoding="utf-8-sig")
    updated = re.sub(
        r'(<html\b[^>]*\blang\s*=\s*)(["\'])(.*?)\2',
        lambda m: m.group(1) + m.group(2) + "tr" + m.group(2),
        original,
        count=1,
        flags=re.I
    )

    if not re.search(r'<html\b[^>]*\blang\s*=', updated, re.I):
        updated = re.sub(r'<html\b', '<html lang="tr"', updated, count=1, flags=re.I)

    if not re.search(r'<meta\b[^>]*charset\s*=', updated, re.I):
        updated = re.sub(
            r'<head\b[^>]*>',
            lambda m: m.group(0) + '\n<meta charset="UTF-8">',
            updated,
            count=1,
            flags=re.I
        )

    if updated != original:
        changes[index] = updated

for path, content in changes.items():
    dest = backup / path.relative_to(root)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(path, dest)
    path.write_text(content, encoding="utf-8")

print()
print("Turkce yamasi tamamlandi.")
print("Guncellenen dosya:", len(changes))
print("Yedek:", backup if changes else "Degisiklik gerekmedi")
print("Veritabani ve model dosyalari degistirilmedi.")
