@echo off
chcp 65001 >nul
setlocal
title AI Document Analysis Agent - Installation

REM ==========================================
REM  設定區 (Configuration)
REM ==========================================
set VENV_DIR=venv
set REQUIREMENTS=requirements_clean.txt

echo ====================================================
echo      AI Document Analysis Agent - 安裝精靈
echo ====================================================
echo.

REM 1. 設定 PowerShell 執行權限 (僅當前 Process 有效)
echo [INIT] 設定 PowerShell 執行權限 (Scope: Process)...
powershell -Command "Set-ExecutionPolicy RemoteSigned -Scope Process -Force"
if %errorlevel% neq 0 (
    echo [WARNING] 無法設定 ExecutionPolicy，若稍後遇到權限問題，請以系統管理員身分執行。
) else (
    echo [SUCCESS] 權限設定完成。
)
echo.

REM 2. 檢查 Python 是否安裝
echo [STEP 1/4] 檢查 Python 環境...
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo [ERROR] 找不到 Python！請先安裝 Python 3.9+ 並加入環境變數。
    pause
    exit /b
)
python --version
echo.

REM 3. 建立虛擬環境
if exist "%VENV_DIR%" (
    echo [INFO] 虛擬環境 "%VENV_DIR%" 已存在，將進行更新...
) else (
    echo [STEP 2/4] 正在建立虛擬環境...
    python -m venv %VENV_DIR%
    if %errorlevel% neq 0 (
        echo [ERROR] 虛擬環境建立失敗！
        pause
        exit /b
    )
    echo [SUCCESS] 虛擬環境建立完成。
)
echo.

REM 4. 安裝依賴
echo [STEP 3/4] 正在升級 pip...
call %VENV_DIR%\Scripts\python -m pip install --upgrade pip

echo [STEP 3.5/4] 優先安裝 PyTorch (GPU 版本)...
REM 強制指定從 PyTorch 官方源下載 CUDA 12.1 版本 (最穩)
call %VENV_DIR%\Scripts\pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

echo [STEP 4/4] 正在安裝依賴套件 (依據 %REQUIREMENTS%)...
echo 這可能需要幾分鐘，請耐心等待...
call %VENV_DIR%\Scripts\pip install -r %REQUIREMENTS% --default-timeout=1000

if %errorlevel% neq 0 (
    echo.
    echo [ERROR] 套件安裝失敗！請檢查錯誤訊息。
    pause
    exit /b
)

echo.
echo ====================================================
echo      🎉 安裝成功！ (Installation Complete)
echo ====================================================
echo.
echo 請執行 [runApp.bat] 來啟動應用程式。
echo.
pause
