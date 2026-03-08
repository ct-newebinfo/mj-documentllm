#!/bin/bash
set -e

# 將工作目錄切換到此腳本所在的資料夾
cd "$(dirname "$0")"

PROJECT_ROOT=$(pwd)

echo "===================================================="
echo "     啟動文件分析系統 (Document LLM)"
echo "     專案路徑: $PROJECT_ROOT"
echo "===================================================="

# 動態路徑設定
export HF_HOME="$PROJECT_ROOT/HuggingFace"
# export HF_HUB_OFFLINE="1" # 暫時取消離線模式，讓系統能下載預設模型
export OLLAMA_DEBUG="1"
VENV_DIR="venv"

# 1. 檢查虛擬環境
if [ ! -f "$PROJECT_ROOT/$VENV_DIR/bin/activate" ]; then
    echo "[ERROR] 找不到虛擬環境！"
    echo "[CHECK] 請確認 $PROJECT_ROOT/$VENV_DIR 是否存在。請先執行 bash install_linux.sh!"
    exit 1
fi

echo "----------------------------------------------------"
echo "[檢查點] 請確認以下路徑與指令是否正確:"
echo "PROJECT_ROOT:  \"$PROJECT_ROOT\""
echo "HF_HOME:       \"$HF_HOME\""
echo "VENV_ACTIVATE: \"$PROJECT_ROOT/$VENV_DIR/bin/activate\""
echo "----------------------------------------------------"

# 2. 啟動虛擬環境
echo "[INFO] 正在啟動虛擬環境..."
source "$PROJECT_ROOT/$VENV_DIR/bin/activate"

# 2.5 檢查 Ollama
echo "[INFO] 正在檢查 Ollama 服務狀態..."
if ! curl -s http://localhost:11434/api/tags > /dev/null; then
    echo "[INFO] 偵測到 Ollama 未啟動，由於在 Linux 環境，請另外在一支終端機執行 'ollama serve' 以啟動 Ollama 服務！"
    echo "[INFO] 等待您背景啟動 Ollama 中 (將繼續執行網頁介面)..."
    sleep 3
else
    echo "[INFO] Ollama 服務已在執行中 (Good)."
fi

# 3. 發射！
echo "[INFO] 正在開啟網頁介面..."
echo "----------------------------------------------------"

# 避免 uv 或 python 找到錯誤的路徑，我們直接用 streamlit run
streamlit run src/web_ui.py
