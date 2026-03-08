#!/bin/bash
set -e

VENV_DIR="venv"
REQUIREMENTS="requirements_clean.txt"

echo "===================================================="
echo "     AI Document Analysis Agent - 安裝精靈 (Linux)"
echo "===================================================="
echo ""

echo "[STEP 1/4] 檢查 python 套件管理器 (uv)..."
if ! command -v uv &> /dev/null; then
    echo "[ERROR] 找不到 uv！由於本專案在 Linux 優先使用 uv，請先安裝 uv。"
    echo "安裝指令: curl -LsSf https://astral.sh/uv/install.sh | sh"
    exit 1
fi
uv --version
echo ""

if [ -d "$VENV_DIR" ]; then
    echo "[INFO] 虛擬環境 \"$VENV_DIR\" 已存在，將進行更新..."
else
    echo "[STEP 2/4] 正在建立虛擬環境..."
    uv venv "$VENV_DIR"
    echo "[SUCCESS] 虛擬環境建立完成。"
fi
echo ""

# Activate environment specifically for uv pip, though uv pip will automatically pick up the local venv if present
export VIRTUAL_ENV="$PWD/$VENV_DIR"

echo "[STEP 3/4] 正在升級 (由 uv 處理，極速安裝)..."

echo "[STEP 3.5/4] 優先安裝 PyTorch (GPU 版本)..."
uv pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121

echo "[STEP 4/4] 正在安裝依賴套件 (依據 $REQUIREMENTS)..."
echo "這可能需要幾分鐘，請耐心等待..."
uv pip install -r "$REQUIREMENTS"

echo ""
echo "===================================================="
echo "     🎉 安裝成功！ (Installation Complete)"
echo "===================================================="
echo ""
echo "請執行 [bash runApp_linux.sh] 來啟動應用程式。"
echo ""
