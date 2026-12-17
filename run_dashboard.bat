@echo off
rem Double-click to run the dashboard. First run installs packages and loads the data (a few minutes).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
    echo Creating the Python environment...
    python -m venv .venv || (echo Python 3.10 or newer is needed: https://www.python.org/downloads/ & pause & exit /b 1)
    .venv\Scripts\python -m pip install --upgrade pip >nul
    .venv\Scripts\python -m pip install -r requirements.txt || (pause & exit /b 1)
)
.venv\Scripts\python -m streamlit run app.py
pause
