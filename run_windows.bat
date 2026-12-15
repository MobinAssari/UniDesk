@echo off
setlocal
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  where py >nul 2>nul
  if errorlevel 1 (python -m venv .venv) else (py -3 -m venv .venv)
)
set "PY=.venv\Scripts\python.exe"
"%PY%" -c "import sys,sqlite3;assert sys.version_info>=(3,11) and sqlite3.sqlite_version_info>=(3,35)" || goto fail
"%PY%" -c "import fastapi,uvicorn,multipart,jdatetime,psycopg,playwright.sync_api,PIL" 2>nul
if errorlevel 1 (
  "%PY%" -m pip install -r requirements.txt || goto fail
)
"%PY%" launch.py
if errorlevel 1 goto fail
exit /b
:fail
echo Check Python 3.11+ and your internet connection.
pause
exit /b 1
