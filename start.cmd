@echo off
cd /d "%~dp0"
set "PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"
if not exist "%PY%" set "PY=py"
if not exist ".venv\Scripts\python.exe" (
  "%PY%" -m venv .venv || goto failed
)
.venv\Scripts\python.exe -m pip install -r requirements.txt || goto failed
.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
if errorlevel 1 goto failed
exit /b
:failed
echo Check Python 3.12, your internet connection and port 8000.
pause
