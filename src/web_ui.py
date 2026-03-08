import streamlit as st
import os
import sys
import time

# Ensure project root is in sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Import config for immediate page setup
from src.utils import config

# 1. Page Config (Must be the first Streamlit command)
st.set_page_config(
    page_title=config.PAGE_TITLE,
    page_icon=config.PAGE_ICON,
    layout=config.LAYOUT
)

# 2. Splash Screen & Progressive Imports
loading_placeholder = st.empty()

if 'imports_loaded' not in st.session_state:
    with loading_placeholder.container():
        st.markdown(f"### 正在啟動 {config.PAGE_TITLE}...")
        progress_bar = st.progress(0)
        status_text = st.empty()
        
        # 快速 import（不要假裝很慢）
        status_text.text("正在載入系統組件...")
        import pandas as pd
        from src.utils import session, ui, logging
        from src.utils.excel_processor import smart_read_excel
        from src.components import sidebar, analyzer_ui, stats_ui, merge_ui, validator_ui, rag_ui, help_ui, report_ui, preview_ui, query_ui, comparison_ui, redundancy_ui, interpret_ui, chat_direct_ui, status_ui
        logger = logging.logger
        progress_bar.progress(30)
        
        # 真正的模型預載（這裡才會花時間）
        status_text.text("⏳ 正在預載 AI 模型到 GPU...")
        from src.services import llm_service
        ls = llm_service.LLMService()
        
        try:
            # 執行真正的模型預熱
            ls.warmup(
                model_name=config.DEFAULT_OLLAMA_MODEL,
                local_url=config.DEFAULT_OLLAMA_URL
            )
            progress_bar.progress(90)
            status_text.text("✅ AI 模型已就緒")
            time.sleep(0.5)  # 讓使用者看到成功訊息
        except Exception as e:
            logger.warning(f"模型預載失敗（將在首次使用時載入）: {e}")
            progress_bar.progress(90)
            status_text.text("⚠️ 模型將在首次使用時載入")
            time.sleep(1)
        
        progress_bar.progress(100)
        st.session_state.imports_loaded = True

    # Clear splash screen
    loading_placeholder.empty()

else:
    # Fast path for re-runs (imports are cached by sys.modules)
    import pandas as pd
    from src.utils import session
    from src.utils import ui
    from src.utils import logging
    from src.utils.excel_processor import smart_read_excel
    from src.components import sidebar, analyzer_ui, stats_ui, merge_ui, validator_ui, rag_ui, help_ui, report_ui, preview_ui, query_ui, comparison_ui, redundancy_ui, interpret_ui, chat_direct_ui, status_ui
    logger = logging.logger

# Initialize Logger (global scope)
logger = logging.logger

@st.cache_data
def load_data(file_path, header_rows=1, unmerge=True):
    """Load data from file path with caching."""
    if not file_path or not os.path.exists(file_path):
        return None
    
    ext = os.path.splitext(file_path)[1].lower()
    try:
        if ext in ['.xlsx', '.xls']:
            return smart_read_excel(file_path, header_rows=header_rows, unmerge=unmerge)
        elif ext == '.csv':
            # Try multiple encodings for CSV
            encodings = ['utf-8', 'cp950', 'big5', 'latin1', 'gbk']
            for enc in encodings:
                try:
                    return pd.read_csv(file_path, encoding=enc)
                except UnicodeDecodeError:
                    continue
            raise ValueError(f"Unable to read CSV with supported encodings: {encodings}")
        elif ext == '.json':
            import json
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
            # Fix incomplete JSON array (missing [ ])
            if content.startswith("{") and not content.startswith("["):
                content = "[" + content + "]"
            json_data = json.loads(content)
            if isinstance(json_data, list):
                df = pd.DataFrame(json_data)
            elif isinstance(json_data, dict):
                df = parse_json_to_dataframe(json_data)
            else:
                return None
            # Clean numeric columns (remove thousand separators)
            return clean_numeric_columns(df)
    except Exception as e:
        logger.error(f"Data load error: {e}")
        return None
    return None

