@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion

set PORT_WEB=7861
REM Don't check OpenClaw gateway port (18789) to avoid killing it

echo ========================================
echo ClawBody Smart Restart (Port-based)
echo ========================================
echo.

echo [1/4] Checking web port %PORT_WEB%...

REM Check if web port is in use
netstat -ano | findstr :%PORT_WEB% | findstr LISTENING >nul
if !errorlevel! equ 0 (
    echo   [!] Port %PORT_WEB% is IN USE - application is running

    echo [2/4] Finding PID using port %PORT_WEB%...
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr :%PORT_WEB% ^| findstr LISTENING') do (
        set FOUND_PID=%%a
        echo   Found PID: !FOUND_PID!
    )

    if defined FOUND_PID (
        echo [3/4] Stopping existing instance...
        taskkill /F /PID !FOUND_PID! >nul 2>&1
        if !errorlevel! equ 0 (
            echo   [+] Stopped PID !FOUND_PID!
        ) else (
            echo   [-] Failed to stop
            exit /b 1
        )

        echo [4/4] Waiting for port to be released...
        timeout /t 3 /nobreak >nul
        echo   [+] Port should be released now
    )
) else (
    echo   [+] Port %PORT_WEB% is free
    echo [2/4] No existing instance found
)

echo.
echo Starting new ClawBody instance...
cd /d C:\Users\Administrator\clawbody
start "ClawBody" cmd /k "title ClawBody && .venv\Scripts\python.exe -m reachy_mini_openclaw.main"

echo.
echo ========================================
echo [+] Restart complete!
echo Web Control Panel: http://localhost:%PORT_WEB%
echo ========================================
