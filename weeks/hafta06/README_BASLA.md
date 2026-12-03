# V9 — Hafta 06 kapanış güncellemesi

**İlk olarak [HAFTA_06_KAPANIS_BASLA.md](HAFTA_06_KAPANIS_BASLA.md) dosyasını okuyun.** Hafta 3/4 canlı doğrulama komutları eklendi; bağımlılık engelleri ve henüz tamamlanmamış kabul ölçütleri açıkça kaydedildi. Hafta 7–9 işlerine geçilmedi. Biblio-US17 isteğe bağlıdır ve bu çalışma kapsamı dışındadır.

---

# V9 — Güncel sürüm

**Önce [F1_V9_BASLA.md](F1_V9_BASLA.md) dosyasını okuyun.** V9, iki gerçek Y sunucu grubu, B2-Consensus, gerçek yerel API pilotu ve panel düzeltmeleri içerir. İlk grup iki hedefi karşılıyor; ikinci grup ve bağımsız kaynak başarısı henüz karşılanmadı. Aşağıdaki eski rehberler tarihsel olarak korunmuştur.

---

# V8 Organization Y — yeni baslangic

**Yeni V8 deneyleri icin [F1_V8_BASLA.md](F1_V8_BASLA.md) dosyasini oku.** Referans Y aktarimi ve yerel deneyler `reports/hafta06_v8/` altinda. B2+L hedefi yerel veride sagladi; ozgun B2 ve kaynaklar arasi genelleme henuz saglanmadi.

---

# En yeni model deneyleri: V7

[F1_V7_BASLA.md](F1_V7_BASLA.md) dosyasını izle. Önceki kurulum ve uygulama rehberi aşağıda korunmuştur.

# Guncel V4-V6 ve ek deneyler

Once `F1_V456_BASLA.md` dosyasini oku. Tam veri/deney durumu: `datasets/harici/VERI_KAYNAKLARI.md`.

# LogScope - Tam VS Code calisma alani | 2 Aralik 2026

Firat Universitesi - Yapay Zeka ve Veri Muhendisligi Tasarimi

Bu ZIP, onceki tam LogScope kod tabanini ve Hafta 06 hedef odakli deneylerin son surumunu tek kok klasorde birlestirir. Hem 146.435 offline simulasyon olayi hem de kullanicinin yukledigi `organization-x.zip` veri kaynagi pakettedir. Ayri bir ZIP indirmeye veya veri tasimaya gerek yoktur. Yeni deney kodu arastirma adayi olarak tutulur; mevcut uygulama ve donmus model artefaktlari degistirilmemistir.

## A. Once gercek veri deneyini calistir (Windows / VS Code)

1. ZIP'in tamamini cikart. VS Code'da `LogScope_Tam_VSCode` klasorunu ac veya `logscope.code-workspace` dosyasini ac.
2. Python 3.11 veya 3.12 onerilir. Terminal > New Terminal (PowerShell) ac.
3. Ilk kurulum icin kok klasorden sirayla:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-experiments.txt
```

`python` bulunamazsa ilk komutta `py -3 -m venv .venv` kullan. Ortami aktif etmek gerekmez.

4. Gercek Organization X deneyini tek komutla calistir:

```powershell
.\.venv\Scripts\python.exe scripts/run_target_experiments.py gercek
```

5. Simulasyon deneyini yeniden calistirmak icin:

```powershell
.\.venv\Scripts\python.exe scripts/run_target_experiments.py simulasyon
```

Iki deney birlikte: ` .\.venv\Scripts\python.exe scripts/run_target_experiments.py ikisi `.

Bu adimlar icin Django, PostgreSQL, Docker, Node.js veya GPU gerekmez. Python paketleri ilk kez kurulurken internet gerekir. Gercek veri komutu arsin icinden 15 Apache logunu okur, etiketleri uretir ve tum modelleri degerlendirir. `--prepare-only` secenegi sadece donusumu yapar. Ilk calistirmada hazir CSV'ler uretilir; dosyalarin elle acilmasi gerekmez.

Ciktilar:

- `reports/hafta06_hedef_odakli/simulasyon/`: paketle gelen dogrulanmis simulasyon sonuclari.
- `reports/hafta06_hedef_odakli/organization_x/`: paketle gelen dogrulanmis gercek log sonuclari.
- `reports/hafta06_hedef_odakli/tekrar_simulasyon/`: kendi bilgisayarinda yeni simulasyon ciktilari.
- `reports/hafta06_hedef_odakli/tekrar_organization_x/`: kendi bilgisayarinda yeni gercek veri ciktilari; `hazir_veri/` ve `model/` alt dizinleri.
- `report.json`: metrikler, veri kaynagi ve model ayarlari. `metrics_by_seed.csv`: 5 kosul x 5 tohum. `test_predictions.csv`: test tahminleri.

VS Code Python eklentisi ile Python: Select Interpreter menusu uzerinden `.venv` secilirse Terminal > Run Task menusu de 10-12 numarali deney gorevlerini sunar.

## B. Tum LogScope uygulamasini calistir (istege bagli)

Python 3.11/3.12 ve Node.js 22 LTS (veya Vite 7 ile uyumlu Node surumu) gerekir. Veritabani icin ilk kurulumda SQLite kullanilabilir.

Proje kokunde:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
npm.cmd --prefix frontend install
Copy-Item .env.example .env
```

