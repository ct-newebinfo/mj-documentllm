import os
from datetime import datetime
import re
import google.generativeai as genai
import requests
import pandas as pd
import openpyxl
from pypdf import PdfReader
from docx import Document
from src.utils import logging, config
from src.utils.excel_processor import smart_read_excel

logger = logging.logger


class LLMService:
    # 商業生命週期策略工具知識庫
    STRATEGY_TOOLKIT = {
        "🌱 創業/導入期": {
            "核心目標": "存活、驗證商業模式、尋找產品市場契合度 (PMF)",
            "主要挑戰": "資源有限、市場認知度低、高度不確定性",
            "關鍵工具": ["精實畫布 (Lean Canvas)", "早期優勢分析 (Early Advantage)", "市場吸引力評估"]
        },
        "🚀 成長期": {
            "核心目標": "有效擴張規模、爭奪市場份額、建立品牌與競爭護城河",
            "主要挑戰": "管理擴張複雜性、應對激烈競爭、保持高速成長",
            "關鍵工具": ["Ansoff 矩陣 (市場開發/滲透)", "波特五力分析 (五力分析)", "BCG 矩陣", "成本優勢與定價策略"]
        },
        "🌳 成熟期": {
            "核心目標": "維持利潤與市佔率、提升效率、尋找新成長動能",
            "主要挑戰": "應對激烈競爭、管理客戶關係、克服組織僵化",
            "關鍵工具": ["競爭強度監控", "波特基本競爭策略 (成本領導/差異化/集中化)", "核心資源持續性評估", "金牛事業管理"]
        },
        "🍂 衰退/轉型期": {
            "核心目標": "優雅退出或尋找「第二曲線」實現轉型",
            "主要挑戰": "決策退出 vs. 轉型、重新配置資源、管理變革阻力",
            "關鍵工具": ["退出與轉型評估", "狗事業管理", "產品/市場組合重組", "資源盤點與新資源規劃"]
        }
    }

    def __init__(self):
        # 初始化 Google Gemini (備用或處理超長文本)
        self.env_api_key = os.getenv("GOOGLE_API_KEY")
        if self.env_api_key:
            try:
                genai.configure(api_key=self.env_api_key)
            except Exception as e:
                print(f"Gemini Init Warning: {e}")

    # === 新增這段 Warmup 方法 ===
    def is_model_loaded(self, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        Check if the specific model is currently loaded in Ollama.
        """
        try:
            ps_url = local_url
            if "api/chat" in ps_url:
                ps_url = ps_url.replace("/api/chat", "/api/ps")
            elif not ps_url.endswith("/api/ps"):
                ps_url = ps_url.rstrip("/") + "/api/ps"
            
            response = requests.get(ps_url, timeout=3)
            if response.status_code == 200:
                data = response.json()
                for model in data.get('models', []):
                    # Check partial match as tags might vary slightly
                    if model_name in model.get('name', ''):
                        logger.debug(f"🔍 Model {model_name} is already loaded in VRAM (Size: {model.get('size_vram', 0)/1024**3:.2f} GB).")
                        return True
            return False
        except Exception:
            return False

    def warmup(self, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        強制預熱：在系統啟動時發送一個空請求，強迫 Ollama 鎖定 VRAM。
        若模型已載入，則跳過。
        """
        logger.info(f"🔥 Starting LLM Warmup for {model_name}...")
        
        # [Startup Optimization] Check if already loaded
        if self.is_model_loaded(model_name, local_url):
            logger.info(f"⚡ Model {model_name} is already hot. Skipping warmup request.")
            return True

        try:
            # 取得全域 Default Context Window
            # 重要：這個值必須跟實際 request 的 num_ctx 一致，否則 Ollama 會因為參數不同而重新載入模型
            warmup_ctx = config.DEFAULT_CONTEXT_WINDOW 
            
            # 故意設一個極長的 keep_alive (-1 代表無限期)，並強制 num_gpu=-1
            # 傳送一個極短的 "hi" 讓模型載入
            payload = {
                "model": model_name,
                "messages": [{"role": "user", "content": "hi"}],
                "stream": False,
                "keep_alive": -1, 
                "options": {
                    "num_gpu": -1, 
                    "num_ctx": warmup_ctx 
                }
            }
            
            chat_url = local_url
            if not chat_url.endswith("/api/chat"): 
                chat_url = chat_url.rstrip("/") + "/api/chat"
            
            # 發送請求 (Timeout 設長一點，因為第一次載入要搬 8GB 資料甚至更多)
            requests.post(chat_url, json=payload, timeout=120)
            logger.info(f"✅ LLM Warmup Complete: Model locked in VRAM with context {warmup_ctx}.")
            return True
        except Exception as e:
            logger.error(f"❌ LLM Warmup Failed: {e}")
            return False
            
    # ==========================================
    # 核心功能 1: Excel 預處理 (移植自你的 JS 邏輯)
    # ==========================================
    def _preprocess_excel_with_unmerge(self, file_path):
        """
        模擬 JS 的 unmergeAndFill 邏輯：
        1. 識別合併儲存格
        2. 將左上角的值填滿整個合併範圍
        3. 解除合併
        4. 處理重複欄位名稱
        """
        try:
            wb = openpyxl.load_workbook(file_path, data_only=True)
            all_sheets_text = ""

            for sheet_name in wb.sheetnames:
                # Use our smart reader for each sheet
                df = smart_read_excel(file_path, header_rows=1, sheet_name=sheet_name, unmerge=True)
                
                # 3. 轉為 Markdown 文字
                if not df.empty:
                    all_sheets_text += f"\n\n=== 工作表: {sheet_name} ===\n"
                    all_sheets_text += df.to_markdown(index=False)
            
            return all_sheets_text

        except Exception as e:
            return f"Excel 處理失敗: {str(e)}"

    def _handle_duplicate_columns(self, columns):
        """處理 DataFrame 的重複欄位名稱"""
        new_columns = []
        seen = {}
        for col in columns:
            col_str = str(col).strip() if col is not None else f"Column"
            if col_str in seen:
                seen[col_str] += 1
                new_columns.append(f"{col_str}_{seen[col_str]}")
            else:
                seen[col_str] = 1
                new_columns.append(col_str)
        return new_columns

    # ==========================================
    # 核心功能 2: PDF 與 Word 讀取 (包含資料清洗)
    # ==========================================
    @staticmethod
    def _clean_text(text):
        """清洗文件中的雜訊與破碎格式（針對 PDF 表格與 Token 膨脹優化）"""
        if not text: return ""

        # 0. 【AI 顧問建議】移除不可見控制字元 (極重要！)
        text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)

        # 1. 【AI 顧問建議】移除目錄頁的連續點點 (更激進的策略)
        text = re.sub(r'\.{2,}', ' ', text)

        # 2. 將連續的換行符號壓縮成一個
        text = re.sub(r'\n+', '\n', text)
        
        # 3. 壓縮水平空白 (Tab, Space, Full-width space) 為單一空格
        text = re.sub(r'[ \t\u3000]+', ' ', text)

        # 4. 【針對表格】移除不必要的連續引號或分隔符號
        text = re.sub(r'["\',]{2,}', ' ', text)

        # 5. 【AI 顧問建議】移除中文字之間的無意義空白
        text = re.sub(r'(?<=[\u4e00-\u9fff])\s+(?=[\u4e00-\u9fff])', '', text)

        # 6. 【修復破碎中文】將被換行切斷的中文接回來
        text = re.sub(r'(?<=[\u4e00-\u9fff])\n(?=[\u4e00-\u9fff])', '', text)
        
        # 7. 【修復中文-英文換行】(例如: "世界的\nMVP" -> "世界的 MVP")
        text = re.sub(r'(?<=[\u4e00-\u9fff])\n(?=[a-zA-Z0-9])', ' ', text)

        return text.strip()

    @staticmethod
    def extract_text_from_pdf(file_path, start_page=1, end_page=None):
        try:
            reader = PdfReader(file_path)
            total_pages = len(reader.pages)
            
            # Handle default and bound checks
            if start_page < 1: start_page = 1
            if end_page is None or end_page > total_pages: end_page = total_pages
            if start_page > end_page: start_page = end_page

            text = f"=== PDF Page Range: {start_page} to {end_page} (Total: {total_pages}) ===\n"
            
            # pypdf pages are 0-indexed
            for i in range(start_page - 1, end_page):
                page = reader.pages[i]
                raw_text = page.extract_text()
                clean_text = LLMService._clean_text(raw_text)
                if clean_text:
                    text += f"[Page {i+1}]\n{clean_text}\n"
            return text
        except Exception as e: return f"PDF Error: {str(e)}"
    
    @staticmethod
    def extract_text_from_pdf_with_progress(file_path, max_pages=None, progress_callback=None):
        """
        帶進度顯示的 PDF 讀取（支援採樣模式）
        
        Args:
            file_path: PDF 檔案路徑
            max_pages: 最大讀取頁數（None=全部）
            progress_callback: 進度回呼函數 progress_callback(current, total, message)
        """
        try:
            reader = PdfReader(file_path)
            total_pages = len(reader.pages)
            read_pages = min(total_pages, max_pages) if max_pages else total_pages
            
            text = f"=== PDF 讀取資訊：共 {total_pages} 頁，讀取前 {read_pages} 頁 ===\n"
            
            for i in range(read_pages):
                page = reader.pages[i]
                raw_text = page.extract_text()
                clean_text = LLMService._clean_text(raw_text)
                
                if clean_text:
                    text += f"[Page {i+1}]\n{clean_text}\n"
                
                # 每讀一頁更新一次進度
                if progress_callback:
                    progress_callback(i + 1, read_pages, f"讀取第 {i+1}/{read_pages} 頁")
            
            # 添加採樣提示
            if max_pages and total_pages > max_pages:
                text += f"\n\n[PDF 已採樣：原始 {total_pages} 頁，讀取前 {read_pages} 頁]\n"
            
            return text
        except Exception as e:
            return f"PDF Error: {str(e)}"

    @staticmethod
    def extract_text_from_word(file_path):
        try:
            doc = Document(file_path)
            text = "\n".join([para.text for para in doc.paragraphs if para.text.strip()])
            # 額外讀取 Word 表格內容
            for table in doc.tables:
                for row in table.rows:
                    row_text = " | ".join([cell.text.strip().replace('\n', ' ') for cell in row.cells])
                    text += f"\n| {row_text} |"
            return text
        except Exception as e: return f"Word Error: {str(e)}"
    
    @staticmethod
    def extract_text_from_word_with_progress(file_path, max_paragraphs=None, max_tables=None, progress_callback=None):
        """
        帶進度顯示的 Word 讀取（支援採樣模式）
        
        Args:
            file_path: Word 檔案路徑
            max_paragraphs: 最大讀取段落數（None=全部）
            max_tables: 最大讀取表格數（None=全部）
            progress_callback: 進度回呼函數 progress_callback(current, total, message)
        """
        try:
            doc = Document(file_path)
            total_paras = len(doc.paragraphs)
            total_tables = len(doc.tables)
            
            # 決定實際讀取數量
            read_paras = min(total_paras, max_paragraphs) if max_paragraphs else total_paras
            read_tables = min(total_tables, max_tables) if max_tables else total_tables
            
            text_parts = []
            
            # 讀取段落
            for i, para in enumerate(doc.paragraphs[:read_paras]):
                if para.text.strip():
                    text_parts.append(para.text)
                
                # 每 100 個段落更新一次進度
                if progress_callback and (i + 1) % 100 == 0:
                    progress_callback(i + 1, read_paras, f"讀取段落 {i+1}/{read_paras}")
            
            if progress_callback:
                progress_callback(read_paras, read_paras, f"完成段落讀取")
            
            text = "\n".join(text_parts)
            
            # 讀取表格
            if read_tables > 0:
                for i, table in enumerate(doc.tables[:read_tables]):
                    # 限制表格大小：最多 100 列
                    max_rows = min(len(table.rows), 100)
                    for row in table.rows[:max_rows]:
                        row_text = " | ".join([cell.text.strip().replace('\n', ' ') for cell in row.cells])
                        text += f"\n| {row_text} |"
                    
                    if len(table.rows) > 100:
                        text += f"\n[...表格已截斷，原始 {len(table.rows)} 列，僅顯示前 100 列...]\n"
                    
                    if progress_callback:
                        progress_callback(i + 1, read_tables, f"讀取表格 {i+1}/{read_tables}")
            
            # 添加截斷提示
            if max_paragraphs and total_paras > max_paragraphs:
                text += f"\n\n[文件已採樣：原始 {total_paras} 段落，讀取 {read_paras} 段落]\n"
            if max_tables and total_tables > max_tables:
                text += f"[表格已採樣：原始 {total_tables} 個表格，讀取 {read_tables} 個表格]\n"
            
            return text
        except Exception as e:
            return f"Word Error: {str(e)}"

    # ==========================================
    # 輔助方法: 讀取文件內容
    # ==========================================
    def _read_file_content(self, file_path: str) -> str:
        """
        讀取各種格式文件的內容

        Args:
            file_path: 文件路徑

        Returns:
            str: 文件內容文字
        """
        ext = os.path.splitext(file_path)[1].lower()
        try:
            if ext in ['.xlsx', '.xls']:
                return self._preprocess_excel_with_unmerge(file_path)
            elif ext == '.pdf':
                return self.extract_text_from_pdf(file_path)
            elif ext in ['.docx', '.doc']:
                return self.extract_text_from_word(file_path)
            elif ext == '.json':
                import json
                with open(file_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    return json.dumps(data, ensure_ascii=False, indent=2)
            elif ext in ['.txt', '.csv', '.md']:
                with open(file_path, 'r', encoding='utf-8') as f:
                    return f.read()
            else:
                return f"[不支援的檔案格式: {ext}]"
        except Exception as e:
            return f"[讀取檔案錯誤: {str(e)}]"

    # ==========================================
    # 核心功能: 策略檢查與安全與閾值計算
    # ==========================================
    def _calculate_safe_limit(self, context_window):
        """
        計算安全 Token 閾值（Map-Reduce 觸發點）
        
        ⚠️ 重要：此方法的邏輯必須與 _execute_map_reduce 的 Chunk Size 計算完全一致
        """
        # 使用與 _execute_map_reduce 完全相同的計算邏輯
        # Step 1: 計算可用於輸入的剩餘 Token 空間
        available_tokens = context_window - config.RESERVED_OUTPUT_TOKENS - config.SYSTEM_PROMPT_BUFFER
        
        # Step 2: 加上安全裕度
        safe_input_tokens = int(available_tokens * config.CHUNK_SAFETY_MARGIN)
        
        # Step 3: 換算回字元數
        safe_chars = int(max(1000, safe_input_tokens / config.TOKEN_INFLATION_RATE))
        
        # 計算佔用比例與安全緩衝
        total_planned_usage = safe_input_tokens + config.RESERVED_OUTPUT_TOKENS + config.SYSTEM_PROMPT_BUFFER
        utilization_rate = (total_planned_usage / context_window) * 100
        safety_buffer_tokens = available_tokens - safe_input_tokens

        # Debug Log: 記錄完整計算過程
        logger.debug(
            f"🔧 Safe Limit Calc | "
            f"Ctx: {context_window} | "
            f"SafeIn: {safe_input_tokens} (Use: {utilization_rate:.1f}%) | "
            f"Buffer: {safety_buffer_tokens} toks | "
            f"Chars: {safe_chars} (Rate: {config.TOKEN_INFLATION_RATE})"
        )
        
        return safe_chars

    def check_content_strategy(self, content, context_window=config.DEFAULT_CONTEXT_WINDOW):
        """檢查內容是否需要 Map-Reduce"""
        safe_limit = self._calculate_safe_limit(context_window)
        if len(content) > safe_limit:
            return "map_reduce", safe_limit
        return "one_pass", safe_limit

    def _split_text_into_chunks(self, text, chunk_size_chars):
        """將文字分割為區塊"""
        return [text[i:i+chunk_size_chars] for i in range(0, len(text), chunk_size_chars)]

    # ==========================================
    # 統一入口: 檔案分析
    # ==========================================
    def analyze_file(self, file_path, user_instruction, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, start_page=1, end_page=None, **kwargs):
        
        # 1. 判斷副檔名並讀取內容
        ext = os.path.splitext(file_path)[1].lower()
        if ext in ['.xlsx', '.xls']:
            content = self._preprocess_excel_with_unmerge(file_path)
        elif ext == '.pdf':
            content = self.extract_text_from_pdf(file_path, start_page, end_page)
        elif ext in ['.docx', '.doc']:
            content = self.extract_text_from_word(file_path)
        elif ext == '.json':
            import json
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                content = json.dumps(data, ensure_ascii=False, indent=2)
        elif ext in ['.txt', '.csv', '.md']:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
        else:
            return "❌ 不支援的檔案格式"

        # 2. 直接委派給 analyze_text 進行處理
        return self.analyze_text(content, user_instruction, provider, model_name, local_url, **kwargs)

    # ==========================================
    # 核心功能 3: 純文字分析 (支援 Map-Reduce)
    # ==========================================
    def analyze_text(self, text_content, user_instruction, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """可以直接接受文字或檔案內容進行分析，自動判斷是否使用 Map-Reduce"""
        
        # 1. 取得上下文設定
        context_window = kwargs.get("context_window", config.DEFAULT_CONTEXT_WINDOW)
        
        # 2. 判斷策略
        strategy, safe_limit = self.check_content_strategy(text_content, context_window)
        
        # ---------------------------------------------------------
        # Case A: One-Pass Strategy (安全範圍內)
        # ---------------------------------------------------------
        if strategy == "one_pass":
            # 即使在安全範圍內，仍做一個最後的防護截斷
            # 使用較寬鬆的限制：保留少量 Buffer 後，將剩餘 Tokens 全部用於輸入
            reserved_buffer = config.RESERVED_OUTPUT_TOKENS  # 僅保留輸出空間
            available_tokens = context_window - reserved_buffer
            
            # 轉換為字元數：Token / TOKEN_INFLATION_RATE = Chars
            absolute_max = int(available_tokens / config.TOKEN_INFLATION_RATE)
            
            content = text_content
            if len(content) > absolute_max:
                 logger.warning(f"One-Pass Truncation: {len(content)} -> {absolute_max}")
                 content = content[:absolute_max] + "...(部分截斷)..."
            
            system_prompt = "你是一位精通財務報表與數據分析的資深研究員。請根據提供的內容，精確回答使用者的問題。輸出請使用 Markdown 格式。"
            user_prompt = f"""
            【使用者指令】：{user_instruction}

            以下是內容：
            === 內容開始 ===
            {content}
            === 內容結束 ===
            
            請依據上述內容進行分析。如果數據呈現表格形式，請嘗試理解欄位之間的關係。
            """
            return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

        # ---------------------------------------------------------
        # Case B: Map-Reduce Strategy (內容過長)
        # ---------------------------------------------------------
        else:
            logger.info(f"🚀 Triggering Map-Reduce: Content Length {len(text_content)} > Limit {safe_limit}")
            # Ensure context_window is not in kwargs to avoid multiple values error
            if 'context_window' in kwargs:
                del kwargs['context_window']
            
            # 定義心跳回呼函數（僅在非 Streamlit 環境使用）
            def console_heartbeat(msg):
                print(msg, end='', flush=True)
            
            return self._execute_map_reduce(
                text_content, user_instruction, context_window, 
                provider, model_name, local_url, 
                progress_callback=console_heartbeat,  # 傳遞 Callback
                **kwargs
            )

    def _execute_map_reduce(self, content, user_instruction, context_window, provider, model_name, local_url, progress_callback=None, **kwargs):
        """
        執行 Map-Reduce 邏輯
        
        Args:
            progress_callback: Optional[Callable[[str], None]] - 進度回呼函數
                當接收到串流 token 時呼叫，例如：lambda token: print('.', end='', flush=True)
        """
        
        # 策略 A: 動態安全計算邏輯
        # Step 1: 計算可用於輸入的剩餘 Token 空間
        available_tokens = context_window - config.RESERVED_OUTPUT_TOKENS - config.SYSTEM_PROMPT_BUFFER
        
        # Step 2: 加上安全裕度 (90%)
        safe_input_tokens = int(available_tokens * config.CHUNK_SAFETY_MARGIN)
        
        # Step 3: 換算回字元數 (Chars)，除以膨脹係數
        # 使用 max 確保至少有 1000 chars，避免 context 太小時變成負數或過小
        dynamic_chunk_size = int(max(1000, safe_input_tokens / config.TOKEN_INFLATION_RATE))
        
        logger.info(f"📐 Dynamic Chunk Calculation | Context: {context_window} | Available: {available_tokens} tokens | Safe: {safe_input_tokens} tokens | Chunk: {dynamic_chunk_size} chars")
        
        chunks = self._split_text_into_chunks(content, dynamic_chunk_size)
        total_chunks = len(chunks)
        logger.info(f"Map-Reduce: Split into {total_chunks} chunks (Size: {dynamic_chunk_size} chars)")
        
        summaries = []
        
        # 2. Map Phase: 摘要每個區塊
        for i, chunk in enumerate(chunks):
            logger.info(f"📝 Map Phase {i+1}/{total_chunks} | Chunk Size: {len(chunk)} chars")
            
            map_system_prompt = "你是一個負責閱讀並摘要長文件的助手。"
            map_user_prompt = f"""請針對用以下文件片段，提取與「{user_instruction}」相關的重點資訊。
            如果片段中沒有相關資訊，請簡要描述該片段的主題。
            
            === 片段 {i+1}/{total_chunks} ===
            {chunk}
            === 結束 ===
            
            請輸出重點摘要："""
            
            # 策略 B: 強制啟用 Stream Mode
            chunk_kwargs = kwargs.copy()
            chunk_kwargs['max_tokens'] = config.RESERVED_OUTPUT_TOKENS  # Map 摘要輸出限制
            chunk_kwargs['stream'] = True  # 強制串流
            chunk_kwargs['context_window'] = context_window
            
            summary_stream = self._call_provider(provider, model_name, local_url, self.env_api_key, map_system_prompt, map_user_prompt, **chunk_kwargs)
            
            # 處理串流回應並呼叫心跳回呼
            if hasattr(summary_stream, '__iter__') and not isinstance(summary_stream, str):
                # 若有 callback，先印出 Chunk 標記
                if progress_callback:
                    timestamp = datetime.now().strftime("%H:%M:%S")
                    progress_callback(f"\n[{timestamp}] [Chunk {i+1}/{total_chunks}] ")
                
                summary_parts = []
                for token in summary_stream:
                    summary_parts.append(token)
                    if progress_callback:
                        progress_callback('.')  # 心跳
                
                summary = ''.join(summary_parts)
                
                if progress_callback:
                    progress_callback(" ✓")  # 完成標記
            else:
                summary = summary_stream
            
            summaries.append(f"--- 片段 {i+1} 摘要 ---\n{summary}")
            
        # 3. Reduce Phase: 整合摘要並回答
        combined_summaries = "\n\n".join(summaries)
        
        reduce_system_prompt = "你是一位資深研究員。請根據這些文件摘要，綜合回答使用者的問題。"
        reduce_user_prompt = f"""
        【使用者指令】：{user_instruction}
        
        由於文件過長，系統已將其分段並摘要。以下是各段落的重點摘要整理：
        
        === 綜合摘要開始 ===
        {combined_summaries}
        === 綜合摘要結束 ===
        
        請依據上述摘要內容，整合並回答使用者指令。確保邏輯連貫且資訊完整。
        """
        
        logger.info("Map-Reduce: Executing Final Reduce Step...")
        # 確保 Reduce 階段也有正確的 context_window
        kwargs['context_window'] = context_window
        return self._call_provider(provider, model_name, local_url, self.env_api_key, reduce_system_prompt, reduce_user_prompt, **kwargs)

    # ==========================================
    # 功能模式 1: 文件翻譯
    # ==========================================
    def translate_text(self, content, direction, style="標準（直譯）", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """翻譯文件內容"""
        direction_map = {
            "中文 → 英文": ("繁體中文", "English"),
            "英文 → 中文": ("English", "繁體中文"),
            "中文 → 日文": ("繁體中文", "日本語"),
            "日文 → 中文": ("日本語", "繁體中文"),
            "中文 → 韓文": ("繁體中文", "한국어"),
            "韓文 → 中文": ("한국어", "繁體中文"),
            "中文 → 法文": ("繁體中文", "Français"),
            "法文 → 中文": ("Français", "繁體中文"),
            "中文 → 德文": ("繁體中文", "Deutsch"),
            "德文 → 中文": ("Deutsch", "繁體中文"),
            "中文 → 西班牙文": ("繁體中文", "Español"),
            "西班牙文 → 中文": ("Español", "繁體中文"),
        }
        source_lang, target_lang = direction_map.get(direction, ("繁體中文", "English"))
        
        # 風格指引
        style_instructions = {
            "標準（直譯）": "使用標準翻譯，忠實於原文意思",
            "正式（商業/官方）": "使用正式、專業的語氣，適合商業文件和官方文書",
            "口語（日常對話）": "使用輕鬆自然的口語表達，適合日常對話",
            "學術（論文/技術）": "使用學術語言，精確使用專業術語，適合論文和技術文件",
            "簡化（易讀）": "使用簡單易懂的詞彙，適合一般大眾閱讀",
            "創意（文學/行銷）": "使用富有創意和情感的表達，適合文學作品和行銷文案"
        }
        style_guide = style_instructions.get(style, "使用標準翻譯，忠實於原文意思")
        
        system_prompt = f"""你是專業翻譯員，精通{source_lang}和{target_lang}。

重要規則：
- 禁止輸出 <think> 或任何思考過程
- 禁止重複相同的句子或段落
- 直接輸出翻譯結果，不要加入任何解釋
- 翻譯風格：{style_guide}"""

        user_prompt = f"""請將以下{source_lang}內容翻譯成{target_lang}。

翻譯風格：{style}

規則：
1. 直接輸出翻譯結果
2. 不要輸出思考過程或 <think> 標籤
3. 不要重複相同的句子
4. 專業術語需準確翻譯

=== 原文 ===
{content}
=== 結束 ===

翻譯結果："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 2: 摘要生成
    # ==========================================
    def summarize_text(self, content, length="中等", output_format="段落", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """生成文件摘要"""
        length_guide = {
            "簡短": "約 100-150 字的精簡摘要",
            "中等": "約 300-500 字的完整摘要",
            "詳細": "約 800-1000 字的詳盡摘要"
        }
        format_guide = {
            "段落": "使用完整段落形式撰寫",
            "條列群組": "使用條列式重點整理，並按主題或章節進行初步分類分組"
        }
        
        system_prompt = "你是專業的文件摘要專家，擅長提煉文件核心重點。請使用繁體中文輸出。"
        user_prompt = f"""請為以下文件生成摘要。

摘要要求：
- 長度：{length_guide.get(length, length_guide['中等'])}
- 格式：{format_guide.get(output_format, format_guide['段落'])}
- 抓取文件核心重點
- 保留關鍵數據與結論

=== 文件開始 ===
{content}
=== 文件結束 ===

請輸出摘要："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 3: 資訊萃取
    # ==========================================
    def extract_info(self, content, categories, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """從文件中萃取指定資訊"""
        category_desc = {
            "日期": "所有日期、時間、期間",
            "人名": "所有人物姓名",
            "地點": "所有地址、地點、地區名稱",
            "金額": "所有金額、價格、費用",
            "電話": "所有電話號碼、傳真號碼",
            "Email": "所有電子郵件地址",
            "公司": "所有公司名稱、組織名稱",
            "網址": "所有網站網址"
        }
        
        selected_desc = []
        for cat in categories:
            if cat in category_desc:
                selected_desc.append(f"- {cat}: {category_desc[cat]}")
        
        categories_text = "\n".join(selected_desc) if selected_desc else "- 所有重要資訊"
        
        system_prompt = "你是專業的資訊萃取專家，擅長從文件中精準提取結構化資訊。請使用繁體中文輸出。"
        user_prompt = f"""請從以下文件中萃取指定資訊。

萃取類別：
{categories_text}

輸出格式：使用 Markdown 表格或條列式整理，每個類別分開列出。

=== 文件開始 ===
{content}
=== 文件結束 ===

請輸出萃取結果："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 4: 報表生成
    # ==========================================
    def generate_report(self, content, report_type="分析報告", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """根據內容生成結構化報表"""
        report_guide = {
            "分析報告": "完整的分析報告，包含摘要、主要發現、數據分析、結論與建議",
            "比較表格": "將內容整理為比較表格，突出不同項目之間的差異與相似之處",
            "統計摘要": "統計性摘要，包含關鍵數據、趨勢分析、統計指標"
        }
        
        system_prompt = "你是專業的報表分析師，擅長將資料整理成專業報表。請使用繁體中文輸出，並善用 Markdown 格式。"
        user_prompt = f"""請根據以下內容生成{report_type}。

報表要求：
- 類型：{report_guide.get(report_type, report_guide['分析報告'])}
- 使用專業的報表格式
- 包含標題、摘要、正文
- 如有數據請製作表格
- 使用 Markdown 格式輸出
- **核心要求**: 必須包含一個章節「🔍 延伸分析建議與資料需求」，說明若要更深入分析（如因果推論、長期趨勢預測），還需要搜集哪些額外資料。

=== 文件開始 ===
{content}
=== 文件結束 ===

請輸出報表："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 5: 格式轉換
    # ==========================================
    def convert_style(self, content, target_style="正式", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """將內容改寫為指定風格"""
        style_guide = {
            "正式專業": "正式、專業的商業文書風格，用詞精準、語氣莊重",
            "輕鬆口語": "口語化、親和的溝通風格，易於理解、自然流暢",
            "學術嚴謹": "學術論文風格，嚴謹、客觀、使用專業術語",
            "簡單易懂": "簡單化版本，去除冗詞贅字，使用大眾化詞彙",
            "創意行銷": "富有創意、吸引力與感染力的行銷風格",
            "新聞報導": "客觀、精煉、具時效性的新聞報導風格"
        }
        
        system_prompt = "你是專業的文字編輯，擅長調整文章風格與用詞。請使用繁體中文輸出。"
        user_prompt = f"""請將以下內容改寫為「{target_style}」風格。

風格要求：{style_guide.get(target_style, style_guide['正式'])}

注意事項：
- 保持原意不變
- 調整用詞與句式
- 維持內容完整性

=== 原文開始 ===
{content}
=== 原文結束 ===

請輸出改寫後的內容："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 6: 文件校對
    # ==========================================
    def proofread_text(self, content, strictness="標準", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """檢查文件中的錯誤"""
        strictness_guide = {
            "寬鬆": "僅檢查明顯的錯別字和字串重複，保持原意風格",
            "標準": "檢查錯別字、基本文法錯誤、標點符號以及基本的語意流暢度",
            "嚴謹": "進行深度校對。除了基礎錯誤，還會檢查語境一致性、專業用語規範、修辭優化以及段落邏輯建議"
        }
        
        system_prompt = f"你是專業的文字校對編輯。校對嚴謹度設定：{strictness_guide.get(strictness, '標準')}。請使用繁體中文輸出。"
        user_prompt = f"""請檢查以下文件中的問題。

【校對嚴謹度】：{strictness}
【校對要求】：{strictness_guide.get(strictness, '檢查錯別字、基本文法、標點符號')}

請依以下格式輸出：
1. **🔍 發現的問題**：列出所有發現的問題，標明位置
2. **💡 修正建議**：針對每個問題提供修正建議
3. **✅ 修正後版本**：提供完整的修正後版本

=== 文件開始 ===
{content}
=== 文件結束 ===

請輸出校對結果："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 7: 圖表繪製
    # ==========================================
    def generate_chart(self, content=None, chart_type="自動選擇", provider=config.DEFAULT_PROVIDER, 
                       model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, 
                       columns_info=None, sample_data=None, **kwargs):
        """根據數據生成圖表程式碼"""
        chart_guide = {
            "自動選擇": "根據數據特性自動選擇最適合的圖表類型",
            "長條圖": "適合比較不同類別的數值大小 (Bar Chart)",
            "折線圖": "適合顯示時間序列 or 趨勢變化 (Line Chart)",
            "圓餅圖": "適合顯示各部分佔整體的比例 (Pie Chart)",
            "散點圖": "適合顯示兩個變數之間的關係 (Scatter Plot)",
            "熱力圖": "適合顯示矩陣數據的強度分布 (Heatmap)",
            "面積圖": "適合顯示累積趨勢或佔比變化 (Area Chart)",
            "雷達圖": "適合比較多維度變數的表現 (Radar Chart)",
            "漏斗圖": "適合顯示流程轉化率 (Funnel Chart)",
            "儀表板圖": "適合顯示單一核心指標達成率 (Gauge Chart)",
            "矩陣樹圖 (Treemap)": "適合展示多層次比例結構，如 縣市 > 福利狀態 > 性別",
            "桑基圖 (Sankey Diagram)": "適合展現人數或資源流向和分配權重"
        }
        
        system_prompt = """你是專業的數據視覺化專家。請根據提供的數據生成 Python 圖表程式碼。

【程式碼規範 - 必須遵守】
1. 程式碼必須以 ```python 開頭，以 ``` 結尾
2. 變數名稱使用底線連接（如 `total_male`），禁止空格
3. `np`, `pd`, `plt` 已經預先 import，直接使用即可
4. 如果是「雷達圖」、「漏斗圖」、「桑基圖」、「矩陣樹圖」等複雜圖表，**強烈建議使用 `plotly.express` (as px) 或 `plotly.graph_objects` (as go)**。
5. 請生成簡單、直接的程式碼，避免複雜的嵌套迴圈
6. 使用 df.groupby() 時，遍歷方式為 `for name, group in df.groupby('col'):` (name 是單一值)

【圖表生成模板 - Matplotlib】
```python
# 簡單長條圖範例
fig, ax = plt.subplots(figsize=(12, 6))
plt.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'Microsoft JhengHei', 'SimHei']
plt.rcParams['axes.unicode_minus'] = False

# 取得數據
data = df.groupby('類別欄位')['數值欄位'].sum()
colors = plt.cm.tab20(range(len(data)))

# 繪製
bars = ax.bar(data.index, data.values, color=colors)
ax.set_title('標題')
ax.set_xlabel('X軸')
ax.set_ylabel('Y軸')
plt.xticks(rotation=45, ha='right')
plt.tight_layout()
```

【圖表生成模板 - Plotly (互動式)】
```python
# 雷達圖範例
fig = px.line_polar(df, r='數值', theta='類別', line_close=True)
fig.update_layout(title='標題')
# Plotly 注意：Streamlit 中會使用 st.plotly_chart(fig)
```

【數據維度判斷】
- 時間欄位（年度/年/月）：放 X 軸展示趨勢，用折線圖/面積圖
- 地區欄位（縣市/區）：放 X 軸做分類，用長條圖/地圖
- 數值欄位（人數/金額）：放 Y 軸
- 多維度能力評估：適合雷達圖"""
        
        # 決定資料來源的提示策略
        if columns_info and sample_data:
            # DataFrame 模式：告訴 AI 資料已經在 df 裡
            data_instruction = f"""
【資料狀態】：資料已經預先載入到一個名為 `df` 的 pandas DataFrame 中。
【欄位資訊】：
{columns_info}

【資料範例（前 3 筆）】：
{sample_data}

請直接撰寫利用 `df` 進行繪圖的程式碼，不要在程式碼中重新定義或硬編碼數據。

【分析提示】：
- 先判斷哪些是「時間維度」（年度/年/月）、哪些是「類別維度」（縣市/區域）、哪些是「數值欄位」（人數/金額）
- 時間維度應放在 X 軸展示趨勢，不要與數值堆疊
- 若要比較不同類別，使用分組長條圖 (grouped bar) 而非堆疊圖
"""
        else:
            # 傳統模式：提供原始文字內容
            data_instruction = f"""
【資料內容】：
=== 數據開始 ===
{content}
=== 數據結束 ===

請將上述數據轉換為程式碼中的變數（如 list 或 dict），然後進行繪圖。
"""

        user_prompt = f"""請根據以下數據生成圖表。

圖表類型建議：{chart_guide.get(chart_type, chart_guide['自動選擇'])}

{data_instruction}

要求：
1. 優先使用 Matplotlib 繪製基礎圖表 (Bar, Line, Pie, Scatter)。
2. 若需要互動性或繪製雷達圖、漏斗圖、桑基圖，則使用 Plotly (`import plotly.express as px` or `import plotly.graph_objects as go`)。
3. 若使用 Matplotlib：
    - 將結果存入變數 `fig` (例如 `fig, ax = plt.subplots(figsize=(12, 6))`)
    - 設定中文字體：plt.rcParams['font.sans-serif'] = ['Arial Unicode MS', 'Microsoft JhengHei', 'SimHei']
    - 設定負號正常顯示：plt.rcParams['axes.unicode_minus'] = False
    - 使用專業且足夠數量的配色（若組數多於 5 組，務必使用 plt.cm.tab20 或定義足夠長的 colors 列表）
    - 最後呼叫 plt.tight_layout()
    - 不要呼叫 plt.show()
4. 若使用 Plotly：
    - 將結果存入變數 `fig`
    - 設定標題與版面
    - 不要呼叫 fig.show()

請輸出完整的 Python 程式碼："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 8: RAG 問答
    # ==========================================
    def rag_answer(self, query, context, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """根據 RAG 檢索的上下文回答問題"""
        system_prompt = """你是一位專業的文件分析專家。請根據提供的相關文件段落，精準回答使用者的問題。
如果提供的段落中沒有足夠的資訊來回答問題，請誠實說明。
請使用繁體中文回答。"""
        
        user_prompt = f"""請根據以下相關文件段落回答問題。

【使用者問題】
{query}

【相關文件段落】
{context}

請根據上述段落回答問題。如果段落中沒有相關資訊，請說明「無法從文件中找到相關資訊」。"""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)



    # ==========================================
    # 功能模式 9: Text-to-Query (Vanna 風格)
    # ==========================================
    def generate_pandas_query(self, question, columns_info, sample_data, unit="元", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """根據自然語言問題生成 pandas 查詢程式碼"""
        system_prompt = f"""你是一位精通 Python 與 pandas 的資料科學家。請根據使用者的問題，撰寫高品質、強健且易讀的 pandas 程式碼來回答。

【資料背景】
- **金額單位**：{unit}

【核心規則 - 務必遵守】
1. **資料來源**：DataFrame 變數名稱固定為 `df`，且已預先載入。禁止讀檔 (例如 `pd.read_csv`)。
2. **安全性**：禁止覆寫 `df` 母表。若需修改資料，請先 `df_temp = df.copy()`。
3. **結果輸出**：最後必須將結果存入變數 `result`，並執行 `print(result)`。
4. **視覺化**：若需圖表，將 Figure 命名為 `fig` (matplotlib 模式)。

【進階分析原則 - Island Pattern】
當需要計算「連續 X 次/年」的操作（如連續 5 年盈餘）：
1. 排序：`df.sort_values(['基金', '年度'])`
2. 標記條件：`df['is_valid'] = df['金額'] > 0`
3. **分組關鍵**：使用 `(df['is_valid'] != df.groupby('基金')['is_valid'].shift()).cumsum()` 建立區塊 ID。
4. 篩選：在同一個區塊且 `is_valid == True` 下，若計數 >= 5，則為符合條件。

【精準過濾原則 (Entity Search)】
- 若 `資料欄位資訊` 中出現 `【語意匹配發現】`，請務必參考其中的欄位建議與具體值。
- 對於實體名稱（如：公司、人名、地區），優先使用 `.str.contains('名稱', na=False)` 進行模糊過濾，以增加強健性。
- 範例：`df[df['基金名稱'].str.contains('台灣電力', na=False)]`

【強健性細節】
- **單位換算**：如果使用者提到特定數額（如「一百萬」），而單位是「{unit}」，請在程式碼中進行適當換算。
- **型態轉換**：處理前務必 `pd.to_numeric(df['col'], errors='coerce')`。
- **Index 處理**：使用 `groupby().apply()` 容易造成索引衝突，優先建議使用 `groupby().transform()` 或搭配 `reset_index(drop=True)`。
- **顯示優化**：若 `result` 是 DataFrame，請確保包含關鍵識別欄位 (如名稱、年度、金額)。

【正確示範: 連續性分析】
```python
# 找出連續 5 年有賸餘的單位
df_temp = df.sort_values(['基金名稱', '年度']).copy()
df_temp['has_surplus'] = df_temp['本期餘絀'] > 0
# 關鍵：建立連續區塊 ID (Island Pattern)
df_temp['group_id'] = (df_temp['has_surplus'] != df_temp.groupby('基金名稱')['has_surplus'].shift()).cumsum()
# 計算每組長度
df_temp['consec_years'] = df_temp.groupby(['基金名稱', 'group_id'])['has_surplus'].transform('count')
# 篩選：條件成立且年數達標
mask = (df_temp['has_surplus'] == True) & (df_temp['consec_years'] >= 5)
result = df_temp[mask][['基金名稱', '年度', '本期餘絀']]
print(result)
```"""
        
        user_prompt = f"""請協助完成以下數據查詢任務。

【任務描述】
{question}

【資料特徵】
- 金額單位: {unit}
- 欄位資訊: 
{columns_info}
- 數據預覽:
{sample_data}

請生成高品質的 Python 程式碼："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    def fix_pandas_query(self, original_code, error_message, question, columns_info, unit="元", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """針對報錯的程式碼進行自動修正"""
        system_prompt = f"""你是一位 Python 除錯專家。使用者的 pandas 程式碼執行失敗了，請協助修正。
【資料背景】
- 金額單位：{unit}
請直接輸出修正後的完整程式碼在 ```python ... ``` 區塊中。不要輸出解釋，除非必要。"""

        user_prompt = f"""【執行報錯】
{error_message}

【原始問題】
{question}

【金額單位】
{unit}

【原始程式碼】
```python
{original_code}
```

【欄位資訊】
{columns_info}

請修正上述程式碼，確保能正確執行並回答問題。最後一樣存入 `result` 並 print。"""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)

    # ==========================================
    # 功能模式 10: 智慧分析流程 (Advanced Analysis Flow)
    # ==========================================
    def suggest_analysis(self, columns_info, sample_data, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """預先解讀欄位，提出【建議組合】與【分析意義】"""
        system_prompt = "你是一位資深商業分析師。請解讀資料欄位，並提出具體的分析策略。"
        
        user_prompt = f"""請分析以下資料的結構，並提出 3 個深入的分析方案。

【資料欄位資訊】
{columns_info}

【資料範例（前 3 筆）】
{sample_data}

要求每個方案包含：
1. **分析標題**：簡短的任務名稱。
2. **建議欄位組合**：執行此分析需要用到哪些欄位。
3. **分析意義**：為什麼要分析這個？能獲得什麼業務洞察或價值？
4. **具體問題**：一個可以直接交給 LLM 執行的自然語言問題。

請務必使用繁體中文。輸出格式請使用 JSON 列表以便解析，格式如下：
[
  {{"title": "...", "columns": "...", "significance": "...", "question": "..."}},
  ...
]
只輸出 JSON 內容，不要有其他文字。"""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    def interpret_results(self, question, results_summary, unit="元", provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """協助使用者判讀查詢後的數據結果，並提供政策與營運意涵分析項目"""
        # 防止數據過長導致 local LLM context window 溢出 (400 Error)
        max_summary_len = 12000 
        if results_summary and len(results_summary) > max_summary_len:
            results_summary = results_summary[:max_summary_len] + "\n\n...(數據過長已截斷，僅顯示部分結果進行解讀)..."

        system_prompt = f"你是一位精通數據解讀與政策分析的資深顧問。請根據查詢結果（金額單位：{unit}），提供深入的見解、政策建議與營運改善方向。"
        
        user_prompt = f"""針對使用者的提問，請對查詢結果進行專業判讀。

【原先提問】
{question}

【金額單位】
{unit}

【查詢結果數據摘要/內容】
{results_summary}

請提供以下分析（請使用 Markdown 格式）：

1. **📊 關鍵數據發現**：從數據中觀察到的最重要的現象、趨勢或異常值（請務必引用單位 {unit}）。
2. **💡 深度洞察 (Why)**：這些數據背後可能的成因是什麼？
3. **🏛️ 政策與營運意涵 (Implications)**：
   - 對於組織或政府的「政策制定」有何影響？
   - 對於實際「營運操作」有何啟示？
   - 是否有資源分配不均或效率低下的問題？
4. **🚀 具體行動建議**：基於此結果，下一步應該採取的具體行動。
5. **🔍 延伸分析建議與資料需求**：說明如果還需要進行相關延伸分析（例如更細緻的成本效益分析、風險模擬或跨年度對比），可能還需要搜集哪些額外資料或樣本。

請使用繁體中文輸出，並保持專業、客觀且具建設性。"""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    # ==========================================
    # Excel AI 增強功能 (Smart Detection)
    # ==========================================
    
    def ai_detect_table_range(self, preview_markdown: str, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        智慧範圍偵測：讓 LLM 分析 Excel 預覽，自動判斷表格邊界
        回傳 JSON 格式：{"header_row": 4, "data_start": 6, "data_end": 38, "key_column": 0, "value_columns": [1,2,3]}
        """
        system_prompt = """你是一位 Excel 結構分析專家。請根據提供的表格預覽，判斷表格的結構。

【分析要點】
1. 標題列（header_row）：通常包含欄位名稱如「科目」「金額」「年度」等
2. 資料開始列（data_start）：第一筆實際數據的列號
3. 資料結束列（data_end）：最後一筆數據的列號（忽略頁尾註解）
4. 主鍵欄位（key_column）：包含項目名稱/科目名稱的欄位索引（0-based）
5. 數值欄位（value_columns）：包含數字需要加總的欄位索引列表

【輸出格式】
只輸出 JSON，不要有其他文字：
{"header_row": 4, "data_start": 6, "data_end": 38, "key_column": 0, "value_columns": [1, 2, 3]}"""

        user_prompt = f"""請分析以下 Excel 預覽，判斷表格結構：

{preview_markdown}

請直接輸出 JSON 結果："""

        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    def ai_find_semantic_keywords(self, headers: list, item_names: list, intent: str, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        語意關鍵字匹配：讓 LLM 根據語意判斷觸發/排除關鍵字
        回傳 JSON：{"trigger_keywords": ["小計", "合計"], "exclude_keywords": ["總計", "備註"]}
        """
        system_prompt = """你是一位財務報表分析專家。請根據表格的欄位名稱和項目名稱，識別哪些是「分組結算」關鍵字。

【常見模式】
- 觸發關鍵字（trigger）：代表「小計」、「合計」、「主管」等結算行
- 排除關鍵字（exclude）：代表「總計」、「備註」、「說明」等應跳過的行

【財報常見術語】
- 政府預算表：「主管」、「核定」、「合計」、「總計」
- 損益表：「小計」、「營業毛利」、「稅前淨利」
- 現金流量表：「淨現金流入」、「期末餘額」

【輸出格式】
只輸出 JSON：{"trigger_keywords": [...], "exclude_keywords": [...]}"""

        # 取前 20 個項目名稱作為樣本
        sample_items = item_names[:20] if len(item_names) > 20 else item_names

        user_prompt = f"""請根據以下資訊，識別適合的關鍵字：

【使用者意圖】{intent}

【欄位標題】{headers}

【項目名稱樣本】{sample_items}

請直接輸出 JSON 結果："""

        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    def ai_infer_formula_structure(self, headers: list, sample_values: list = None, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        公式結構推斷：讓 LLM 根據欄位名稱推斷加減關係
        回傳 JSON：{"inputs": [0, 1], "target": 2, "signs": {"0": 1, "1": -1}, "description": "收入 - 成本 = 淨利"}
        """
        system_prompt = """你是一位財務公式專家。請根據欄位名稱推斷它們之間的運算關係。

【常見財務公式】
- 營業毛利 = 營業收入 - 營業成本
- 本期餘絀 = 業務收入 - 業務成本 - 業務費用
- 期末餘額 = 期初餘額 + 本期增加 - 本期減少
- 淨現金流入 = 業務活動 + 投資活動 + 融資活動

【輸出格式】
只輸出 JSON：
{
  "inputs": [0, 1],       // 輸入欄位的索引（0-based）
  "target": 2,            // 結果欄位的索引
  "signs": {"0": 1, "1": -1},  // 每個輸入的正負號（1=加, -1=減）
  "description": "收入 - 成本 = 淨利",  // 公式說明
  "confidence": 0.8       // 信心度 0-1
}

如果無法確定公式關係，回傳 {"inputs": [], "target": -1, "confidence": 0}"""

        user_prompt = f"""請根據以下欄位名稱，推斷它們之間的運算公式：

【欄位名稱】{headers}

【數據樣本】{sample_values if sample_values else '無'}

請直接輸出 JSON 結果："""

        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    def ai_diagnose_validation_errors(self, errors: list, table_context: str, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        AI 錯誤診斷：分析驗算錯誤的模式並提供根因診斷
        """
        system_prompt = """你是一位資深財務審計師。請分析 Excel 驗算錯誤，提供專業的診斷報告。

## 🔍 錯誤摘要
## 🧩 錯誤模式分析
## 💡 可能原因
## ⚠️ 影響評估
## ✅ 修正建議"""

        # 格式化錯誤清單
        errors_text = "\n".join([
            f"- 第 {e.get('row', '?')+1} 列, 第 {e.get('col', '?')+1} 欄 ({e.get('row_name', '?')} / {e.get('col_name', '?')}): {e.get('error', '')}"
            for e in errors[:30]  # 限制最多 30 筆避免 token 過長
        ])
        
        if len(errors) > 30:
            errors_text += f"\n... 以及其他 {len(errors) - 30} 筆錯誤"

        user_prompt = f"""請診斷以下 Excel 驗算錯誤：

【錯誤清單】
{errors_text}

【表格背景】
{table_context}

請提供詳細的診斷報告："""

        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    def ai_match_template(self, preview_markdown: str, templates_desc: dict, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        智慧版型匹配：讓 LLM 根據文件內容自動推薦版型
        回傳：版型 key (如 'op_income') 或 'custom'
        """
        system_prompt = """你是一位政府財務報表專家。請根據 Excel 預覽內容，判斷它最符合哪種報表版型。

【判斷依據】
1. 欄位結構與名稱
2. 科目/項目名稱的特徵
3. 資料範圍與格式

【輸出格式】
只輸出版型的 key（如 'op_income'），不要有其他文字。
如果都不符合，輸出 'custom'。"""

        templates_text = "\n".join([f"- {k}: {v}" for k, v in templates_desc.items()])

        user_prompt = f"""請判斷以下報表最符合哪個版型：

【可用版型】
{templates_text}

【報表預覽】
{preview_markdown[:3000]}

請直接輸出版型 key："""

        result = self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)
        # 清理回應，只保留 key
        if result:
            result = result.strip().strip('"').strip("'")
            if result in templates_desc:
                return result
        return "custom"

    # ==========================================
    # Excel 專屬工具分析
    # ==========================================
    def analyze_excel_merge(self, results_summary, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """Specialized analysis for multi-excel merge results."""
        system_prompt = "你是一位精通政府基金預算的財務分析專家。請讀取以下多個機關/基金的彙總數據，進行對比分析並給出專業建議。"
        user_prompt = f"以下是彙總後的數據摘要：\n\n{results_summary}\n\n請根據數據回答：\n1. 哪些基金或支出的規模最大/最顯著？\n2. 數據展現了什麼趨勢或資源分配特徵？\n3. 對於預算執行或財務規劃有何具體建議？"
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    def analyze_excel_validation(self, validation_results, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """Specialized analysis for excel validation errors."""
        system_prompt = "你是一位嚴謹的財務審計員。請分析以下 Excel 報表的驗算錯誤，並指出可能的出錯原因與修正建議。"
        user_prompt = f"以下是報表驗算發現的差短/錯誤：\n\n{validation_results}\n\n請協助：\n1. 總結錯誤的主要類型（如：漏算、加總邏輯錯誤等）。\n2. 針對這些錯誤，提供改進內部流程或報表編製的建議。\n3. 解釋這些差短對整體財務報表呈現的影響。"
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    # ==========================================
    # 知識圖譜增強: 實體與關係萃取 (SA-RAG 強化版)
    # ==========================================
    def extract_entities(self, content: str, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        從文本中萃取實體與關係 (符合 SA-RAG 論文 arxiv:2512.15922 規範)
        """
        system_prompt = """你是一位知識圖譜專家，擅長命名實體識別 (NER) 與關係抽取 (RE)。
請從提供的文本中自動抽取「實體」以及「實體之間的關係」。

【實體抽取 (NER) 規則】
- 抽取：實體名稱 (name)、類型 (type: 人物/組織/GPE/其它)、別名 (aliases: 縮寫或替代名稱)、實體描述 (description)。
- 對於 GPE (地理政治實體，如城市/國家)：僅描述一般性背景 (例如「台灣是一個島國」)，避免描述文中具體的事件背景。
- 對於 人物：可包含其職位或核心事蹟。

【關係抽取 (RE) 規則】
- 格式：(主體, 關係, 客體)
- 關係 (relation) 應該是動詞或簡短描述。

【輸出格式】
必須輸出為 JSON 對象，包含 'entities' 和 'relations' 兩個列表。
範例：
{
  "entities": [
    {"name": "台北市政府", "type": "組織", "aliases": ["台北市府"], "description": "中華民國台北市的最高行政機關"},
    {"name": "國科會", "type": "組織", "aliases": ["NSTC"], "description": "台灣學術研究的主管機關"}
  ],
  "relations": [
    {"subject": "台北市政府", "relation": "合作", "object": "國科會"}
  ]
}
只輸出 JSON，不要有其他文字。"""

        user_prompt = f"""請從以下文本中抽取實體、描述與關係：

=== 文本開始 ===
{content[:10000]}
=== 文本結束 ===

請直接輸出 JSON 結果："""

        import json
        result = self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)
        
        try:
            # 尋找 JSON 區塊
            if "```json" in result:
                result = result.split("```json")[1].split("```")[0].strip()
            elif "{" in result and "}" in result:
                start = result.find("{")
                end = result.rfind("}") + 1
                result = result[start:end]
            
            data = json.loads(result)
            return data if isinstance(data, dict) else {"entities": [], "relations": []}
        except Exception as e:
            logger.error(f"Failed to parse extraction results: {e}")
            return {"entities": [], "relations": []}

    # ==========================================
    # 功能模式 11: 文件比對 (AI Semantic Analysis)
    # ==========================================
    def compare_documents(self, doc1, doc2, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL, **kwargs):
        """使用 AI 分析兩份文件的實質差異"""
        
        # 截斷保護
        max_len = 15000
        d1 = doc1[:max_len] + "..." if len(doc1) > max_len else doc1
        d2 = doc2[:max_len] + "..." if len(doc2) > max_len else doc2
        
        system_prompt = "你是一位精通文件分析的專家。請比較兩份文件，指出它們在實質內容上的差異。請使用繁體中文輸出。"
        
        user_prompt = f"""請比較以下兩份文件（文件 A 與 文件 B），並總結它們的實質差異。
        
        請關注以下面向：
        1. **目標與範圍**：計畫目標、適用範圍是否有改變？
        2. **方法與策略**：執行方法、技術策略是否有調整？
        3. **時程與資源**：預計時程、經費預算是否有增減？
        4. **關鍵數值**：是否有重要的 KPI 或數據變化？
        5. **🔍 延伸分析建議與資料需求**：針對兩份文件的差異點，指出若要更完整評估變更後的影響，還需要補充哪些相關資料。
        6. **差異比較表**：請用 Markdown 表格呈現關鍵差異對照。

請勿列出瑣碎的文字編排或格式差異，僅專注於「實質內容」。
        
        === 文件 A (原始) ===
        {d1}
        === 文件 A 結束 ===
        
        === 文件 B (對照) ===
        {d2}
        === 文件 B 結束 ===
        
        請輸出比較分析報告："""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt, **kwargs)
    
    # ==========================================
    # 功能模式 12: 重複補助辨識 (Redundancy Analyzer)
    # ==========================================
    def extract_subsidy_profile(self, content: str, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """萃取計畫中的補助特徵 (對象、項目、金額、目的)，回傳解析後的字典"""
        system_prompt = """你是一位精通政府計畫的財務審計專家。請從提供的文本中萃取「補助計畫特徵」。

【重要規則】
- 禁止使用 <think> 標籤或任何思考過程輸出
- 必須直接輸出 JSON，不要有任何解釋或其他文字
- 如果無法確定某項內容，請填寫「未明確說明」

【請萃取以下資訊】
1. plan_name: 計畫名稱
2. target_group: 補貼對象（哪些人或組織可以領？）
3. subjects: 補貼項目（補貼什麼東西？如：肥料、學費、機具）
4. amount_info: 補貼金額（補貼的標準或總額）
5. purpose: 補貼目的（為什麼要補貼？）

【輸出格式 - 只輸出此 JSON，無其他文字】
{
    "plan_name": "...",
    "target_group": "...",
    "subjects": "...",
    "amount_info": "...",
    "purpose": "..."
}"""
        
        # 截斷過長內容以避免 context 超限
        max_len = 15000
        truncated_content = content[:max_len] + "..." if len(content) > max_len else content
        
        user_prompt = f"""請分析以下計畫內容，萃取補助特徵：

=== 計畫內容 ===
{truncated_content}
=== 內容結束 ===

請直接輸出 JSON 結果："""
        
        import json
        result = self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)
        
        try:
            # 嘗試從回應中提取 JSON
            if "```json" in result:
                result = result.split("```json")[1].split("```")[0].strip()
            elif "```" in result:
                result = result.split("```")[1].split("```")[0].strip()
            elif "{" in result and "}" in result:
                start = result.find("{")
                end = result.rfind("}") + 1
                result = result[start:end]
            
            data = json.loads(result)
            if isinstance(data, dict):
                logger.info(f"Extracted subsidy profile: {data.get('plan_name', 'Unknown')}")
                return data
            else:
                logger.error(f"Unexpected response format: {type(data)}")
                return None
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse subsidy profile JSON: {e}")
            logger.debug(f"Raw response: {result[:500]}...")
            return None
        except Exception as e:
            logger.error(f"Error extracting subsidy profile: {e}")
            return None

    # ==========================================
    # 功能模式 13: AI 自我查核 (Anti-Hallucination)
    # ==========================================
    def audit_report(self, original_content, generated_report, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """查核 AI 生成的報告是否忠於原文"""
        
        # 截斷過長內容以適應 Context Window
        max_source_len = 20000 
        source_text = original_content[:max_source_len] + "..." if len(original_content) > max_source_len else original_content
        
        system_prompt = """你是一位極度嚴格的稽核員 (Fact Checker)。你的任務是驗證一份「分析報告」的內容是否完全有「原始文件」的證據支持。"""
        
        user_prompt = f"""請對照「原始文件」與「生成報告」，進行事實查核。

【原始文件】
{source_text}
=== 文件結束 ===

【生成報告】
{generated_report}
=== 報告結束 ===

【查核任務】
1. **幻覺偵測**：報告中是否有任何數據或論點是原始文件中找不到的？
2. **數據驗證**：報告引用的數字是否與原文完全一致？
3. **過度推論**：報告是否做出了缺乏證據的預測或結論？

請輸出查核結果：
- 如果完全通過，請輸出：「✅ **查核通過**：報告內容均有原文依據。」
- 如果發現問題，請列出具體錯誤點 (格式：❌ **錯誤點**：報告稱 [X]，但原文是 [Y] / 或原文未提及)。

請使用繁體中文輸出。"""
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    def analyze_redundancy(self, profiles: list, provider=config.DEFAULT_PROVIDER, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """分析多個計畫摘要，找出潛在重複路徑"""
        system_prompt = """你是一位專業的計畫管理顧問與審計專家。請分析以下多個補助計畫的特徵，找出是否存在「重複補貼」的風險。
        
        分析重點：
        1. **對象重疊度**：是否有同一個群體可以從多個計畫領錢？
        2. **項目相似度**：補貼的東西是否本質上是一樣的？
        3. **功能替代性**：如果 A 計畫已經補助了，B 計畫是否有必要？

        請詳細列出疑似衝突的計畫對對，並給出風險評分與具體建議。請使用繁體中文。"""
        
        profiles_str = "\n---\n".join([f"計畫 {i+1}: {str(p)}" for i, p in enumerate(profiles)])
        user_prompt = f"計畫清單如下：\n{profiles_str}\n\n請進行重複補助分析報告："
        
        return self._call_provider(provider, model_name, local_url, self.env_api_key, system_prompt, user_prompt)

    # ==========================================
    # 底層 API 呼叫
    # ==========================================
    def _call_provider(self, provider, model_name, local_url, api_key_input, system_prompt, user_prompt, **kwargs):
        import time
        start_time = time.time()
        
        # 記錄請求資訊
        logger.info(f"LLM Request | Provider: {provider} | Model: {model_name}")
        logger.debug(f"System Prompt (truncated): {system_prompt[:200]}...")
        logger.debug(f"User Prompt (truncated): {user_prompt[:500]}...")
        
        if provider == "Gemini":
            if not api_key_input:
                logger.warning("Gemini API Key not configured")
                return "⚠️ 未設定 Google API Key"
            try:
                genai.configure(api_key=api_key_input)
                model = genai.GenerativeModel(model_name)
                response = model.generate_content(user_prompt)
                
                elapsed = time.time() - start_time
                logger.info(f"LLM Response | Provider: Gemini | Time: {elapsed:.2f}s | Length: {len(response.text)} chars")
                return response.text
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"Gemini Error | Time: {elapsed:.2f}s | Error: {str(e)}")
                logger.exception("Full traceback:")
                return f"Gemini Error: {e}"

        elif provider == "OpenAI":
            if not api_key_input:
                logger.warning("OpenAI API Key not configured")
                return "⚠️ 未設定 OpenAI API Key"
            
            endpoint = "https://api.openai.com/v1/chat/completions"
            headers = {
                "Content-Type": "application/json",
                "Authorization": f"Bearer {api_key_input}"
            }
            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.3
            }
            
            try:
                response = requests.post(endpoint, headers=headers, json=payload, timeout=60)
                elapsed = time.time() - start_time
                
                if response.status_code == 200:
                    result = response.json()['choices'][0]['message']['content']
                    logger.info(f"LLM Response | Provider: OpenAI | Time: {elapsed:.2f}s | Length: {len(result)} chars")
                    return result
                else:
                    logger.error(f"OpenAI Error | Status: {response.status_code} | Time: {elapsed:.2f}s | Response: {response.text[:500]}")
                    return f"OpenAI Error {response.status_code}: {response.text}"
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"OpenAI Connection Error | Time: {elapsed:.2f}s | Error: {str(e)}")
                return f"OpenAI Connection Error: {e}"
        
        elif provider == config.PROVIDER_VLLM:
            # vLLM (OpenAI Compatible)
            if not local_url.endswith("/v1"): local_url = local_url.rstrip("/") + "/v1"
            endpoint = f"{local_url}/chat/completions"
            headers = {"Content-Type": "application/json"}
            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.3,
                "max_tokens": 4000
            }
            
            logger.debug(f"vLLM Endpoint: {endpoint} | Model: {model_name}")
            
            try:
                response = requests.post(endpoint, headers=headers, json=payload, timeout=900)
                elapsed = time.time() - start_time
                
                if response.status_code == 200:
                    result = response.json()['choices'][0]['message']['content']
                    logger.info(f"LLM Response | Provider: vLLM | Time: {elapsed:.2f}s | Length: {len(result)} chars")
                    return result
                else:
                    logger.error(f"vLLM Error | Status: {response.status_code} | Time: {elapsed:.2f}s | Response: {response.text[:500]}")
                    return f"vLLM Error {response.status_code}: {response.text}"
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"vLLM Connection Error | Time: {elapsed:.2f}s | Error: {str(e)}")
                return f"vLLM 連線錯誤: {e}"

        elif provider == config.PROVIDER_OLLAMA:
            # [VRAM Safety] Check if Graph Model is loaded and unload it if necessary
            try:
                from src.services.graph_rag_service import graph_rag_service
                if graph_rag_service._model_initialized:
                     logger.info("🧹 Pre-flight: Unloading Graph RAG model to free VRAM for Ollama...")
                     graph_rag_service.unload_model()
            except Exception as e:
                logger.warning(f"⚠️ Failed to check/unload Graph model: {e}")

            # Ollama API: /api/chat
            if not local_url.endswith("/api/chat"): 
                local_url = local_url.rstrip("/") + "/api/chat"
            
            headers = {"Content-Type": "application/json"}
            
            # Extract options from kwargs or defaults
            ctx_window = kwargs.get("context_window", 16384)  # Default from config or argument (Optimized for L4-24Q)
            max_tokens = kwargs.get("max_tokens", 4000)
            do_stream = kwargs.get("stream", False)
            
            # 策略 C: 請求前預檢 (Pre-flight Audit)
            system_chars = len(system_prompt)
            user_chars = len(user_prompt)
            total_chars = system_chars + user_chars
            estimated_tokens = int(total_chars * config.TOKEN_INFLATION_RATE)  # 使用統一常數
            
            logger.info(f"🔍 Payload Audit | System: {system_chars} chars | User: {user_chars} chars | Total: {total_chars} chars")
            logger.info(f"🔍 Estimated Tokens: {estimated_tokens} (rate: {config.TOKEN_INFLATION_RATE}x) | Context Window: {ctx_window}")
            
            # 安全檢查：如果預估 Token 超過 Context 的 90%，發出警告
            if estimated_tokens > ctx_window * 0.9:
                logger.warning(f"⚠️  Payload may exceed safe limit! Estimated: {estimated_tokens} > 90% of {ctx_window}")
            
            # 策略 A: 顯式資源對齊 + 移除硬體假設
            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "stream": do_stream,
                "keep_alive": -1,  # 永久駐留在 VRAM，切換功能時不卸載模型
                "options": {
                    "temperature": 0.3,
                    "num_ctx": ctx_window,       # 顯式設定，確保 Client-Server 對齊
                    "num_predict": max_tokens,   # Max output tokens
                    "num_gpu": -1                # 保留此項，因為這是模型加載策略而非硬體假設
                    # 移除 num_thread: 讓 Ollama Server 使用其預設配置
                }
            }

            # [DEBUG] 強制寫入 Payload 到檔案以供檢查 (含 User Prompt)
            try:
                with open("debug_payload.json", "w", encoding="utf-8") as f:
                    import json
                    json.dump(payload, f, ensure_ascii=False, indent=2)
                logger.info(f"🐛 Payload dumped to {os.path.abspath('debug_payload.json')}")
            except Exception as e:
                logger.error(f"Failed to dump payload: {e}")
            
            try:
                if do_stream:
                    # Streaming Request
                    # Timeout increased to 30 minutes for large documents
                    logger.info(f"⏳ Sending Streaming Request to Ollama... (Timeout: 1800s)")
                    response = requests.post(local_url, headers=headers, json=payload, timeout=1800, stream=True)
                    logger.info(f"⚡ Connection Established. Status: {response.status_code}")
                    
                    if response.status_code == 200:
                        def stream_generator():
                            import json
                            full_text = ""
                            try:
                                for line in response.iter_lines():
                                    if line:
                                        decoded_line = line.decode('utf-8')
                                        try:
                                            json_obj = json.loads(decoded_line)
                                            if 'message' in json_obj and 'content' in json_obj['message']:
                                                chunk = json_obj['message']['content']
                                                full_text += chunk
                                                yield chunk
                                            if json_obj.get('done', False):
                                                break
                                        except json.JSONDecodeError:
                                            continue
                                # Log completion after full stream
                                elapsed = time.time() - start_time
                                logger.info(f"LLM Stream Complete | Provider: Ollama | Time: {elapsed:.2f}s | Length: {len(full_text)} chars")
                            except Exception as e:
                                logger.error(f"Stream Error: {e}")
                                yield f"\n[Stream Error: {e}]"
                                
                        return stream_generator()
                    else:
                        logger.error(f"Ollama Error | Status: {response.status_code} | Time: {elapsed:.2f}s | Response: {response.text[:500]}")
                        return f"Ollama Error {response.status_code}: {response.text}"
                
                else:
                    # Non-Streaming Request
                    # Timeout increased to 30 minutes for large documents
                    response = requests.post(local_url, headers=headers, json=payload, timeout=1800)
                    elapsed = time.time() - start_time
                    
                    if response.status_code == 200:
                        result = response.json()['message']['content']
                        logger.info(f"LLM Response | Provider: Ollama | Time: {elapsed:.2f}s | Length: {len(result)} chars")
                        return result
                    else:
                        logger.error(f"Ollama Error | Status: {response.status_code} | Time: {elapsed:.2f}s | Response: {response.text[:500]}")
                        return f"Ollama Error {response.status_code}: {response.text}"
            except Exception as e:
                elapsed = time.time() - start_time
                logger.error(f"Ollama Connection Error | URL: {local_url} | Time: {elapsed:.2f}s | Error: {str(e)}")
                return f"Ollama 連線錯誤: {e}"
        
        logger.warning(f"Unknown Provider: {provider}")
        return f"Unknown Provider: {provider}"

    def unload_ollama_model(self, model_name=config.DEFAULT_OLLAMA_MODEL, local_url=config.DEFAULT_OLLAMA_URL):
        """
        強制卸載 Ollama 模型 (VRAM Release)
        發送 keep_alive: 0 給 API，強迫立即釋放顯存
        """
        logger.info(f"🔻 Unloading Ollama Model: {model_name}...")
        try:
            if not local_url.endswith("/api/chat"): 
                local_url = local_url.rstrip("/") + "/api/chat"

            payload = {
                "model": model_name,
                "keep_alive": 0  # Force unload immediately
            }
            
            requests.post(local_url, json=payload, timeout=10)
            logger.info(f"✅ Model {model_name} unloaded successfully.")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to unload model: {e}")
            return False

# 實例化以便外部呼叫
llm_service = LLMService()
