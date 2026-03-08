import streamlit as st
import difflib
import os
from src.utils import logging

from src.utils import logging, session
from src.components import sidebar
from src.services.llm_service import llm_service

logger = logging.logger

def render(**kwargs):
    """Refer Document Comparison UI"""
    st.header("📝 文件比對工具 (Document Comparison)")
    st.caption("比較兩份文件或文字內容的差異")

    col1, col2 = st.columns(2)
    
    with col1:
        st.subheader("📄 原始文件 (Left)")
        text1 = get_input_content("left")
        
    with col2:
        st.subheader("📄 對照文件 (Right)")
        text2 = get_input_content("right")
        
    st.divider()
    
    if st.button("🔍 開始比對", type="primary", use_container_width=True):
        if not text1 or not text2:
            st.warning("⚠️ 請確保兩邊都有內容")
        else:
            with st.spinner("正在生成比對結果..."):
                try:
                    # Generate HTML diff
                    d = difflib.HtmlDiff(wrapcolumn=80)
                    # splitlines(keepends=True) is important for difflib
                    lines1 = text1.splitlines(keepends=True)
                    lines2 = text2.splitlines(keepends=True)
                    
                    diff_html = d.make_file(lines1, lines2, context=True, numlines=2)
                    
                    # Custom CSS to make it look better in Streamlit
                    custom_css = """
                    <style>
                        table.diff {font-family: monospace; border: medium;}
                        .diff_header {background-color:#e0e0e0}
                        td.diff_header {text-align:right}
                        .diff_next {background-color:#c0c0c0}
                        .diff_add {background-color:#aaffaa}
                        .diff_chg {background-color:#ffff77}
                        .diff_sub {background-color:#ffaaaa}
                        body { overflow: auto; }
                    </style>
                    """
                    
                    # Inject CSS
                    final_html = diff_html.replace("<head>", f"<head>{custom_css}")
                    
                    st.success("✅ 比對完成")
                    st.components.v1.html(final_html, height=800, scrolling=True)
                    
                except Exception as e:
                    logger.error(f"Comparison failed: {e}")
                    st.error(f"比對失敗: {str(e)}")

    st.divider()
    
    # AI Analysis Section
    st.subheader("🤖 AI 實質差異分析")
    
    # LLM Settings (Compact)
    with st.expander("⚙️ 模型設定", expanded=False):
        provider, model_name, api_key, local_url, context_window = sidebar.render_llm_settings(compact=True, key_prefix="compare_ai")
    
    if st.button("🚀 開始 AI 分析 (Analyze Substantive Differences)", use_container_width=True):
        if not text1 or not text2:
            st.warning("⚠️ 請確保兩邊都有內容")
        else:
            with st.spinner("🤖 AI 正在分析實質差異..."):
                try:
                    report = llm_service.compare_documents(
                        text1, text2, 
                        provider=provider, 
                        model_name=model_name, 
                        local_url=local_url,
                        context_window=context_window
                    )
                    st.markdown(report)
                except Exception as e:
                    logger.error(f"AI Analysis failed: {e}")
                    st.error(f"AI 分析失敗: {str(e)}")

def get_input_content(key_suffix):
    """Helper to get content from tab (Upload vs Paste)"""
    tab_paste, tab_upload = st.tabs(["📝 貼上文字", "📁 上傳檔案"])
    
    content = ""
    
    with tab_paste:
        content = st.text_area(
            "輸入文字內容", 
            height=300, 
            key=f"paste_{key_suffix}",
            label_visibility="collapsed"
        )
        
    with tab_upload:
        uploaded_file = st.file_uploader("選擇檔案", key=f"upload_{key_suffix}")
        if uploaded_file:
            try:
                # Try simple decode
                content = uploaded_file.getvalue().decode("utf-8")
            except:
                st.error("無法讀取檔案，請確認是文字檔 (UTF-8)")
                
    return content if content else ""
