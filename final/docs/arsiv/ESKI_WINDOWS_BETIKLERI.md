# Onceki Windows baslatma betiklerinin arsivi

Yalnizca gecmis surumun komut referansidir. Bu surumde .bat dosyasi kullanilmaz; README_BASLA.md ve VS Code gorevlerini izleyin.

## 00_KURULUM_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
py -3 -m venv .venv
if errorlevel 1 (echo Python 3 gerekli. & pause & exit /b 1)
.venv\Scripts\python.exe -m pip install --upgrade pip
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if not exist .env (copy .env.example .env)
echo.
echo .env dosyasindaki parolalari degistiriniz.
echo VS Code ile logscope.code-workspace dosyasini aciniz.
pause
```

## 01_DJANGO_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat calistirin. & pause & exit /b 1)
.venv\Scripts\python.exe scripts\run_django.py
pause
```

## 02_FASTAPI_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat calistirin. & pause & exit /b 1)
.venv\Scripts\python.exe scripts\run_api.py
pause
```

## 03_REACT_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0\frontend"
if not exist node_modules (call npm install)
call npm run dev
pause
```

## 04_POSTGRES_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .env (copy .env.example .env & echo .env parolalarini degistirin & pause & exit /b 1)
docker compose up -d postgres
pause
```

## 05_LOCUST_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat calistirin. & pause & exit /b 1)
.venv\Scripts\python.exe scripts\run_locust.py
pause
```

## 06_TUM_SERVISLER_DOCKER_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist ".env" copy ".env.example" ".env"
echo .env dosyasindaki ornek parolalari degistirdiniz mi?
echo Servisler: PostgreSQL, FastAPI, Django ve React.
docker compose up --build
pause
```

## 07_POSTGRES_KONTROL_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
docker compose exec postgres psql -U logscope_dev -d logscope -c "SELECT count(*) AS table_count FROM information_schema.tables WHERE table_schema='logscope' AND table_type='BASE TABLE';"
pause
```

