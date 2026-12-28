@echo off
setlocal
cd /d "%~dp0"
set "BOOTSTRAP="
if defined FATURA_BOOTSTRAP_PYTHON call :tryPython "%FATURA_BOOTSTRAP_PYTHON%"
call :tryPython "%~dp0.venv\Scripts\python.exe"
if not defined BOOTSTRAP for %%P in (py.exe python.exe) do for /f "delims=" %%Q in ('where %%P 2^>nul') do call :tryPython "%%Q"
if not defined BOOTSTRAP for /d %%P in ("%LocalAppData%\Programs\Python\Python*" "%LocalAppData%\Python\pythoncore-*") do call :tryPython "%%~P\python.exe"
if not defined BOOTSTRAP call :tryPython "%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not defined BOOTSTRAP (
  where winget.exe >nul 2>nul
  if not errorlevel 1 (
    winget install --id Python.Python.3.13 --exact --source winget --silent --accept-source-agreements --accept-package-agreements
    for /d %%P in ("%LocalAppData%\Programs\Python\Python*" "%LocalAppData%\Python\pythoncore-*") do call :tryPython "%%~P\python.exe"
  )
)
if not defined BOOTSTRAP (
  echo Python bulunamadi. python.org uzerinden 64-bit Python 3.13 kurup tekrar deneyin.
  exit /b 1
)
"%BOOTSTRAP%" scripts\setup.py %*
exit /b %ERRORLEVEL%

:tryPython
if defined BOOTSTRAP exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "import sys; sys.exit(0 if (3,12)<=sys.version_info[:2]<=(3,14) and sys.maxsize>2**32 else 1)" >nul 2>nul
if not errorlevel 1 set "BOOTSTRAP=%~1"
exit /b 0
