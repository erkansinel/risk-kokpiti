@echo off
setlocal
title Likidite Kokpiti

rem ------------------------------------------------------------
rem  Likidite Kokpiti baslatici
rem  Paket KURMAZ, dosya silmez, bilgisayar ayari degistirmez.
rem  Eksik varsa ne yapilacagini yazar ve durur.
rem  Sunucu yalnizca bu bilgisayardan erisilebilir (127.0.0.1).
rem ------------------------------------------------------------

rem Bu dosyanin bulundugu klasore gec; app.py yoksa varsayilan klasore
cd /d "%~dp0"
if not exist "app.py" cd /d "C:\Programlarim\likidite_kokpiti\kokpit"
if not exist "app.py" goto :app_yok

set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" goto :ortam_yok
"%VPY%" -c "import sys" >nul 2>nul
if errorlevel 1 goto :ortam_bozuk
"%VPY%" -c "import streamlit, pandas, numpy, plotly, openpyxl"
if errorlevel 1 goto :paket_yok

echo.
if "%KOKPIT_ORNEK%"=="1" echo *** SENTETIK ORNEK MODU - sirket Excel'i acilmaz ***
echo Likidite Kokpiti baslatiliyor... Tarayici otomatik acilacak.
echo Kapatmak icin bu pencereyi kapatin veya Ctrl+C basin.
echo.
"%VPY%" -m streamlit run app.py --server.address 127.0.0.1 --server.showEmailPrompt false --browser.gatherUsageStats false
if errorlevel 1 goto :calisma_hatasi
goto :eof

:app_yok
echo [HATA] app.py bulunamadi. Bu dosyayi kokpit klasorune koyun.
goto :hata

:ortam_yok
echo [HATA] Python ortami bulunamadi: .venv
echo.
echo Kurulum icin bu klasorde komut istemi acip asagidaki iki komutu calistirin.
echo Python 3.10 veya ustu gerekir. Ikinci komut internetten paket indirir.
echo.
echo     py -3 -m venv .venv
echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
goto :hata

:ortam_bozuk
echo [HATA] .venv var ama calismiyor. Python kaldirilmis veya tasinmis olabilir.
echo.
echo .venv klasorunun adini .venv_eski yapin (silmeniz gerekmez), sonra:
echo.
echo     py -3 -m venv .venv
echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
goto :hata

:paket_yok
echo.
echo [HATA] Gerekli paketlerden biri eksik veya yuklenemiyor. Ayrinti yukarida.
echo Kurmak isterseniz bu klasorde su komutu calistirin (internetten indirir):
echo.
echo     .venv\Scripts\python.exe -m pip install -r requirements.txt
goto :hata

:calisma_hatasi
echo.
echo [HATA] Uygulama hata ile kapandi. Yukaridaki mesaji kontrol edin.

:hata
echo.
pause
exit /b 1