## 08_HAFTA2_5_TEST_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat calistirin. & pause & exit /b 1)
.venv\Scripts\python.exe -m pytest -q tests
if errorlevel 1 (echo Python testleri basarisiz. & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.week2_5_audit
if errorlevel 1 (echo Dosya kontrolu basarisiz. & pause & exit /b 1)
pushd frontend
call npm run check:jsx
if errorlevel 1 (popd & pause & exit /b 1)
call npm run check:routes
popd
echo Tam otomatik derleme icin: cd frontend ^&^& npm install ^&^& npm run build
pause
```

## 09_HAFTA3_LOCUST_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once kurulum yapin. & pause & exit /b 1)
echo UYARI: Bu islem sadece yerel Django 127.0.0.1:8001 icindir.
echo 8 senaryo x 5 seed x 34 dk = yaklasik 22 saat 40 dk kontrollu test.
echo LOGSCOPE_ENABLE_ANOMALY_ENDPOINTS=1 olmalidir.
echo Tamamlama kesilirse tekrar baslatilabilir. 
set /p ANSWER=Devam icin EVET yazin: 
if /I not "%ANSWER%"=="EVET" (echo Iptal edildi. & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.run_locust_matrix --minutes-per-case 34 --users 20
pause
```

## 10_HAFTA3_ETIKET_KABUL_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once kurulum yapin. & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.verify_live_runs --manifest reports\hafta3\live_locust\locust_runs_manifest.csv
if errorlevel 1 (echo Gercek HTTP kosu dosyalarinin butunlugu dogrulanamadi. & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.prepare_locust_dataset --manifest reports\hafta3\live_locust\locust_runs_manifest.csv --out reports\hafta3\live_locust_prepared
if errorlevel 1 (echo Gercek HTTP matrisi eksik. & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.verify_week3_acceptance --manifest reports\hafta3\live_locust_prepared\scenario_manifest.csv
pause
```

## 11_HAFTA4_POSTGRES_MIGRATION_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once kurulum yapin. & pause & exit /b 1)
if not exist .env (echo .env dosyasi yok. & pause & exit /b 1)
echo PostgreSQL Docker Desktop ile baslatilmali; .env LOGSCOPE_USE_POSTGRES=1 olmali.
.venv\Scripts\python.exe -m scripts.apply_postgres_migrations
if errorlevel 1 (echo Migration basarisiz. & pause & exit /b 1)
echo Migration basarili. Canli veri yukleme icin docs/HAFTA2_5_TESLIM.md dosyasina bakin.
pause
```

## 12_HAFTA5_DENEY_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once kurulum yapin. & pause & exit /b 1)
echo Bu komut HTTP degil, cevrim disi sentetik 5 seed uzerinde model karsilastirmasi yapar.
.venv\Scripts\python.exe -m scripts.week3_5_report
pause
```

## 13_HAFTA6_OFFLINE_JSONL_EGITIM_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
echo.
echo HAFTA 6 - CEVRIM DISI SENTETIK JSONL (GERCEK LOCUST DEGIL)
echo 142726 simule olaydan B0 / B1 / B1+D / B1+S / B2 yeniden egitilecek.
if not exist reports\hafta3\logscope_offline_seed42_1200m.jsonl (
 echo Kayit dosyasi yok; statik sentetik 1200 dakika yeniden URETILIYOR (gercek HTTP degil).
 .venv\Scripts\python.exe -m scripts.week3_generate_dataset --minutes 1200 --rate 102 --seed 42 --out reports\hafta3
 if errorlevel 1 (echo SENTETIK VERI OLUSTURMA HATASI & pause & exit /b 1)
)
.venv\Scripts\python.exe -m scripts.week6_train_evaluate --jsonl reports\hafta3\logscope_offline_seed42_1200m.jsonl --manifest reports\hafta3\scenario_manifest_seed42.csv --out reports\hafta6 --models-out models\hafta6
if errorlevel 1 (echo EGITIM BASARISIZ & pause & exit /b 1)
echo Rapor: reports\hafta6\model_comparison.json
echo Model: models\hafta6\research_week6.joblib
pause
```

## 14_HAFTA6_CANLI_LOCUST_VERISI_EGITIM_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
echo.
echo GERCEK HTTP verisi icin 09 ve 10 numarali komutlarin tamamlaniyor olmasi gerekir.
echo Once 120000+ olay / 1200+ dakika / 8 senaryo / 5 seed kabul kosullarini denetliyoruz.
.venv\Scripts\python.exe -m scripts.verify_week3_acceptance --manifest reports\hafta3\live_locust_prepared\scenario_manifest.csv --events reports\hafta3\live_locust_prepared\locust_labeled_events.jsonl --out reports\hafta3\live_locust_acceptance.json
if errorlevel 1 (echo KABUL GECMEDI. Offline sonuclari gercek Locust olarak adlandirmayin. & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.week6_train_evaluate --jsonl reports\hafta3\live_locust_prepared\locust_labeled_events.jsonl --manifest reports\hafta3\live_locust_prepared\scenario_manifest.csv --out reports\hafta6_live --models-out models\hafta6_live
if errorlevel 1 (echo EGITIM BASARISIZ & pause & exit /b 1)
echo Canli veri raporu: reports\hafta6_live\model_comparison.json
echo Model: models\hafta6_live\research_week6.joblib
pause
```

## 15_HAFTA7_YENI_LOG_SKORLA_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
echo.
echo Bu islem ETIKETSIZ yeni HTTP JSONL dakikalarini donmus modelle skorlar.
echo Varsayilan dosya ornek_veri\80_Dakika_Sentetik.jsonl. Dagilim farki uyarisini dikkate alin.
set /p LOGFILE=JSONL yolu [bos = ornek_veri\80_Dakika_Sentetik.jsonl]: 
if "%LOGFILE%"=="" set "LOGFILE=ornek_veri\80_Dakika_Sentetik.jsonl"
set "MODEL=models\hafta6\research_week6.joblib"
if exist models\hafta6_live\research_week6.joblib set "MODEL=models\hafta6_live\research_week6.joblib"
if not exist "%MODEL%" (echo Egtilmis model dosyasi yok; once 13 veya 14 nolu dosyayi calistirin. & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.week6_train_evaluate --jsonl "%LOGFILE%" --model "%MODEL%" --score-out reports\hafta7\yeni_log_skorlari.csv
if errorlevel 1 (echo SKORLAMA BASARISIZ & pause & exit /b 1)
echo Cikti: reports\hafta7\yeni_log_skorlari.csv
pause
```

## 16_HAFTA2_6_TEST_VE_DERLEME_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
.venv\Scripts\python.exe -m pytest -q tests
if errorlevel 1 (echo Python test HATASI & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.week2_5_audit
if errorlevel 1 (echo Statik dosya audit HATASI & pause & exit /b 1)
pushd django_demo
..\.venv\Scripts\python.exe manage.py test events
if errorlevel 1 (popd & echo Django test HATASI & pause & exit /b 1)
popd
pushd frontend
if not exist node_modules call npm install --no-audit --no-fund
if errorlevel 1 (popd & echo React bagimlilik kurulum HATASI & pause & exit /b 1)
call npm run check:jsx
if errorlevel 1 (popd & pause & exit /b 1)
call npm run check:routes
if errorlevel 1 (popd & pause & exit /b 1)
call npm run build
if errorlevel 1 (popd & echo React BUILD HATASI & pause & exit /b 1)
popd
echo Python + Django + React kaynak ve build testleri gecti.
echo PostgreSQL ve gercek Locust veri kabulu bu komuttan BAGIMSIZ ayrica yapilir.
pause
```

## 17_POSTGRES_ENTEGRASYON_SMOKE_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
if not exist .env (echo Once .env dosyasini hazirlayin & pause & exit /b 1)
echo Docker Desktop ve PostgreSQL aktif, LOGSCOPE_USE_POSTGRES=1 olmali.
.venv\Scripts\python.exe -m scripts.apply_postgres_migrations
if errorlevel 1 (echo Migration HATASI & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.smoke_postgres_integration
if errorlevel 1 (echo Gercek PostgreSQL smoke HATASI & pause & exit /b 1)
echo PostgreSQL API + canonical sema smoke testleri gecti.
pause
```

## 18_ANA_VERI_SETI_OFFLINE_URET_KONTROL_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat calistirin. & pause & exit /b 1)
echo Bu sadece OFFLINE SIMULASYON veri setidir, gercek HTTP Locust deneyini tamamlamaz.
.venv\Scripts\python.exe -m scripts.build_main_dataset --out datasets\ana
if errorlevel 1 (pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.verify_main_dataset
if errorlevel 1 (pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.export_main_features
if errorlevel 1 (pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.week6_train_evaluate --jsonl datasets\ana\logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl --manifest datasets\ana\logscope_ana_dakika_etiketleri.csv --out reports\ana_veri_model --models-out models\ana_veri_model
if errorlevel 1 (pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.compare_external_datasets
if errorlevel 1 (pause & exit /b 1)
echo OFFLINE verisetinin egitim ve kontrol asamasi bitti. GERCEK HTTP icin 09 ve 10 numarali betikleri calistirin.
pause
```

## 19_HARICI_VERI_SETI_KARSILASTIR_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat calistirin. & pause & exit /b 1)
echo Orijinal akademik veri setleri indirilmeli. CSIC ana klasoru zorunlu, Biblio istege bagli.
if "%~1"=="" (
  echo Ornek: 19_HARICI_VERI_SETI_KARSILASTIR_WINDOWS.bat "datasets\harici\CSIC_2010" "datasets\harici\Biblio-US17"
  pause & exit /b 1
)
if "%~2"=="" (
  .venv\Scripts\python.exe -m scripts.compare_external_datasets --csic-dir "%~1" --out reports\harici\dogrulanabilir_istek_duzeyi_karsilastirma.json
) else (
  .venv\Scripts\python.exe -m scripts.compare_external_datasets --csic-dir "%~1" --biblio-dir "%~2" --out reports\harici\dogrulanabilir_istek_duzeyi_karsilastirma.json
)
if errorlevel 1 (echo Kaynak veri bicimi eksik veya gecersiz; sonuclar uydurulmaz. & pause & exit /b 1)
echo Harici isteg-duzeyi sonuc dosyasi: reports\harici\dogrulanabilir_istek_duzeyi_karsilastirma.json
pause
```

## 20_HAFTA6_KRONOLOJIK_KARSILASTIR_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
echo Hafta 6: 5 tohumdan 3 ileri-zaman test donemi, OFFLINE SIMULASYON.
.venv\Scripts\python.exe -m scripts.rolling_backtest --jsonl datasets\ana\logscope_ana_5tohum_OFFLINE_SIMULASYON.jsonl --manifest datasets\ana\logscope_ana_dakika_etiketleri.csv --out reports\rolling_backtest
if errorlevel 1 (echo Kronolojik test HATASI & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.project_readiness
pause
```

## 21_KALITE_KAPISI_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
echo LogScope temel testler: Python / React JSX / rota / ana veri kabul.
.venv\Scripts\python.exe -m pytest -q tests
if errorlevel 1 (echo Python testleri BASARISIZ & pause & exit /b 1)
.venv\Scripts\python.exe -m scripts.verify_main_dataset
if errorlevel 1 (echo Ana veri kontrolu BASARISIZ & pause & exit /b 1)
pushd frontend
call npm run check:jsx
if errorlevel 1 (popd & pause & exit /b 1)
call npm run check:routes
if errorlevel 1 (popd & pause & exit /b 1)
popd
.venv\Scripts\python.exe -m scripts.project_readiness
pause
```

## 22_HAFTA7_DONMUS_MODEL_ALARM_TEST_WINDOWS.bat

```bat
@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (echo Once 00_KURULUM_WINDOWS.bat & pause & exit /b 1)
echo Frozen model -> FastAPI -> SQLite -> Alarm Merkezi API - test.
.venv\Scripts\python.exe -m pytest -q tests\test_fullstack.py -k frozen_model_end_to_end
if errorlevel 1 (echo Entegrasyon testi BASARISIZ & pause & exit /b 1)
pause
```

## MEVCUT_ASAMA_DERIN_TEST_WINDOWS.bat

```bat
@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "reports\validation" mkdir "reports\validation"
set "PY=python"
if exist ".venv\Scripts\python.exe" set "PY=.venv\Scripts\python.exe"
echo [1/4] Python testleri (gercek istek degil)...
%PY% -m pytest -q tests --junitxml=reports\validation\pytest_current_stage.xml
if errorlevel 1 goto :fail
echo [2/4] 146435 OFFLINE simulasyon kaydini gercek FastAPI/SQLite yoluna sok...
%PY% -m scripts.smoke_offline_dataset_api --out reports\validation\offline_full_api_smoke.json
if errorlevel 1 goto :fail
echo [3/4] React JSX + rota kaynagini denetle...
if not exist "frontend\node_modules" (
  echo UYARI: frontend\node_modules yok. npm --prefix frontend install gerekir.
)
call npm --prefix frontend run check:jsx
if errorlevel 1 goto :fail
call npm --prefix frontend run check:routes
if errorlevel 1 goto :fail
echo [4/4] React build (sadece bagimliliklari kurulu ise)...
if exist "frontend\node_modules" (
  call npm --prefix frontend run build
  if errorlevel 1 goto :fail
) else (
  echo ACIK: React uretim derlemesi atlandi, PASSED sayilmaz.
)
echo Python/API/JSX kontrolleri tamam. Canli PostgreSQL/Django/Locust ayri kanit gerektirir.
exit /b 0
:fail
echo HATA: Bir dogrulama basarisiz. Yukaridaki ciktiya bakiniz.
exit /b 1
```

## MEVCUT_ASAMA_KALITE_KONTROL_WINDOWS.bat

```bat
@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Python ortami yok. Once 00_KURULUM_WINDOWS.bat calistirin.
  exit /b 1
)
if not exist reports\validation mkdir reports\validation
.venv\Scripts\python.exe -m pytest -q tests --junitxml=reports\validation\pytest_results.xml
if errorlevel 1 (
  echo Python testleri basarisiz. Proje henuz kabul edilemez.
  exit /b 1
)
.venv\Scripts\python.exe -m scripts.verify_main_dataset
if errorlevel 1 (
  echo Offline ana veri seti kontrolu basarisiz.
  exit /b 1
)
if exist frontend\node_modules\typescript (
  pushd frontend
  call npm run check:jsx
  if errorlevel 1 (popd & exit /b 1)
  call npm run check:routes
  if errorlevel 1 (popd & exit /b 1)
  call npm run build
  if errorlevel 1 (popd & echo React derlemesi basarisiz & exit /b 1)
  popd
) else (
  echo React tam build icin frontend klasorunde npm install yapilmasi gerekiyor.
  echo Bu kontrol atlandi; tam sistem kabul edildi ANLAMINA GELMEZ.
)
.venv\Scripts\python.exe -m scripts.project_readiness
if errorlevel 1 exit /b 1
echo.
echo KOD VE SENTETIK VERI KONTROLLERI BITTI.
echo Gercek Locust, Django, PostgreSQL, React build, p95 kabul kosullarina ayrica bakiniz.
exit /b 0
```
