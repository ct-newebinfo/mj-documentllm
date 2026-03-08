import streamlit as st
import pandas as pd
from src.utils import logging
from src.services import excel_service
from src.services import llm_service
from src.utils import config
from src.utils import session

logger = logging.logger

def render(df: pd.DataFrame, provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """
    Render Excel Validator UI.
    """
    st.subheader("📐 Excel 數值驗算 (Validator)")

    if df is None:
        st.warning("請先上傳並預覽 Excel 檔案")
        return

    tabs = st.tabs(["基礎驗算", "AI 輔助診斷"])

    with tabs[0]:
        st.markdown("#### 設定驗算規則")
        
        v_mode = st.selectbox(
            "驗算模式",
            ["Keyword Grouping (Vertical)", "Keyword Grouping (Horizontal)", "Indentation Hierarchy", "Manual (A+B=C)"],
            index=0
        )
        
        validator = None
        
        # Validation Logic Container
        if st.button("▶️ 執行驗算", type="primary"):
            try:
                # Initialize validator with full grid
                # Note: validator expects list of lists (grid)
                # We need to read the raw file again properly to get the 'grid' structure 
                # or convert df BUT df might miss headers/structure.
                # Ideally read via openpyxl in service.
                # For now let's use the current file path
                
                path = session.get("current_file_path")
                if not path:
                    st.error("找不到檔案路徑")
                    return

                # Load raw data via helper
                # We need a helper in excel_service to get grid, let's assume one exists or we create a simple one here
                # accessing private method for now or importing openpyxl
                import openpyxl
                wb = openpyxl.load_workbook(path, data_only=True)
                ws = wb.active # active sheet
                grid = list(ws.values) # list of tuples
                grid = [list(row) for row in grid] # list of lists
                
                # Setup Validator
                # Hardcoded defaults for now, should be inputs
                h_row_idx = 1 # 0-based, row 2
                start_col = 0
                
                val_engine = excel_service.ExcelValidator(grid, h_row_idx, start_col)
                
                # Execute based on mode
                if "Vertical" in v_mode:
                    val_engine.validate_vertical_group(0, ["小計", "總計"], [])
                elif "Indentation" in v_mode:
                    val_engine.validate_vertical_indent(0)
                # ... add other modes ...
                
                # Summary
                summary = val_engine.get_error_summary()
                
                if not summary:
                    st.success("✅ 驗算通過：未發現數值錯誤")
                    session.set("validator_state", {"errors": [], "summary": "No errors"})
                else:
                    st.error(f"❌ 發現 {len(summary)} 個錯誤")
                    st.table(summary)
                    session.set("validator_state", {"errors": summary, "grid": grid})
                    
            except Exception as e:
                st.error(f"驗算發生錯誤: {e}")

    with tabs[1]:
        st.markdown("#### 🤖 AI 錯誤診斷")
        val_state = session.get("validator_state", {})
        errors = val_state.get("errors", [])
        
        if not errors:
            st.info("請先執行驗算，若有錯誤將顯示於此")
        else:
            if st.button("讓 AI 分析錯誤原因"):
                with st.spinner("AI 正在分析錯誤..."):
                    llm = llm_service.LLMService()
                    llm.env_api_key = api_key
                    
                    # Construct Prompt
                    error_text = "\n".join([str(e) for e in errors[:10]]) # limit to first 10
                    prompt = f"""
                    Excel 驗算發現以下錯誤：
                    {error_text}
                    
                    請分析可能的原因（例如：公式漏算、層級錯誤、正負號問題）。
                    """
                    
                    analysis = llm.analyze_text(
                        text_content="",
                        user_instruction=prompt,
                        provider=provider,
                        model_name=model_name,
                        local_url=local_url,
                        context_window=context_window
                    )
                    st.markdown(analysis)
