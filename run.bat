@echo off
rem ASCII only - do not add Korean text to this file (cmd encoding issue)
cd /d "%~dp0"

echo ============================================
echo  Video Summary App - Setup and Run
echo ============================================

rem --- Check real Python (not Microsoft Store stub) ---
python --version >nul 2>nul
if errorlevel 1 (
    echo.
    echo [ERROR] Python is not working. Two common causes:
    echo   1. Python not installed - get it from https://www.python.org/downloads/
    echo      and CHECK "Add python.exe to PATH" during install.
    echo   2. Microsoft Store stub - open Windows Settings, search
    echo      "app execution aliases" and turn OFF python.exe / python3.exe
    pause
    exit /b 1
)
echo Found:
python --version

rem --- Create venv ---
if not exist .venv\Scripts\python.exe (
    echo.
    echo [1/3] Creating virtual environment ... please wait about 30s
    python -m venv .venv
    if errorlevel 1 (
        echo [ERROR] venv creation failed. See message above.
        pause
        exit /b 1
    )
)
echo [1/3] Virtual environment OK

rem --- Install packages (verbose so you can see progress) ---
echo.
echo [2/3] Installing packages. FIRST RUN DOWNLOADS ~300MB+
echo       and can take 5-15 minutes. Progress is shown below.
echo       (faster-whisper / ctranslate2 are large packages)
echo.
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Package install failed. See message above.
    pause
    exit /b 1
)
echo [2/3] Packages OK

rem --- .env ---
if not exist .env (
    copy .env.example .env >nul
    echo.
    echo *** .env file created. Enter your ANTHROPIC_API_KEY, save, then run again. ***
    notepad .env
    exit /b
)

echo.
echo [3/3] Starting server: http://localhost:8765
echo       Keep this window open while using the app.
echo       Server output is also saved to server.log
chcp 65001 >nul
start http://localhost:8765
python -m uvicorn app.main:app --host 0.0.0.0 --port 8765 2>&1 | python -c "import sys; f=open('server.log','w',encoding='utf-8',buffering=1); [print(l,end='') or f.write(l) for l in sys.stdin]"
echo.
echo [SERVER STOPPED] Check messages above or server.log
pause
