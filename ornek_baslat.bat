@echo off
rem  Sentetik ornek veriyle baslatir. Sirket Excel'i acilmaz.
rem  Ayar yalnizca bu pencere icin gecerlidir.
setlocal
set "KOKPIT_ORNEK=1"
cd /d "%~dp0"
if not exist "baslat.bat" goto :yok
call baslat.bat
exit /b %errorlevel%

:yok
echo [HATA] baslat.bat bu klasorde yok. Bu dosyayi kokpit klasorunden calistirin.
pause
exit /b 1
