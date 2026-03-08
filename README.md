# 📄 Document LLM Analysis Agent (數據與文件深度分析助手)

這是一個專為**專業文件處理**與**結構化數據分析**設計的 AI 助手。它不只是一個聊天介面，更集成了完整的 RAG (檢索增強生成) 流程與 Text-to-Query (自然語言轉查詢) 引擎，並具備專業的三階段分析工作流。

---

## ✨ 核心功能亮點

### 1. 📋 多模態分析 (11 種專業模式)
- **對話分析、摘要生成、翻譯、資訊萃取、報表生成、風格轉換、文件校對、圖表繪製**。
- **RAG 文件問答**：針對長 PDF/Word 提供語義搜索問答。
- **智慧查詢 (Text-to-Query)**：自然語言提問自動生成 Pandas 程式碼並執行。

### 2. 🤖 三階段智慧分析工作流
- **第一階段：解讀與建議**。AI 自動分析資料欄位，提出具維度與意義的 3 個分析方案。
- **第二階段：採納與執行**。使用者採納建議或自訂提問，AI 生成程式碼執行並顯示數據/圖表。
- **第三階段：判讀與見解**。根據查詢結果，AI 提供「關鍵發現」、「深度洞察」與「行動建議」。

### 3. 🛡️ 專業級預處理
- **Excel 解除合併**：自動處理合併儲存格並填補數值，確保 LLM 讀取正確的表格結構。
- **混合型 RAG**：本地化 ChromaDB 向量資料庫，支援多語言嵌入模型。
- **極簡美學 UI**：自定義 CSS 實現現代化卡片式佈局與玻璃擬態互動。

---

## 🛠️ 技術棧 (Tech Stack)

### 後端與核心邏輯 (Backend & Core)
- **語言**：Python 3.9+
- **數據處理**：`Pandas` (核心運算), `OpenPyXL` (Excel 處理), `python-docx` (Word), `pypdf` (PDF 擷取)
- **非結構化檢索 (RAG)**：
  - `ChromaDB`：本地向量資料庫
  - `Sentence-Transformers` (模型：`intfloat/multilingual-e5-large`)：多語言語義嵌入
- **LLM 驅動**：
  - **Local**：Ollama (OpenAI 相容協議)
  - **Cloud**：Google Gemini 1.5 Pro / Flash (適合超長文本)

### 前端介面 (Frontend)
- **Web 框架**：`Streamlit`
- **樣式控制**：自定義 `CSS` (位於 `src/assets/style.css`)
- **圖表視覺化**：`Matplotlib` (AI 自動繪圖引擎)

---

## 📂 專案結構說明

- `src/web_ui.py`: 主程式進入點，包含所有 UI 組件與動態渲染邏輯。
- `src/llm.py`: LLM 服務封裝層，負責 Prompt Engineering、API 呼叫與輸出解析。
- `src/rag_service.py`: 向量搜尋引擎，處理文件切片、索引與語義檢索。
- `src/assets/style.css`: 全局自定義樣式，控制視覺層次感與現代互動效果。
- `data/`: 預設的上傳檔案儲存空間與向量資料庫存儲路徑。

---

## 🚀 快速上手 (Quick Start)

1. **安裝依賴**：
   ```bash
   pip install -r requirements.txt
   ```
2. **啟動 AI 後端**：
   - 使用 **Ollama** 啟動 Local Server 並載入 TAIDE 或 gtt-oss 模型。
   - 或設定環境變數 `GOOGLE_API_KEY` 使用 Gemini。
3. **執行 Web 介面**：
   - 方式一：雙擊 `啟動程式.command` (macOS)。
   - 方式二：終端機執行 `streamlit run src/web_ui.py`。

---

## 📈 與 Open WebUI 的差異

雖然本專案與 **Open WebUI** 同樣基於網頁提供 AI 互動，但定位與運作模式上有顯著差異：

| 特性 | 本專案 (Document LLM Analysis) | Open WebUI |
| :--- | :--- | :--- |
| **設計核心** | **專業數據工作流** (數據驅動) | **通用型聊天介面** (對話驅動) |
| **結構化分析** | 提供「建議-執行-判讀」三階段專用工作流 | 以 General Chat 為主 |
| **數據預處理** | 針對 Excel 合併儲存格、正規化資料有專屬邏輯 | 僅基礎文件解析 |
| **UI 風格** | 針對數據展示優化的卡片式極簡現代風 | 類 ChatGPT 左右側欄配置 |
| **運作模式** | 專注於任務導向的模型調用 (譯/摘要/查) | 全面的使用者與模型管理系統 |

**總結來說**：Open WebUI 是模型的大管家，而本專案是您在處理數據與報告時的「專門分析員」。
