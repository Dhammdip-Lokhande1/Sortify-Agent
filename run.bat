@echo off
REM =====================================================
REM  Sortify — One-command launcher for Windows
REM  Usage: Double-click run.bat  OR  run from terminal
REM =====================================================

setlocal EnableDelayedExpansion
title Sortify Agent

echo.
echo  ========================================
echo   ⚡ Sortify — Local Concierge Agent
echo  ========================================
echo.

REM --- Check Python ---
where python >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] Python not found. Please install Python 3.10+ from https://python.org
    pause
    exit /b 1
)

for /f "tokens=2 delims= " %%v in ('python --version 2^>^&1') do set PYVER=%%v
echo [INFO] Python version: %PYVER%

REM --- Create venv if not exists ---
if not exist ".venv" (
    echo [INFO] Creating virtual environment…
    python -m venv .venv
    if !errorlevel! neq 0 (
        echo [ERROR] Failed to create virtual environment.
        pause
        exit /b 1
    )
)

REM --- Activate venv ---
call .venv\Scripts\activate.bat

REM --- Install/upgrade dependencies ---
echo [INFO] Installing dependencies (this may take a minute on first run)…
pip install -q -r requirements.txt
if %errorlevel% neq 0 (
    echo [ERROR] Failed to install dependencies.
    pause
    exit /b 1
)

REM --- Open browser after short delay ---
echo [INFO] Starting Sortify server at http://localhost:8765
start /b cmd /c "timeout /t 2 >nul && start http://localhost:8765"

REM --- Start server ---
python -m uvicorn backend.main:app --host 0.0.0.0 --port 8765 --reload

pause
