@echo off
setlocal
REM 將工作目錄切換到此 bat 檔所在的資料夾 (自動處理 UNC 路徑)
pushd "%~dp0"

title AI Document Agent - 執行中

REM ==========================================
REM  動態路徑設定 (Dynamic Configuration)
REM ==========================================
REM 自動取得當前目錄作為專案根目錄
set "PROJECT_ROOT=%CD%"

REM 設定 HuggingFace 路徑 (自動指向當前目錄下的 HuggingFace 資料夾)
set "HF_HOME=%PROJECT_ROOT%\HuggingFace"
set "VENV_DIR=venv"
set "HF_HUB_OFFLINE=1"

echo ====================================================
echo      正在啟動文件分析系統 (Document LLM)
echo      專案路徑: %PROJECT_ROOT%
echo ====================================================

REM 1. 檢查虛擬環境
if not exist "%PROJECT_ROOT%\%VENV_DIR%\Scripts\activate.bat" (
    echo [ERROR] 找不到虛擬環境！
    echo [CHECK] 請確認 %PROJECT_ROOT%\%VENV_DIR% 是否存在。
    pause
    exit /b
)

REM ==========================================
REM [DEBUG] 環境變數確認 (Environment Check)
REM ==========================================
echo ----------------------------------------------------
echo [檢查點] 請確認以下路徑與指令是否正確:
echo PROJECT_ROOT:  "%PROJECT_ROOT%"
echo HF_HOME:       "%HF_HOME%"
echo VENV_ACTIVATE: "%PROJECT_ROOT%\%VENV_DIR%\Scripts\activate.bat"
echo ----------------------------------------------------
echo 若有誤，請直接關閉視窗 (或 Ctrl+C)。
echo 若正確，請按任意鍵繼續執行...
pause

REM 2. 啟動虛擬環境
echo [INFO] 正在啟動虛擬環境...
call "%PROJECT_ROOT%\%VENV_DIR%\Scripts\activate.bat"

set "OLLAMA_DEBUG=1"


REM 2.5 檢查並啟動 Ollama
echo [INFO] 正在檢查 Ollama 服務狀態...
curl -s http://localhost:11434/api/tags >nul 2>&1
if %errorlevel% neq 0 (
    echo [INFO] 偵測到 Ollama 未啟動，正在嘗試啟動...
    start "Ollama Service" /min ollama serve
    echo [INFO] 等待 Ollama 服務就緒 (約 5 秒)...
    timeout /t 5 >nul
) else (
    echo [INFO] Ollama 服務已在執行中 (Good).
)

 
REM --- 4. 最後才啟動 Streamlit ---
REM 3. 發射！
echo [INFO] 正在開啟網頁介面...
echo ----------------------------------------------------
streamlit run src/web_ui.py

REM 如果程式崩潰，這行會讓視窗留著，讓你看得到錯誤訊息
pause