def clean_numeric_columns(df):
    """
    Clean numeric columns by removing thousand separators (commas) and converting to numbers.
    """
    for col in df.columns:
        if df[col].dtype == 'object':
            # Check if the column looks numeric (contains digits and commas)
            sample = df[col].dropna().head(10).astype(str)
            if sample.str.match(r'^-?[\d,]+\.?\d*$').all():
                try:
                    # Remove commas and convert to numeric
                    df[col] = df[col].astype(str).str.replace(',', '', regex=False)
                    df[col] = pd.to_numeric(df[col], errors='coerce')
                except:
                    pass
    return df

def parse_json_to_dataframe(json_data):
    """
    Parse various JSON structures to DataFrame, including:
    - Simple list of objects
    - Nested data structures (data, records, result, items, rows)
    - SDMX-JSON format (government statistics APIs like DGBAS)
    """
    import pandas as pd
    
    # Case 1: Direct list of records
    if isinstance(json_data, list):
        if all(isinstance(item, dict) for item in json_data):
            return pd.DataFrame(json_data)
        else:
            return pd.DataFrame({"value": json_data})
    
    # Case 2: Dictionary with data inside
    if isinstance(json_data, dict):
        
        # Special handling for SDMX-JSON format (DGBAS style: data.dataSets[0].series)
        if "data" in json_data and isinstance(json_data["data"], dict):
            data_node = json_data["data"]
            if "dataSets" in data_node and isinstance(data_node["dataSets"], list):
                datasets = data_node["dataSets"]
                if len(datasets) > 0:
                    dataset = datasets[0]
                    
                    # Handle series structure (DGBAS format)
                    if "series" in dataset:
                        series = dataset["series"]
                        all_rows = []
                        for series_id, series_data in series.items():
                            if isinstance(series_data, dict) and "observations" in series_data:
                                obs = series_data["observations"]
                                for time_idx, values in obs.items():
                                    row = {
                                        "series_id": series_id,
                                        "time_index": int(time_idx),
                                        "value": values[0] if isinstance(values, list) else values
                                    }
                                    all_rows.append(row)
                        if all_rows:
                            df = pd.DataFrame(all_rows)
                            # Pivot to make series as columns
                            if df["series_id"].nunique() > 1:
                                df_pivot = df.pivot(index="time_index", columns="series_id", values="value").reset_index()
                                df_pivot.columns.name = None
                                return df_pivot
                            return df
                    
                    # Handle flat observations structure
                    if "observations" in dataset:
                        obs = dataset["observations"]
                        rows = []
                        for obs_key, obs_values in obs.items():
                            row = {"key": obs_key}
                            if isinstance(obs_values, list):
                                row["value"] = obs_values[0] if len(obs_values) > 0 else None
                            else:
                                row["value"] = obs_values
                            rows.append(row)
                        return pd.DataFrame(rows)
        
        # Try common data keys for other APIs
        for key in ["data", "records", "result", "items", "rows"]:
            if key in json_data:
                nested = json_data[key]
                if isinstance(nested, list):
                    if all(isinstance(item, dict) for item in nested):
                        return pd.DataFrame(nested)
                    else:
                        return pd.DataFrame({"value": nested})
        
        # Try to find any list inside the dict
        for key, value in json_data.items():
            if isinstance(value, list) and len(value) > 0:
                if all(isinstance(item, dict) for item in value):
                    return pd.DataFrame(value)
        
        # Fallback: flatten the dict
        try:
            return pd.json_normalize(json_data)
        except:
            return pd.DataFrame([json_data])
    
    return pd.DataFrame()

