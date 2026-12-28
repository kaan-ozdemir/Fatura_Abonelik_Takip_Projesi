@echo off
setlocal
cd /d "%~dp0"
set "PYTHON=%~dp0.venv\Scripts\python.exe"
if not exist "%PYTHON%" (
  echo Sanal ortam yok. Once kurulum.bat dosyasini calistirin.
  exit /b 1
)
"%PYTHON%" -m scripts.check_connection --ping-only
if errorlevel 1 echo Baglanti kurulamadi. Uygulama penceresinden yeniden deneyebilirsiniz.
"%PYTHON%" main.py %*
exit /b %ERRORLEVEL%
