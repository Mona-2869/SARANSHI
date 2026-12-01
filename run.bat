@echo off
setlocal
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Creating SARANSHI virtual environment...
  python -m venv .venv
)
call .venv\Scripts\activate
python -c "import fastapi, uvicorn" >nul 2>&1
if errorlevel 1 (
  echo Installing SARANSHI requirements (first run only)...
  python -m pip install -r requirements.txt
)
echo Starting SARANSHI...
start "SARANSHI Browser" cmd /c "timeout /t 3 /nobreak ^>nul ^& start http://127.0.0.1:8000"
python -m uvicorn main:app --reload