def main():
    # 1. Page Config (Moved to top level)
    # st.set_page_config(...) # Removed
    
    # 2. Global UI Setup
    ui.load_css(config.CSS_PATH)
    
    # 3. Session State Init
    session.init_session_state()
    
    # 4. Render Sidebar (Mode Selection)
    mode = sidebar.render_sidebar()
    
    # 5. Header & Global Settings (Top Right - 3 columns)
    col_title, col_data, col_model = st.columns([3, 1, 1], gap="small")
    with col_title:
        ui.show_header()
    with col_data:
        with st.popover("📥 資料來源", use_container_width=True):
            # Use tabs for cleaner input method selection
            tab_upload, tab_paste, tab_api = st.tabs(["📁 上傳檔案", "📝 貼上文字", "🌐 API/URL"])
            
            with tab_upload:
                uploaded_file = st.file_uploader(
                    "拖曳或選擇檔案", 
                    type=config.SUPPORTED_FILE_TYPES,
                    key="top_file_uploader",
                    help="支援 Excel, PDF, Word, JSON, CSV"
                )
                if uploaded_file:
                    if not os.path.exists(config.DATA_DIR):
                        os.makedirs(config.DATA_DIR)
                    file_path = os.path.join(config.DATA_DIR, uploaded_file.name)
                    with open(file_path, "wb") as f:
                        f.write(uploaded_file.getbuffer())
                    
                    current_path = session.get("current_file_path")
                    if current_path != file_path:
                        session.set("current_file_path", file_path)
                        session.set("data_source", "upload")
                        session.set("messages", [])
                        st.toast(f"已載入 {uploaded_file.name}", icon="✅")
            
            with tab_paste:
                st.caption("💡 點此標籤後，可在主畫面貼上文字")
                if st.button("📝 開啟貼上模式", use_container_width=True):
                    session.set("data_source", "paste")
                    st.rerun()
            
            with tab_api:
                st.caption("💡 點此標籤後，可在主畫面輸入 API/URL")
                if st.button("🌐 開啟 API 模式", use_container_width=True):
                    session.set("data_source", "api")
                    st.rerun()
    with col_model:
        with st.popover("⚙️ 模型配置", use_container_width=True):
            provider, model_name, api_key, local_url, context_window = sidebar.render_llm_settings(compact=True, key_prefix="top_global")

    # 6. Global Data Handling (Paste Text Area - shown in main area)
    if session.get("data_source") == "paste":
        st.markdown("#### 📝 貼上內容進行分析")
        st.caption("💡 支援純文字、JSON 資料（含不完整的 JSON 陣列）、或 CSV 格式")
        pasted_text = st.text_area(
            "請在此輸入或貼上要分析的文字內容",
            height=300,
            value=session.get("pasted_text") or "",
            placeholder="例如：貼上會議記錄、數據報告、JSON 資料或 CSV 格式...",
            key="main_pasted_text"
        )
        if st.button("🚀 確認載入", use_container_width=True, type="primary"):
            if pasted_text.strip():
                session.set("pasted_text", pasted_text)
                session.set("current_file_path", None)
                session.set("messages", [])
                
                # Try to detect and parse structured data (JSON/CSV)
                text = pasted_text.strip()
                parsed_df = None
                
                # Try JSON parsing
                try:
                    import json
                    # Fix incomplete JSON array (missing [ ])
                    if text.startswith("{") and not text.startswith("["):
                        text = "[" + text + "]"
                    
                    json_data = json.loads(text)
                    if isinstance(json_data, list) and len(json_data) > 0:
                        parsed_df = pd.DataFrame(json_data)
                        st.success(f"✅ 偵測到 JSON 資料，已轉換為表格 ({len(parsed_df)} 筆, {len(parsed_df.columns)} 欄)")
                    elif isinstance(json_data, dict):
                        parsed_df = parse_json_to_dataframe(json_data)
                        st.success(f"✅ 偵測到 JSON 物件，已轉換為表格")
                except:
                    pass
                
                # Try CSV parsing if JSON failed
                if parsed_df is None:
                    try:
                        from io import StringIO
                        # Check if it looks like CSV (has commas or tabs with multiple lines)
                        lines = text.split('\n')
                        if len(lines) > 1:
                            first_line = lines[0]
                            if ',' in first_line or '\t' in first_line:
                                sep = '\t' if '\t' in first_line else ','
                                parsed_df = pd.read_csv(StringIO(text), sep=sep)
                                st.success(f"✅ 偵測到 CSV 資料，已轉換為表格 ({len(parsed_df)} 筆)")
                    except:
                        pass
                
                # Store parsed dataframe if successful
                if parsed_df is not None and not parsed_df.empty:
                    session.set("api_dataframe", parsed_df)
                    st.dataframe(parsed_df.head(5), use_container_width=True)
                else:
                    session.set("api_dataframe", None)
                    st.toast("文字內容已就緒！", icon="✅")
        st.divider()
    
    # 6b. API/URL Data Fetch UI
    elif session.get("data_source") == "api":
        st.markdown("#### 🌐 從 API/URL 擷取資料")
        
        with st.expander("ℹ️ 支援的資料格式與來源", expanded=False):
            st.markdown("""
            **支援格式**: CSV, JSON, Excel (.xlsx)
            
            **常用政府開放資料範例**:
            - 主計總處統計資料庫 (設定 `outmode=8` 輸出 CSV)
            - 政府資料開放平台 (data.gov.tw)
            - 中央氣象署開放資料
            """)
        
        # Preset API options
        preset_option = st.selectbox(
            "選擇預設來源或自訂 URL",
            ["🔗 自訂 URL", "📊 主計總處統計資料庫", "🏛️ 政府資料開放平台"],
            key="preset_api"
        )
        
        if preset_option == "📊 主計總處統計資料庫":
            st.info("💡 請至 [主計總處統計資料庫](https://nstatdb.dgbas.gov.tw) 選擇資料表，點擊「匯出」後複製 CSV 連結")
            api_url = st.text_input("貼上 API 連結", placeholder="https://nstatdb.dgbas.gov.tw/dgbasall/webMain.aspx?...", key="dgbas_url")
        elif preset_option == "🏛️ 政府資料開放平台":
            st.info("💡 請至 [政府資料開放平台](https://data.gov.tw) 選擇資料集，複製 CSV/JSON 下載連結")
            api_url = st.text_input("貼上資料下載連結", placeholder="https://data.gov.tw/dataset/...", key="gov_url")
        else:
            api_url = st.text_input("輸入資料 URL", placeholder="https://example.com/data.csv", key="custom_url")
        
        # Format detection and override
        col_f1, col_f2 = st.columns(2)
        with col_f1:
            data_format = st.selectbox("資料格式", ["自動偵測", "CSV", "JSON", "Excel"], key="data_format")
        with col_f2:
            encoding = st.selectbox("編碼", ["utf-8", "big5", "cp950", "utf-8-sig"], key="encoding")
        
        if st.button("📥 擷取資料", use_container_width=True, type="primary"):
            if api_url:
                with st.spinner("正在從 URL 擷取資料..."):
                    try:
                        import requests
                        from io import StringIO, BytesIO
                        
                        # Fetch data
                        headers = {"User-Agent": "Mozilla/5.0 Document-LLM-Analysis"}
                        response = requests.get(api_url, headers=headers, timeout=30)
                        response.raise_for_status()
                        
                        # Detect format
                        detected_format = data_format
                        if data_format == "自動偵測":
                            content_type = response.headers.get("Content-Type", "").lower()
                            if "csv" in content_type or api_url.endswith(".csv") or "outmode=8" in api_url:
                                detected_format = "CSV"
                            elif "json" in content_type or api_url.endswith(".json") or "/sdmx/" in api_url:
                                detected_format = "JSON"
                            elif "excel" in content_type or api_url.endswith(".xlsx") or api_url.endswith(".xls"):
                                detected_format = "Excel"
                            else:
                                # Check if content looks like JSON
                                try:
                                    response.json()
                                    detected_format = "JSON"
                                except:
                                    detected_format = "CSV"
                        
                        # Parse data
                        api_df = None
                        if detected_format == "CSV":
                            content = response.content.decode(encoding)
                            api_df = pd.read_csv(StringIO(content))
                        elif detected_format == "JSON":
                            json_data = response.json()
                            api_df = parse_json_to_dataframe(json_data)
                        elif detected_format == "Excel":
                            api_df = smart_read_excel(
                                BytesIO(response.content), 
                                header_rows=session.get("excel_header_rows", 1),
                                unmerge=session.get("excel_unmerge", True)
                            )
                        
                        # Store in session
                        if not api_df.empty:
                            session.set("api_dataframe", api_df)
                            session.set("api_source_url", api_url)
                            st.success(f"✅ 成功載入 {len(api_df)} 筆資料 ({len(api_df.columns)} 欄位)")
                            st.dataframe(api_df.head(5), use_container_width=True)
                        else:
                            st.warning("⚠️ 資料為空或格式無法解析")
                            
                    except requests.exceptions.RequestException as e:
                        st.error(f"❌ 網路請求失敗: {e}")
                    except Exception as e:
                        st.error(f"❌ 資料解析失敗: {e}")
            else:
                st.warning("請輸入 URL")
        
        # Show loaded API data
        if session.get("api_dataframe") is not None:
            st.divider()
            st.markdown("**📊 已載入的 API 資料**")
            st.caption(f"來源: {session.get('api_source_url', 'Unknown')}")
            st.dataframe(session.get("api_dataframe").head(10), use_container_width=True)
        
        st.divider()


    # 7. Load Data (if applicable)
    current_path = session.get("current_file_path")
    df = load_data(
        current_path, 
        header_rows=session.get("excel_header_rows", 1),
        unmerge=session.get("excel_unmerge", True)
    ) if current_path else None
    
    # Also check for API-loaded dataframe
    if df is None and session.get("api_dataframe") is not None:
        df = session.get("api_dataframe")
    
    # 8. Route to Mode
    if mode == config.MODE_HELP:
        # Help / Instructions
        help_ui.render()

    elif mode == config.MODE_STATUS:
        # System Status Dashboard
        status_ui.render(provider, model_name, local_url, api_key)
    
    elif mode == config.MODE_CHAT_DIRECT:
        # Direct Chat Testing (Pure LLM conversation without files) - HIGH PRIORITY
        chat_direct_ui.render(provider, model_name, local_url, api_key)

    elif mode == config.MODE_MERGE:
        # Merge UI might handle its own multiple files
        merge_ui.render(provider, model_name, local_url, api_key, context_window=context_window)
        
    elif mode == config.MODE_VALIDATOR:
        # Validator UI
        validator_ui.render(provider, model_name, local_url, api_key, context_window=context_window)
        
    elif mode == config.MODE_STATS:
        # Stats UI needs DataFrame
        stats_ui.render(df, provider, model_name, local_url, api_key, context_window=context_window)
    
    elif mode == config.MODE_DATA_INTERPRET:
        # Data Interpretation UI
        interpret_ui.render(df, provider, model_name, local_url, api_key, context_window=context_window)

    elif mode == config.MODE_REDUNDANCY:
        redundancy_ui.render(provider, model_name, local_url, api_key, context_window=context_window)

    elif mode == config.MODE_COMPARE:
        comparison_ui.render()
        
    elif mode == config.MODE_PREVIEW:
        preview_ui.render(df)
        
    elif mode == config.MODE_SMART_QUERY:
        query_ui.render(df, provider, model_name, local_url, api_key, context_window=context_window)
        
    elif mode == config.MODE_CHAT:
        # Chat Analysis
        analyzer_ui.render(provider, model_name, local_url, api_key, mode=mode, context_window=context_window)
        
    elif mode == config.MODE_REPORT:
        report_ui.render(provider, model_name, local_url, api_key, context_window=context_window)
        
    elif mode == config.MODE_SUMMARY or mode == config.MODE_EXTRACT:
        # Unified Smart Analysis Workspace
        analyzer_ui.render(provider, model_name, local_url, api_key, mode=mode, context_window=context_window)
        
    elif mode == config.MODE_RAG:
        # RAG Q&A
        rag_ui.render(provider, model_name, local_url, api_key, context_window=context_window)
        
    else:
        # Fallback to Analyzer for other text-based modes (Summary, Translate, etc.)
        analyzer_ui.render(provider, model_name, local_url, api_key, mode=mode, context_window=context_window)

if __name__ == "__main__":
    main()
