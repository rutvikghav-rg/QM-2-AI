@echo off
setlocal
cd /d "%~dp0"

where py >nul 2>nul
if errorlevel 1 (
    echo Python was not found. Install Python 3 from https://www.python.org/downloads/ and try again.
    echo During setup, enable the option to add Python to PATH.
    pause
    exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
    echo Setting up the project environment...
    py -3 -m venv .venv
    if errorlevel 1 goto :failed
)

echo Checking project dependencies...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :failed

echo Starting RouteWise. Keep this window open while using the app.
".venv\Scripts\python.exe" -m streamlit run app.py
if errorlevel 1 goto :failed
exit /b 0

:failed
echo.
echo RouteWise could not start. Check the message above, then try again.
pause
exit /b 1
