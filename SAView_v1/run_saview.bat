@echo off
rem SAView launcher for Windows: double-click, or  run_saview.bat file.grid
rem First run makes a private Python environment in .venv and installs requirements.txt.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    echo Setting up SAView ^(first run only^)...
    py -3 -m venv .venv 2>nul || python -m venv .venv
    if not exist ".venv\Scripts\python.exe" ( echo Could not create .venv - install Python 3.10+ from python.org & pause & exit /b 1 )
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || ( rmdir /s /q .venv & pause & exit /b 1 )
)
start "" ".venv\Scripts\pythonw.exe" main.py %*
