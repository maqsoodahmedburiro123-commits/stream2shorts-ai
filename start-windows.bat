@echo off
setlocal
REM ============================================================
REM  Stream2Shorts AI - Windows one-click launcher
REM  Double-click this file. Backend + frontend start in two
REM  separate windows. Keep both windows open while using.
REM  Band karne ke liye: dono windows close karein.
REM ============================================================

cd /d "%~dp0"

echo.
echo ============================================
echo   Stream2Shorts AI - starting...
echo ============================================
echo.

REM ---- Checks ---------------------------------------------------
where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python nahi mila. Install: winget install Python.Python.3.12
    echo         Install ke baad ye window band kar ke dobara kholen.
    pause
    exit /b 1
)
where node >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Node.js nahi mila. Install: winget install OpenJS.NodeJS.LTS
    echo         Install ke baad ye window band kar ke dobara kholen.
    pause
    exit /b 1
)
where ffmpeg >nul 2>nul
if errorlevel 1 (
    echo [WARNING] FFmpeg nahi mila - video processing kaam nahi karegi.
    echo           Install: winget install Gyan.FFmpeg
    echo           Phir ye file dobara double-click karein.
    echo.
)

REM ---- Backend setup (one time) ---------------------------------
if not exist "backend\.venv\Scripts\python.exe" (
    echo One-time setup: Python virtual environment ban raha hai...
    python -m venv backend\.venv
    "backend\.venv\Scripts\python.exe" -m pip install --upgrade pip --quiet
    echo Backend dependencies install ho rahi hain (5-10 min, sirf pehli dafa)...
    "backend\.venv\Scripts\python.exe" -m pip install -r backend\requirements.txt
)

REM ---- Start backend + frontend in separate windows -------------
echo Backend start ho raha hai (window 1)...
start "Stream2Shorts Backend" cmd /k "cd /d %~dp0backend && .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000"

echo Frontend start ho raha hai (window 2, pehli dafa me 2-4 min)...
start "Stream2Shorts Frontend" cmd /k "cd /d %~dp0frontend && npm install --no-audit --no-fund && npm run dev"

REM ---- Open browser once frontend boots -------------------------
start "" cmd /c "timeout /t 25 /nobreak >nul && start http://localhost:3000"

echo.
echo ============================================
echo   READY!
echo   UI (is PC par):  http://localhost:3000
echo   API docs:        http://localhost:8000/docs
echo.
echo   Phone se chalane ke liye (same Wi-Fi):
echo     1. Dono windows open rakhein
echo     2. Phone browser me kholen:  http://PC-IP:3000
echo     3. PC-IP pata karein: cmd me "ipconfig" chalayen,
echo        "IPv4 Address" wala number (misal: 192.168.1.23)
echo ============================================
echo.
echo Ye window ab band kar saktay hain (dusri 2 windows chal rahi hain).
timeout /t 8 >nul
endlocal
