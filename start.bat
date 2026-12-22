@echo off
title AI Token Monitor - Startup

echo AI Token Monitor - Başlatılıyor...
echo.

REM Check Python is available
python --version >nul 2>&1
if errorlevel 1 (
    echo HATA: Python bulunamadi. Lutfen Python 3.10+ yuklu bir sekmede oldugunuzden emin olun.
    pause
    exit /b 1
)

REM Check and install dependencies
if not exist "requirements.txt" (
    echo HATA: requirements.txt dosyasi bulunamadi.
    pause
    exit /b 1
)

echo Bagli oldugumuz hedef sunucuyu giriniz (varsayilan: http://127.0.0.1:31415):
set /p TARGET_URL="TARGET_URL: "
if "%TARGET_URL%"=="" set TARGET_URL=http://127.0.0.1:31415

echo.
echo Hedef URL: %TARGET_URL%
echo Port: 8090
echo.

REM Set environment variables
set TARGET_URL=%TARGET_URL%
set PORT=8090

REM Start proxy.py in background
echo Proxy baslatiliyor...
python proxy.py > proxy.log 2>&1

REM Wait for server to start
echo Sunucu baslatiliyor...
timeout /t 2 >nul

REM Open dashboard in browser
echo.
echo Dashboard aciliyor: http://127.0.0.1:8090
start "" "http://127.0.0.1:8090"

echo.
echo AI Token Monitor baslatildi!
echo.
echo Cikis yapmak icin bu pencerede bir tusa basin.
pause >nul

REM Stop the proxy server
echo.
echo Proxy durduruluyor...
taskkill /f /im uvicorn.exe >nul 2>&1
taskkill /f /im python.exe /fi "WINDOWTITLE eq AI Token Monitor" >nul 2>&1
echo Kapandiniz.