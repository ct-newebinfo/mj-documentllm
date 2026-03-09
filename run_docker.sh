#!/bin/bash
set -e

# 將工作目錄切換到此腳本所在的資料夾
cd "$(dirname "$0")"

PROJECT_ROOT=$(pwd)

echo "===================================================="
echo "     啟動文件分析系統 (Document LLM) - Docker 模式"
echo "     專案路徑: $PROJECT_ROOT"
echo "===================================================="

# 確保快取目錄存在，避免 Docker 以 root 身分產生物限資料夾
mkdir -p "$PROJECT_ROOT/data"
mkdir -p "$PROJECT_ROOT/HuggingFace"

echo "[INFO] 正在透過 docker-compose 啟動服務..."
echo "[INFO] 將會啟動 Ollama (LLM 引擎) 與 App (Streamlit 介面) 雙容器"
echo "----------------------------------------------------"

# 啟動並放到背景執行
docker compose up --build -d

echo ""
echo "===================================================="
echo "     🎉 服務啟動中！ 請稍候幾秒鐘讓系統就緒"
echo "===================================================="
echo "如果這是第一次啟動，Docker 可能需要花幾分鐘下載與編譯映像檔。"
echo "您可以透過以下指令查看即時日誌："
echo "   docker compose logs -f"
echo ""
echo "待服務啟動完畢後，即可在瀏覽器開啟："
echo "   👉 http://localhost:8501"
echo ""
