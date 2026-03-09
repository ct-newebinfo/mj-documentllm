import os

# Page Configuration
PAGE_TITLE = "Document LLM Agent"
PAGE_ICON = "🤖"
LAYOUT = "wide"
LOG_LEVEL = "DEBUG"

# Paths
BASE_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
DATA_DIR = os.path.join(BASE_DIR, "data")
ASSETS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
CSS_PATH = os.path.join(ASSETS_DIR, "style.css")

# LLM Providers
# LLM Providers
PROVIDER_OLLAMA = "Ollama"
PROVIDER_GEMINI = "Gemini"
PROVIDER_OPENAI = "OpenAI"
PROVIDER_VLLM = "vLLM (OpenAI Compatible)"  # Future extension
PROVIDERS = [PROVIDER_OLLAMA, PROVIDER_GEMINI, PROVIDER_OPENAI, PROVIDER_VLLM]

# Default Models
# Default Models
DEFAULT_VLLM_URL = "http://localhost:8000/v1"  # Future extension
DEFAULT_CONTEXT_WINDOW = 16384
DEFAULT_OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://localhost:11434")
# DEFAULT_OLLAMA_MODEL = "hf.co/nctu6/Gemma-3-TAIDE-12b-Chat-GGUF:Q4_K_M"
# DEFAULT_OLLAMA_MODEL = "hf.co/nctu6/Llama-3.1-TAIDE-LX-8B-Chat-GGUF:Q6_K"
DEFAULT_OLLAMA_MODEL = "qwen3:8b"


# Local Graph Model Configuration
GRAPH_MODEL_ID = "MediaTek-Research/Llama-Breeze2-3B-Instruct-v0_1"
GRAPH_MODEL_DEVICE = "cuda:0"  # or "auto"

# ==========================================
# Map-Reduce 安全參數（策略 A）
# ==========================================
# 保留給模型輸出的 Token 空間
RESERVED_OUTPUT_TOKENS = 1024

# 保留給 System Prompt 與 Template 的 Token 空間
SYSTEM_PROMPT_BUFFER = 512

# Token 膨脹係數（根據模型調整）
# Llama-3.1-TAIDE: 建議從 2.0 開始測試，實測後可降至 1.8-1.9
# Gemma-3-TAIDE: 約 3-4（Tokenizer 較慢但壓縮率中等）
TOKEN_INFLATION_RATE = 1.9

# Chunk Size 安全裕度（佔可用空間的百分比）
# 初次測試建議 0.75（平衡），穩定後可提升至 0.80-0.85
CHUNK_SAFETY_MARGIN = 0.9

# ==========================================
# Graph RAG 配置（Breeze 3B 專用）
# ==========================================
# Graph 專用的 Chunk Size
# 基於 Breeze 3B Context Window 保守估計為 8K (8192 tokens)
# 計算：(8192 - 500 System - 2048 Output) * 0.5 / 2.0 ≈ 1411 chars
GRAPH_CHUNK_SIZE = 1500  # chars

# Graph 模型的最大輸出 Tokens（依據 HF 官方範例）
# 來源：https://huggingface.co/MediaTek-Research/Llama-Breeze2-3B-Instruct
GRAPH_MAX_OUTPUT_TOKENS = 2048  # HuggingFace 官方建議值

# Sliding Window 重疊區域（避免實體被切斷）
GRAPH_OVERLAP_SIZE = 200  # chars

# Global Default Provider
DEFAULT_PROVIDER = PROVIDER_OLLAMA

# Gemini Models
DEFAULT_GEMINI_MODELS = [
    "gemini-2.0-flash-exp", 
    "gemini-1.5-flash", 
    "gemini-1.5-flash-8b", 
    "gemini-1.5-pro",
    "gemini-1.0-pro"
]

# OpenAI Models
DEFAULT_OPENAI_MODELS = [
    "gpt-4o",
    "gpt-4-turbo",
    "gpt-3.5-turbo"
]

# Perplexica Settings
PERPLEXICA_URL = "http://localhost:3000"

# File Types
SUPPORTED_FILE_TYPES = ["xlsx", "xls", "pdf", "docx", "doc", "json", "csv"]

# RAG Configuration
RAG_TOP_K_SINGLE = 2   # Top-K for single document search
RAG_TOP_K_MULTI = 4    # Top-K for multi-document/project search

# Modes
MODE_CHAT = "💬 對話分析"
MODE_PREVIEW = "📋 資料預覽"
MODE_RAG = "🔍 RAG 問答"
MODE_SMART_QUERY = "💬 智慧查詢"
MODE_TRANSLATE = "🌐 文件翻譯"
MODE_SUMMARY = "📝 摘要生成"
MODE_EXTRACT = "🔍 資訊萃取"
MODE_REPORT = "📊 專業報告生成"
MODE_STATS = "📊 統計分析"
MODE_CONVERT = "🔄 格式轉換"
MODE_PROOFREAD = "✏️ 文件校對"
MODE_COMPARE = "📝 文件比對"
MODE_MERGE = "📊 Excel 彙總"
MODE_VALIDATOR = "📐 數值驗算"
MODE_REDUNDANCY = "🚫 重複辨識"
MODE_DATA_INTERPRET = "🧠 資料解讀"
MODE_CHAT_DIRECT = "🧪 純對話測試"
MODE_STATUS = "🖥️ 系統資源狀態"
MODE_HELP = "📖 使用說明"

# Mode Groups for sidebar navigation
MODE_GROUPS = {
    "📊 數據分析": [MODE_STATS, MODE_DATA_INTERPRET, MODE_PREVIEW, MODE_SMART_QUERY],
    "📄 文件處理": [MODE_CHAT, MODE_RAG, MODE_REPORT],
    "🔧 進階工具": [MODE_MERGE, MODE_VALIDATOR, MODE_REDUNDANCY, MODE_COMPARE],
    "🧪 測試工具": [MODE_CHAT_DIRECT],
    "⚙️ 系統工具": [MODE_STATUS],
}

# Flat list for compatibility
MODES = [MODE_HELP] + [m for modes in MODE_GROUPS.values() for m in modes]

