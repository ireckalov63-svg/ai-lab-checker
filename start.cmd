@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo Please follow README.md to install the Python environment.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m streamlit run app.py --server.headless=false --server.address=127.0.0.1
if errorlevel 1 pause