Mevcut `.env` dosyan varsa uzerine yazma. `.env` icindeki `LOGSCOPE_DEMO_PASSWORD`, `LOGSCOPE_DB_PASSWORD` ve `LOGSCOPE_DJANGO_SECRET` degerlerini degistir. Ilk yerel deneme icin `LOGSCOPE_USE_POSTGRES=0` birak. `.env` dosyasini GitHub'a yukleme.

Uc ayri VS Code terminali ac; her birinde proje kokunden bir komut calistir:

**Terminal 1 - Django test sitesi:**

```powershell
.\.venv\Scripts\python.exe scripts/run_django.py
```

http://127.0.0.1:8001/

**Terminal 2 - FastAPI:**

```powershell
.\.venv\Scripts\python.exe scripts/run_api.py
```

http://127.0.0.1:8000/api/docs

**Terminal 3 - React arayuzu:**

```powershell
npm.cmd --prefix frontend run dev
```

http://127.0.0.1:5173/ - giris: `demo@logscope.local`, sifre `.env` dosyanda belirledigin `LOGSCOPE_DEMO_PASSWORD`. Bu sifre sadece yeni yerel demo veritabaninin ilk olusturulmasinda kullanilir; eski veritabaninda eski parola gecerli olabilir. API calismiyorsa arayuz etiketli demo verisine donebilir; bunu gercek API sonucu sayma.

PostgreSQL icin Docker Desktop ac, `.env` parolasini degistir, `LOGSCOPE_USE_POSTGRES=1` yap ve proje kokunden `docker compose up -d postgres` calistir. Ayrintilar ve migration icin `docs/KURULUM_WINDOWS_VSCODE.md` dosyasini oku. Canli Locust yalnizca kontrollu localhost testi icindir; harici kurum sistemlerini hedefleme.

## C. Dosya haritasi

| Klasor | Icerik |
|---|---|
| `frontend/` | React, 19 ekran, API baglantilari |
| `backend/` | FastAPI, mevcut M1-M4 ve model puanlama |
| `django_demo/` | Django test sitesi, log middleware, Locust senaryolari |
| `db/` | PostgreSQL semalari, veri sozlugu |
| `datasets/ana/` | Simulasyon JSONL ve etiketleri |
| `datasets/harici/organization-x.zip` | Kullanici tarafindan saglanan ham log arsivi |
| `experiments/hafta06/` | Yeni hedef_deney.py, gercek_veri.py, yontem notlari |
| `scripts/` | Baslatma, veri uretme, degerlendirme ve test komutlari |
| `reports/hafta06_hedef_odakli/` | Iki deneyin yeni raporlari ve tahminleri |
| `models/` | Onceki donmus modeller (yeni deneyle otomatik degismez) |
| `diagrams/`, `design/`, `prototip/`, `docs/` | Diyagramlar, tasarim, HTML prototip ve belgeler |
| `tests/`, `.vscode/` | Python testleri ve VS Code gorevleri |

## D. Dogrulama ve hedefler

Bu paket icin yapilan testler ve sonuclar: `docs/TAM_PAKET_DOGRULAMA_20261202.md`.

Simulasyon: B2 F1 %99,59, FPR %0,83. Organization X: B2 F1 %31,01, FPR %4,14. Gercek veri F1 >= %80 hedefi henuz karsilanmadi. Harici etiketler kaynak YAML kurallarindan turetilmistir, bagimsiz dogrulanmis etiketler degildir. Onceki testler artik goruldugunden yeni iyilestirmenin bagimsiz kaniti icin yeni kilitli test verisi gerekir. Canli Django/Locust veri kabulu, PostgreSQL, React derlemesi ve p95 performans hedefleri ayrica test edilmelidir.

Python testlerini yeniden calistir:

```powershell
.\.venv\Scripts\python.exe -m pytest -q tests
```

Onceki `.bat` betikleri kaldirildi; eski belgelerdeki referanslar 29 Ekim surumune aittir. Tum komutlarin tarihsel metin kopyasi `docs/arsiv/ESKI_WINDOWS_BETIKLERI.md` dosyasindadir. Ana baslangic rehberi bu dosyadir.

## E. Veri gizliligi

Ham harici arsiv ve ondan turetilen CSV'ler arastirma amacli yerel kullanim icindir. Kaynak kosullarini ve yayinlama iznini kontrol etmeden bunlari GitHub'a veya baskalarina yukleme. `.gitignore` ham ZIP, yeni test tahminleri ve hazir verileri dislar. Hash kullanimi mutlak anonimlik garantisi degildir. Bu teslim ZIP'i ham arsivi icerir; kamusal paylasimdan once cikart.


## V3 deneyleri (Organization X)

Mevcut sanal ortamla: ` .\.venv\Scripts\python.exe scripts/run_f1_v3.py `

Ayrintilar: `F1_V3_KULLANIM.md`. V3, bagimsiz nihai test degildir ve F1 hedefi henuz karsilanmamistir.
