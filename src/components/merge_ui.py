import streamlit as st
import os
import pandas as pd
from src.utils import logging
from src.services import excel_service
from src.utils import config
from src.utils import session

logger = logging.logger

def render(provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """
    Render Excel Multi-Merge UI.
    """
    st.subheader("📊 Excel 多檔彙總 (Multi-Merge)")
    
    # Check uploads
    uploaded_files = []
    # In sidebar we stored file names in session.get("uploaded_files") (list of paths ideally)
    # But sidebar logic might need adjustment to handle multiple file objects properly for processing.
    # For now let's rely on 'uploaded_files' being list of actual file objects if passed, 
    # OR we read from config.DATA_DIR based on session info.
    
    # Re-scan data dir or rely on session
    # Simpler: just list files in data dir since we might have just uploaded them
    if os.path.exists(config.DATA_DIR):
        all_files = [os.path.join(config.DATA_DIR, f) for f in os.listdir(config.DATA_DIR) 
                    if f.endswith(('.xlsx', '.xls')) and not f.startswith('~$')]
        uploaded_files = all_files
    
    if not uploaded_files:
        st.info("請先在左側上傳多個 Excel 檔案")
        return

    st.success(f"已偵測到 {len(uploaded_files)} 個 Excel 檔案")

    with st.expander("⚙️ 彙總設定", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            header_rows = st.number_input("標題列數 (Header Rows)", min_value=1, value=2)
            key_col_idx = st.number_input("鍵值欄位索引 (Key Column Index, 0-based)", min_value=0, value=0)
            
        with col2:
            range_str = st.text_input("讀取範圍 (e.g., A4:I38)", value="A4:I38")
            val_col_indices_str = st.text_input("數值欄位索引 (逗號分隔)", value="1,2,3")
            
        val_col_indices = [int(x.strip()) for x in val_col_indices_str.split(",") if x.strip().isdigit()]
        
        st.caption("進階設定")
        c3, c4 = st.columns(2)
        with c3:
            is_transpose = st.checkbox("是否轉置 (Transpose)?", value=False)
        with c4:
            transpose_key_idx = st.number_input("轉置後鍵值列索引", min_value=0, value=0) if is_transpose else None

    if st.button("🚀 開始彙總", type="primary"):
        with st.spinner("正在進行 Excel 彙總..."):
            try:
                # Prepare file list for processor: [(path, sheet_name), ...]
                # Default to first sheet for now
                files_to_process = []
                for p in uploaded_files:
                    # simplistic: try to read sheet names? or just use index 0
                    # The original code implied iterating sheets or specifying them.
                    # We will assume first sheet for all for simplicity or 'Sheet1'
                    # Better: excel_service could handle getting sheet names
                    files_to_process.append((p, 0)) 

                engine = excel_service.ExcelMergeEngine()
                
                # Check for template usage (optional feature not fully visible in snippet but good to have)
                # ... skipping template logic for manual mode ...

                merged_df = engine.process_merge(
                    files=files_to_process,
                    range_str=range_str,
                    header_rows=header_rows,
                    key_col_idx=key_col_idx,
                    val_col_indices=val_col_indices,
                    is_transpose=is_transpose,
                    transpose_key_idx=transpose_key_idx
                )
                
                if not merged_df.empty:
                    st.session_state.processing_result = merged_df
                    st.success("✅ 彙總完成！")
                else:
                    st.warning("⚠️ 彙總結果為空，請檢查範圍設定")

            except Exception as e:
                logger.error(f"Merge error: {e}")
                st.error(f"❌ 彙總失敗: {e}")

    # Display Result
    if isinstance(st.session_state.processing_result, pd.DataFrame):
        st.divider()
        st.markdown(f"#### 📄 彙總結果 ({len(st.session_state.processing_result)} 筆)")
        st.dataframe(st.session_state.processing_result, use_container_width=True)
        
        # Download
        csv = st.session_state.processing_result.to_csv(index=False).encode('utf-8')
        st.download_button(
            "📥 下載 CSV",
            csv,
            "merged_result.csv",
            "text/csv",
            key='download-csv'
        )
