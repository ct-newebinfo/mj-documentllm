import streamlit as st
import pandas as pd
from src.utils import logging
from src.services import llm_service
from src.utils import session
from src.utils.report_exporter import generate_html_report, generate_markdown_report
from datetime import datetime
import re
import json
import io
import contextlib
from contextlib import redirect_stdout
import traceback
import ast
import numpy as np

logger = logging.logger

def render(df: pd.DataFrame, provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """
    Render a specialized UI for Natural Language to Pandas queries.
    """
    st.subheader("💬 智慧數據查詢 (Smart Query)")
    
    if df is None or df.empty:
        st.warning("⚠️ 此功能需要先載入結構化數據 (Excel/CSV)。")
        return

    st.markdown("""
    💡 **如何提問？**
    您可以嘗試問一些關於數據的問題，例如：
    - 「幫我計算各月份的總支出是多少？」
    - 「列出福利標籤為『低收入戶』的前 10 位領取者。」
    - 「找出 2023 年中，補助金額最高的 3 個縣市。」
    """)

    # 1. Query Input
    col_input, col_unit = st.columns([4, 1])
    query = col_input.text_input("📝 請輸入您的查詢問題：", placeholder="例如：計算各縣市的平均補助金額...")
    currency_unit = col_unit.selectbox("💰 金額單位", ["元", "千元", "萬元", "百萬元", "億元"], index=0)
    
    if st.button("🚀 生成查詢程式碼", type="primary", use_container_width=True):
        if not query:
            st.warning("請先輸入問題")
        else:
            with st.spinner("AI 正在分析數據結構並撰寫查詢程式碼..."):
                llm = llm_service.LLMService()
                llm.env_api_key = api_key
                
                # Prepare data context with more detail
                # Get column info + some unique values for categorical columns
                col_details = []
                # Semantic mapping: search for query keywords in categorical columns
                semantic_matches = []
                keywords = [k.strip() for k in re.split(r'[ ,，。！？、]', query) if len(k.strip()) >= 2]
                
                for col in df.columns:
                    col_data = df[col]
                    if isinstance(col_data, pd.DataFrame):
                        col_data = col_data.iloc[:, 0]
                    
                    col_type = str(col_data.dtype)
                    if col_data.dtype == 'object':
                        # Semantic search
                        unique_vals = col_data.dropna().unique()
                        for kw in keywords:
                            # partial match
                            matches = [str(v) for v in unique_vals if kw in str(v)]
                            if matches:
                                semantic_matches.append(f"💡 關鍵字 '{kw}' 在 '{col}' 欄位中匹配到: {list(set(matches[:5]))}")
                        
                        if len(unique_vals) <= 10:
                            details = f"{col_type}, unique values: {list(unique_vals)}"
                        else:
                            details = f"{col_type}, sample values: {list(unique_vals[:5])}..."
                    elif 'int' in col_type or 'float' in col_type:
                        details = f"{col_type}, range: [{col_data.min()}, {col_data.max()}]"
                    else:
                        details = col_type
                    col_details.append(f"- {col}: {details}")
                
                cols_info = "\n".join(col_details)
                if semantic_matches:
                    cols_info += "\n\n【語意匹配發現】\n" + "\n".join(semantic_matches)
                
                sample_data = df.head(5).to_markdown() # Increase sample size to 5 for better context
                
                # Generate Query
                code_response = llm.generate_pandas_query(
                    question=query,
                    columns_info=cols_info,
                    sample_data=sample_data,
                    unit=currency_unit,
                    provider=provider,
                    model_name=model_name,
                    local_url=local_url,
                    context_window=context_window
                )
                
                # Extract code from Markdown
                code_match = re.search(r'```python\n(.*?)\n```', code_response, re.DOTALL)
                if code_match:
                    python_code = code_match.group(1)
                    
                    # Store generated code in session for editing
                    st.session_state.generated_code = python_code

    # Show editable code if generated
    if "generated_code" in st.session_state and st.session_state.generated_code:
        st.markdown("#### 💻 AI 生成的分析程式碼 (可編輯)")
        edited_code = st.text_area(
            "程式碼編輯區",
            value=st.session_state.generated_code,
            height=350,
            key="code_editor",
            label_visibility="collapsed"
        )
        
        col_check, col_exec, col_clear = st.columns([1.5, 2.5, 1])
        check_btn = col_check.button("🔍 檢查語法", use_container_width=True)
        execute_btn = col_exec.button("▶️ 執行程式碼", use_container_width=True, type="primary")
        if col_clear.button("🗑️ 清除", use_container_width=True):
            for key in ["generated_code", "query_result", "query_result_df", "query_output", "query_interpretation", "syntax_ok"]:
                if key in st.session_state:
                    del st.session_state[key]
            st.rerun()
        
        # Syntax check function
        def check_python_syntax(code):
            """Check Python code syntax and return (is_valid, error_message)"""
            try:
                ast.parse(code)
                return True, None
            except SyntaxError as e:
                error_line = e.lineno
                error_msg = e.msg
                # Get the problematic line
                lines = code.split('\n')
                if error_line and error_line <= len(lines):
                    problem_line = lines[error_line - 1]
                    return False, f"**第 {error_line} 行語法錯誤**: {error_msg}\n```python\n{problem_line}\n```"
                return False, f"語法錯誤: {error_msg}"
        
        # Run syntax check
        if check_btn:
            is_valid, error = check_python_syntax(edited_code)
            if is_valid:
                st.success("✅ 語法檢查通過！程式碼格式正確。")
                st.session_state.syntax_ok = True
            else:
                st.error(f"❌ 語法錯誤")
                st.markdown(error)
                st.session_state.syntax_ok = False
        
        if execute_btn:
            python_code = edited_code
            
            # Pre-check syntax before execution
            is_valid, error = check_python_syntax(python_code)
            if not is_valid:
                st.error("❌ 程式碼有語法錯誤，請先修正：")
                st.markdown(error)
            else:
                try:
                    # Safety context for exec
                    local_vars = {"df": df.copy(), "pd": pd, "np": np}
                    # Capture stdout for print statements
                    f = io.StringIO()
                    with redirect_stdout(f):
                        exec(python_code, {"pd": pd, "np": np}, local_vars)
                
                    output = f.getvalue()
                
                    # Store results in session state
                    if "result" in local_vars:
                        res = local_vars["result"]
                        if isinstance(res, (pd.DataFrame, pd.Series)):
                            st.session_state.query_result_df = res
                            st.session_state.query_result = res.to_markdown() if hasattr(res, 'to_markdown') else str(res)
                        else:
                            st.session_state.query_result_df = None
                            st.session_state.query_result = str(res)
                    elif output:
                        st.session_state.query_result_df = None
                        st.session_state.query_output = output
                        st.session_state.query_result = output
                    else:
                        st.session_state.query_result = "執行成功但無特定輸出。"
                    
                    # Clear any previous interpretation
                    st.session_state.query_interpretation = None
                    # Clear any previous error
                    if "last_error" in st.session_state:
                        del st.session_state.last_error
                            
                except Exception as e:
                    error_msg = traceback.format_exc()
                    st.error(f"❌ 程式碼執行出錯：{str(e)}")
                    st.session_state.last_error = error_msg
                    st.exception(e)
                    
                    if st.button("🪄 AI 自動修正程式碼", use_container_width=True):
                        with st.spinner("AI 正在診斷並修正錯誤..."):
                            fix_llm = llm_service.LLMService()
                            fix_llm.env_api_key = api_key
                            fixed_code_raw = fix_llm.fix_pandas_query(
                                original_code=python_code,
                                error_message=error_msg,
                                question=query,
                                columns_info=cols_info,
                                unit=currency_unit,
                                provider=provider,
                                model_name=model_name,
                                local_url=local_url,
                                context_window=context_window
                            )
                            # Extract code
                            code_match = re.search(r'```python\n(.*?)\n```', fixed_code_raw, re.DOTALL)
                            if code_match:
                                st.session_state.generated_code = code_match.group(1)
                                st.success("✅ AI 已提出修正建議！請查看上方編輯區並再次執行。")
                                st.rerun()
                            else:
                                st.warning("AI 無法提出有效的修正建議。")
                                st.markdown(fixed_code_raw)
                    
                    st.info("💡 您也可以直接修改上方程式碼，修正錯誤後再點擊「執行程式碼」")
        
        # Display stored results
        if st.session_state.get("query_result"):
            st.markdown("#### 📊 查詢結果")
            if st.session_state.get("query_result_df") is not None:
                st.dataframe(st.session_state.query_result_df, use_container_width=True)
            elif st.session_state.get("query_output"):
                st.text(st.session_state.query_output)
            else:
                st.write(st.session_state.query_result)
            
            # AI Interpretation button
            if st.button("🧐 AI 解讀分析結果", use_container_width=True):
                with st.spinner("正在解讀數據背後的意涵..."):
                    llm = llm_service.LLMService()
                    llm.env_api_key = api_key
                    st.session_state.query_interpretation = llm.interpret_results(
                        question=query if query else "分析結果",
                        results_summary=st.session_state.query_result,
                        unit=currency_unit,
                        provider=provider,
                        model_name=model_name,
                        local_url=local_url,
                        context_window=context_window
                    )
            
            # Display stored interpretation
            if st.session_state.get("query_interpretation"):
                st.divider()
                st.markdown("#### 🧐 AI 解讀分析")
                st.markdown(st.session_state.query_interpretation)

                # 📄 Report Export Section
                st.divider()
                st.markdown("#### 📄 報告匯出")
                exp_col1, exp_col2 = st.columns(2)
                
                # Prepare content for report
                report_title = f"智慧查詢分析報告 - {query[:20]}..." if query else "智慧查詢分析報告"
                full_content = f"### 📝 原始問題\n{query}\n\n"
                
                if st.session_state.get("query_result"):
                    full_content += f"### 📊 數據結果\n{st.session_state.query_result}\n\n"
                
                full_content += f"### 🧐 AI 深度解讀\n{st.session_state.query_interpretation}"
                
                with exp_col1:
                    html_report = generate_html_report(report_title, full_content)
                    st.download_button(
                        "📄 匯出 HTML 報告",
                        html_report,
                        file_name=f"smart_query_{datetime.now().strftime('%Y%m%d_%H%M')}.html",
                        mime="text/html",
                        use_container_width=True,
                        key="dl_html_query"
                    )
                with exp_col2:
                    md_report = generate_markdown_report(report_title, full_content)
                    st.download_button(
                        "📝 匯出 Markdown",
                        md_report,
                        file_name=f"smart_query_{datetime.now().strftime('%Y%m%d_%H%M')}.md",
                        mime="text/markdown",
                        use_container_width=True,
                        key="dl_md_query"
                    )


    # 3. Batch Auto-Report Section
    st.divider()
    with st.expander("🚀 批次自動報告產生器 (Batch Report Builder)", expanded=False):
        st.markdown("""
        此功能會自動針對多個欄位進行循環分析，並彙整成一份完整的報告。
        """)
        
        batch_col1, batch_col2 = st.columns(2)
        with batch_col1:
            cat_cols_list = []
            for col in df.columns:
                try:
                    col_data = df[col]
                    if isinstance(col_data, pd.DataFrame):
                        col_data = col_data.iloc[:, 0]
                    if col_data.dtype == 'object':
                        cat_cols_list.append(col)
                except:
                    pass
            
            cat_cols = st.multiselect(
                "🗂️ 分類欄位 (用於分組)",
                options=cat_cols_list,
                placeholder="選取分類項..."
            )
        with batch_col2:
            num_cols_list = []
            for col in df.columns:
                try:
                    col_data = df[col]
                    if isinstance(col_data, pd.DataFrame):
                        col_data = col_data.iloc[:, 0]
                    if 'int' in str(col_data.dtype) or 'float' in str(col_data.dtype):
                        num_cols_list.append(col)
                except:
                    pass
            
            num_cols = st.multiselect(
                "📈 數值指標 (用於計算)",
                options=num_cols_list,
                placeholder="選取數值項..."
            )
        
        if st.button("🪄 一鍵生成完整分析報告", type="primary", use_container_width=True):
            if not cat_cols or not num_cols:
                st.warning("請至少選擇一個分類欄位與一個數值指標。")
            else:
                progress_bar = st.progress(0)
                status_text = st.empty()
                
                batch_results = []
                total_steps = len(cat_cols) * len(num_cols)
                current_step = 0
                
                llm = llm_service.LLMService()
                llm.env_api_key = api_key
                
                # Full content for report
                full_report_md = f"# 🚀 智慧批次分析完整報告\n\n> 生成時間：{datetime.now().strftime('%Y-%m-%d %H:%M')}\n\n---\n\n"
                
                for cat in cat_cols:
                    for num in num_cols:
                        current_step += 1
                        progress = current_step / total_steps
                        status_text.text(f"正在分析: {cat} vs {num} ({current_step}/{total_steps})")
                        progress_bar.progress(progress)
                        
                        # Generate simple batch query
                        batch_query = f"請針對 '{cat}' 進行分組，計算 '{num}' 的總和、平均值與筆數，並依據總和降序排列。"
                        
                        # Execute logic simplified for batch
                        try:
                            # Use simple aggregation instead of full LLM code gen for speed/stability in batch
                            # but we still want AI to interpret.
                            res_df = df.groupby(cat)[num].agg(['sum', 'mean', 'count']).reset_index()
                            res_df = res_df.sort_values(by='sum', ascending=False).head(20)
                            
                            res_md = res_df.to_markdown()
                            
                            # AI Interpretation for this specific batch
                            interpretation = llm.interpret_results(
                                question=batch_query,
                                results_summary=res_md,
                                unit=currency_unit,
                                provider=provider,
                                model_name=model_name,
                                local_url=local_url,
                                context_window=context_window
                            )
                            
                            batch_results.append({
                                "cat": cat,
                                "num": num,
                                "data": res_df,
                                "interpretation": interpretation
                            })
                            
                            # Update full report
                            full_report_md += f"## 📊 分析維度：{cat} vs {num}\n\n"
                            full_report_md += f"#### 數據結果\n{res_md}\n\n"
                            full_report_md += f"#### AI 深度解讀\n{interpretation}\n\n"
                            full_report_md += "---\n\n"
                            
                        except Exception as e:
                            logger.error(f"Batch analysis error for {cat}/{num}: {e}")
                            continue
                
                status_text.success("✅ 批次分析完成！")
                st.session_state.batch_report_content = full_report_md
                
        if st.session_state.get("batch_report_content"):
            st.markdown("### 📄 批次報告預覽")
            st.markdown(st.session_state.batch_report_content[:2000] + "..." if len(st.session_state.batch_report_content) > 2000 else st.session_state.batch_report_content)
            
            b_col1, b_col2 = st.columns(2)
            with b_col1:
                html_report = generate_html_report("批次自動分析報告", st.session_state.batch_report_content)
                st.download_button(
                    "📄 匯出完整 HTML 報告",
                    html_report,
                    file_name=f"batch_report_{datetime.now().strftime('%Y%m%d_%H%M')}.html",
                    mime="text/html",
                    use_container_width=True
                )
            with b_col2:
                md_report = generate_markdown_report("批次自動分析報告", st.session_state.batch_report_content)
                st.download_button(
                    "📝 匯出完整 Markdown",
                    md_report,
                    file_name=f"batch_report_{datetime.now().strftime('%Y%m%d_%H%M')}.md",
                    mime="text/markdown",
                    use_container_width=True
                )

    # 4. Suggestions
    if not query:
        st.divider()
        if st.button("🪄 自動生成分析建議"):
            with st.spinner("AI 正在發想可能的分析面向..."):
                llm = llm_service.LLMService()
                llm.env_api_key = api_key
                cols_info = str(df.dtypes)
                sample_data = df.head(3).to_markdown()
                
                suggestions_json = llm.suggest_analysis(cols_info, sample_data, provider, model_name, local_url, context_window=context_window)
                
                import json
                try:
                    # Clean the response if AI added extra text
                    clean_json = re.search(r'\[.*\]', suggestions_json, re.DOTALL).group()
                    suggestions = json.loads(clean_json)
                    
                    st.markdown("#### 💡 推薦分析面向")
                    for sug in suggestions:
                        with st.expander(f"📌 {sug.get('title', '分析建議')}", expanded=False):
                            st.write(f"**意義**：{sug.get('significance', '')}")
                            st.write(f"**推薦問題**：`{sug.get('question', '')}`")
                            if st.button(f"嘗試「{sug.get('title')}」", key=sug.get('title')):
                                # In a real implementation we might want to set the query input and rerun
                                st.info(f"請複製上方問題並貼入輸入框開始分析。")
                except:
                    st.markdown(suggestions_json)
