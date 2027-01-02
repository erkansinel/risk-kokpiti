@echo off
setlocal
title Likidite Kokpiti - dogrulama
rem  Testleri yalnizca sentetik veriyle calistirir. Sirket Excel'i acilmaz.
rem  Testler gecici dosyalarini %TEMP% altinda olusturur ve kendileri temizler.
cd /d "%~dp0"
set "VPY=.venv\Scripts\python.exe"
if not exist "%VPY%" goto :ortam_yok
"%VPY%" -c "import pytest, streamlit, pandas, numpy, plotly, openpyxl"
if errorlevel 1 goto :ortam_yok

set "KOKPIT_ORNEK="
set "PYTHONDONTWRITEBYTECODE=1"
"%VPY%" -c "import sys, streamlit, pandas; print('Python', sys.version.split()[0], '- Streamlit', streamlit.__version__, '- pandas', pandas.__version__)"
"%VPY%" -m pytest -q -p no:cacheprovider
if errorlevel 1 goto :basarisiz
echo.
echo SONUC: BASARILI - butun testler gecti.
pause
exit /b 0

:basarisiz
echo.
echo SONUC: BASARISIZ - yukaridaki FAILED satirlarini kopyalayip iletin.
pause
exit /b 1

:ortam_yok
echo [HATA] .venv veya gerekli paketlerden biri yok. Kurulum yonergesi icin baslat.bat calistirin.
pause
exit /b 1
