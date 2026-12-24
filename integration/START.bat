@echo off
setlocal
if not defined QDEMIC_CLOUD set "QDEMIC_CLOUD=1"
cd /d "%~dp0"
set PYTHONDONTWRITEBYTECODE=1
set PYTHONUTF8=1
if not defined DEMO_PASSWORD (
  set "DEMO_PASSWORD=12345678"
  echo Database baru memakai akun demo: MHS001, DSN001, PTG001, ADM001 ^| Sandi: 12345678
)
py -3.12 -V >nul 2>&1
if not errorlevel 1 (
  py -3.12 -B "run.py" %*
  goto finish
)
py -3 -V >nul 2>&1
if not errorlevel 1 (
  py -3 -B "run.py" %*
  goto finish
)
python -V >nul 2>&1
if errorlevel 1 (
  echo Pasang Python 3.12 dan aktifkan Add Python to PATH.
  pause
  exit /b 1
)
python -B "run.py" %*
:finish
set "rc=%errorlevel%"
if not "%rc%"=="0" if "%~1"=="" pause
exit /b %rc%
