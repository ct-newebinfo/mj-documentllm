import streamlit as st
import os
import time
from src.utils import logging
from src.services import llm_service
from src.utils import session

logger = logging.logger

def render(provider: str, model_name: str, local_url: str, api_key: str = None, mode: str = "💬 對話分析", context_window: int = 16384):
    """
    Render Unified Smart Analysis Workspace with Translation & Editing tools.
    Supports single file analysis and multi-file comparison.
    """
    st.subheader(mode)
    
    # 分析模式選擇
    analysis_mode = st.radio(
        "分析模式",
        ["📄 單一文件分析", "📊 雙文件比較分析"],
        horizontal=True,
        key="analyzer_mode"
    )
    
    is_comparison_mode = (analysis_mode == "📊 雙文件比較分析")
    
    # 適用情況說明
    with st.expander("ℹ️ 適用情況說明", expanded=False):
        if is_comparison_mode:
            st.info("""
**📊 雙文件比較模式**

**適用情境**：
- 比較兩個不同計畫的內容差異
- 可行性評估：對照兩個方案的優劣
- 政策比較：分析不同版本或不同部門的提案

**📁 檔案大小建議**：
- 每份文件建議 **< 30 頁** 或 **< 15,000 字元**
- 兩份文件合計不超過 LLM context window 的 70%
- 大型文件請使用「RAG 問答 → 專案模式」

**⚠️ 限制**：
- 超大文件會自動截斷（保留前半部分）
- 無法同時比較 3 份以上文件
            """)
        else:
            st.info("""
**📄 單一文件分析模式**

**資料來源**：載入的單一原始檔案（保留完整上下文）

**✅ 適合任務**：
- 文件摘要、翻譯、風格改寫
- 文字校對與編輯   
- 需要理解「整體脈絡」的分析

**⚠️ 不適合**：
- 跨多文件查詢 → 請用「RAG 問答」
- 找特定條款/數據 → 請用「RAG 問答」
            """)
    
    # 雙文件比較模式 - 上傳第二個文件
    comparison_file_path = None
    comparison_text = None
    
    if is_comparison_mode:
        st.markdown("##### 📁 載入比較文件")
        col_a, col_b = st.columns(2)
        
        with col_a:
            st.markdown("**文件 A（主要分析對象）**")
            path_a = session.get("current_file_path")
            text_a = session.get("pasted_text")
            if path_a:
                st.success(f"✅ 已載入：{os.path.basename(path_a)}")
            elif text_a:
                st.success(f"✅ 已貼上文字 ({len(text_a)} 字)")
            else:
                st.warning("⚠️ 請先在「資料來源」載入文件 A")
        
        with col_b:
            st.markdown("**文件 B（比較對象）**")
            uploaded_b = st.file_uploader(
                "上傳文件 B",
                type=['pdf', 'txt', 'docx'],
                key="comparison_file_uploader"
            )
            
            if uploaded_b:
                # 儲存暫存檔案
                import tempfile
                with tempfile.NamedTemporaryFile(delete=False, suffix=f".{uploaded_b.name.split('.')[-1]}") as tmp:
                    tmp.write(uploaded_b.getvalue())
                    comparison_file_path = tmp.name
                st.success(f"✅ 已載入：{uploaded_b.name}")
                session.set("comparison_file_path", comparison_file_path)
                session.set("comparison_file_name", uploaded_b.name)
            elif session.get("comparison_file_path"):
                comparison_file_path = session.get("comparison_file_path")
                st.success(f"✅ 已載入：{session.get('comparison_file_name', '文件 B')}")
        
        st.divider()
    
    # 1. Expert Toolbox (Consolidated Settings)
    with st.expander("🛠️ 專家工具箱 (分析與編輯參數)", expanded=False):
        t1, t2, t3 = st.tabs(["📝 摘要/萃取", "🌐 翻譯/風格", "✏️ 校對設定"])
        
        with t1:
            col_a, col_b = st.columns(2)
            with col_a:
                s_length = st.select_slider("摘要深度", options=["簡短", "中等", "詳細"], value="中等", key="ws_s_len")
            with col_b:
                s_format = st.radio("摘要格式", ["敘述段落", "條列重點"], horizontal=True, key="ws_s_fmt")
            e_cats = st.multiselect("目標萃取類別", ["日期", "人名", "地點", "金額", "電話", "Email", "公司", "網址"], default=["日期", "金額", "公司"], key="ws_e_cats")
        
        with t2:
            col_c, col_d = st.columns(2)
            with col_c:
                target_lang = st.selectbox("翻譯目標語言", ["中文 → 英文", "英文 → 中文", "中文 → 日文", "日文 → 中文", "中文 → 韓文"], key="ws_t_lang")
            with col_d:
                target_style = st.selectbox("改寫風格", ["正式專業", "輕鬆口語", "學術嚴謹", "簡單易懂", "創意行銷", "新聞報導"], key="ws_t_style")
        
        with t3:
            p_strict = st.radio("校對嚴謹度", ["寬鬆", "標準", "嚴謹"], index=1, horizontal=True, key="ws_p_strict")
            st.caption("💡 嚴謹模式會進行深度語法檢查與詞彙優化建議。")

    # 2. Smart Quick Action Toolbar
    st.markdown("##### ⚡ 智慧分析與編輯指令")
    
    quick_prompt = None
    
    if is_comparison_mode:
        # 比較模式專屬按鈕
        r1_c1, r1_c2, r1_c3, r1_c4 = st.columns(4)
        
        if r1_c1.button("📊 差異對照", use_container_width=True):
            quick_prompt = """請比較文件 A 與文件 B 的內容，產出以下分析：

1. **核心差異對照表**：以 Markdown 表格呈現兩份文件在關鍵面向的差異
2. **主要相同點**：列出兩份文件的共同之處
3. **主要差異點**：詳細說明兩份文件的主要不同
4. **優劣評估**：從客觀角度分析各自的優缺點"""
        
        if r1_c2.button("🎯 可行性比較", use_container_width=True):
            quick_prompt = """請以財政審查的角度，比較文件 A 與文件 B 的可行性：

## 比較分析
| 評估面向 | 文件 A | 文件 B | 比較結論 |
|---------|--------|--------|---------|
| 政策可行性 | ... | ... | ... |
| 技術可行性 | ... | ... | ... |
| 財務可行性 | ... | ... | ... |
| 執行風險 | ... | ... | ... |

## 綜合評估
- 哪個方案較具可行性？
- 各自需要補強的面向為何？
- 審查建議（支持/有條件支持/需補充說明）"""
        
        if r1_c3.button("💰 預算比較", use_container_width=True):
            quick_prompt = """請比較文件 A 與文件 B 的預算與財務規劃：

1. **預算規模對比**：總經費、年度分配、項目構成
2. **成本效益比較**：預期效益與投入成本的比值
3. **財源籌措**：財源穩定性與可行性比較
4. **風險評估**：財務風險高低對比
5. **建議**：從財政角度的審查建議"""
        
        if r1_c4.button("📈 KPI 比較", use_container_width=True):
            quick_prompt = """請比較文件 A 與文件 B 的績效指標設計：

1. **KPI 清單對照**：列出兩份文件的績效指標
2. **指標品質評估**：SMART 原則檢視
3. **目標對應性**：指標能否有效衡量目標
4. **可衡量性**：數據可得性與追蹤難易度
5. **改善建議**：各自 KPI 設計的優化方向"""
        
        # Row 2
        r2_c1, r2_c2, r2_c3, r2_c4 = st.columns(4)
        
        if r2_c1.button("📝 摘要比較", use_container_width=True):
            quick_prompt = "請分別為文件 A 和文件 B 撰寫摘要（各約 300 字），並在最後對比兩者的核心差異。"
        
        if r2_c2.button("🧹 清除紀錄", use_container_width=True):
            session.set("messages", [])
            session.set("comparison_file_path", None)
            session.set("comparison_file_name", None)
            st.rerun()
        
        r2_c3.empty()
        r2_c4.empty()
    else:
        # 單一文件模式 - 原有按鈕
        r1_c1, r1_c2, r1_c3, r1_c4 = st.columns(4)
        
        if r1_c1.button("📝 一鍵摘要", use_container_width=True):
            len_map = {"簡短": "150 字", "中等": "400 字", "詳細": "800 字以上"}
            fmt_map = {"敘述段落": "完整段落形式", "條列重點": "條列式重點整理，並按主題分類"}
            quick_prompt = f"請針對資料生成約 {len_map[s_length]} 的摘要。格式：{fmt_map[s_format]}。"
        
        if r1_c2.button("🔍 數據萃取", use_container_width=True):
            cat_str = "、".join(e_cats) if e_cats else "重要數據"
            quick_prompt = f"請精準萃取資訊：{cat_str}。請以 Markdown 表格呈現。"
            
        if r1_c3.button("🌐 快速翻譯", use_container_width=True):
            quick_prompt = f"請將資料內容進行翻譯。方向：{target_lang}。請直接輸出翻譯結果。"
            
        if r1_c4.button("🎨 風格改寫", use_container_width=True):
            quick_prompt = f"請將內容改寫為「{target_style}」風格。保持原意，但調整語氣與措辭。"

        # Row 2: Maintenance
        r2_c1, r2_c2, r2_c3, r2_c4 = st.columns(4)
        if r2_c1.button("✏️ 文字校對", use_container_width=True):
            quick_prompt = f"請校對內容（嚴謹度：{p_strict}）。請列出問題與建議，並提供修正後版本。"
            
        if r2_c2.button("💡 深度洞察", use_container_width=True):
            quick_prompt = "深度分析內容，指出趨勢、風險，並從政策與營運面向提供具體建議。"
            
        if r2_c3.button("🧹 清除紀錄", use_container_width=True):
            session.set("messages", [])
            st.rerun()
        
        r2_c4.empty()

    st.divider()

    # 3. Display Chat History
    messages = session.get("messages", [])
    chat_container = st.container()
    with chat_container:
        for message in messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

    # 4. Chat Input & AI Logic
    user_input = st.chat_input("請針對文件提議或對話...")
    active_prompt = user_input or quick_prompt
    
    if active_prompt:
        with st.chat_message("user"): st.markdown(active_prompt)
        messages.append({"role": "user", "content": active_prompt})
        session.set("messages", messages)

        with st.chat_message("assistant"):
            llm = llm_service.LLMService()
            llm.env_api_key = api_key
            path = session.get("current_file_path")
            text = session.get("pasted_text")
            
            # === 統一檔案讀取邏輯 (帶進度條) ===
            def read_file_with_progress(file_path, file_label="文件"):
                """帶進度條的文件讀取"""
                if not file_path or not os.path.exists(file_path):
                    return ""
                
                file_size = os.path.getsize(file_path)
                ext = os.path.splitext(file_path)[1].lower()
                
                # 建立進度顯示容器
                progress_container = st.empty()
                
                # Checks for cache
                cache_key = f"file_cache_{file_path}_{os.path.getmtime(file_path)}"
                if cache_key in st.session_state:
                    return st.session_state[cache_key]

                try:
                    # 門檻設為 0.5MB，確保中型文件也有進度回饋
                    if file_size > 0.5 * 1024 * 1024 and ext in ['.docx', '.doc', '.pdf']:
                        with progress_container.container():
                            st.info(f"📄 正在讀取 {file_label} ({file_size / 1024 / 1024:.1f}MB)...")
                            progress_bar = st.progress(0)
                            status_text = st.empty()
                            
                            def update_progress(current, total, message):
                                if total > 0:
                                    progress_bar.progress(min(current / total, 1.0))
                                status_text.text(f"{message} ({int(current/total*100)}%)")
                            
                            # 使用進階讀取方法
                            if ext in ['.docx', '.doc']:
                                content = llm.extract_text_from_word_with_progress(
                                    file_path,
                                    max_paragraphs=None,
                                    progress_callback=update_progress
                                )
                            elif ext == '.pdf':
                                content = llm.extract_text_from_pdf_with_progress(
                                    file_path,
                                    max_pages=None,
                                    progress_callback=update_progress
                                )
                            else:
                                content = llm._read_file_content(file_path)
                            
                            progress_bar.progress(100)
                            status_text.text("讀取完成！")
                            time.sleep(0.5) # 讓使用者看到完成狀態
                        
                        progress_container.empty() # 清除進度條
                        # Store in cache
                        st.session_state[cache_key] = content
                        return content
                    else:
                        # 小型文件或不支援進度的格式
                        with progress_container.container():
                            # 仍顯示簡單狀態，避免畫面凍結感
                            st.text(f"📖 讀取 {file_label}中...")
                            content = llm._read_file_content(file_path)
                        progress_container.empty()
                        # Store in cache
                        st.session_state[cache_key] = content
                        return content

                except Exception as e:
                    progress_container.empty()
                    st.error(f"❌ {file_label}讀取失敗: {str(e)}")
                    return ""

            # 1. 讀取內容 (在 spinner 之外執行，確保進度條可見)
            content_a = ""
            content_b = ""
            
            if is_comparison_mode:
                comparison_path = session.get("comparison_file_path")
                
                if path:
                    content_a = read_file_with_progress(path, "文件 A")
                elif text:
                    content_a = text
                    
                if comparison_path:
                    content_b = read_file_with_progress(comparison_path, "文件 B")
                    
                if not content_a:
                    st.error("⚠️ 請先載入文件 A")
                    st.stop()
                if not content_b:
                    st.error("⚠️ 請上傳文件 B")
                    st.stop()
                    
            else:
                # 單一文件模式
                if path:
                    content_a = read_file_with_progress(path, "文件")
                elif text:
                    content_a = text
                else:
                    st.warning("⚠️ 請先載入資料源")
                    st.stop()
            
            # 2. 執行 AI 分析
            with st.spinner("🤖 AI 正在深入分析中，請稍候..."):
                try:
                    if is_comparison_mode:
                        # 截斷以適應 context window
                        max_per_doc = int(context_window * 0.4 * 4) 
                        if len(content_a) > max_per_doc:
                            content_a = content_a[:max_per_doc] + "\n\n[...文件 A 已截斷...]"
                        if len(content_b) > max_per_doc:
                            content_b = content_b[:max_per_doc] + "\n\n[...文件 B 已截斷...]"
                        
                        combined_prompt = f"""以下是兩份需要比較的文件：
    
=== 文件 A ===
{content_a}
    
=== 文件 B ===
{content_b}
    
---
**使用者請求**：
{active_prompt}"""
                        
                        # 策略檢查與提示
                        strat, limit = llm.check_content_strategy(combined_prompt, context_window)
                        if strat == "map_reduce":
                            st.info(f"ℹ️ 內容總量較大 (超過 {limit} 字元)，系統將自動啟用「分段處理模式 (Map-Reduce)」以確保分析完整性。這可能需要較長時間，請耐心等候。")

                        response = llm.analyze_text(
                            combined_prompt, 
                            "請根據上述兩份文件進行分析", 
                            provider, model_name, local_url, 
                            context_window=context_window
                        )
                    else:
                        # 單一文件
                        # 策略檢查與提示
                        strat, limit = llm.check_content_strategy(content_a, context_window)
                        if strat == "map_reduce":
                            st.info(f"ℹ️ 文件內容較長 (超過 {limit} 字元)，系統將自動啟用「分段處理模式 (Map-Reduce)」以確保分析完整性。這可能需要較長時間，請耐心等候。")

                        response = llm.analyze_text(
                            content_a, 
                            active_prompt, 
                            provider, model_name, local_url, 
                            context_window=context_window, 
                            # Map-Reduce 模式下不支援 stream，analyze_text 內部會處理
                            stream=(strat == "one_pass") 
                        )
                    
                    # 處理回應顯示
                    import types
                    if isinstance(response, types.GeneratorType):
                        response_container = st.empty()
                        full_response = st.write_stream(response)
                        response = full_response
                    else:
                        st.markdown(response)
                        
                except Exception as e:
                    st.error(f"分析過程發生錯誤: {str(e)}")
                    response = f"分析失敗: {str(e)}"
                    
            # 儲存與重新整理
            messages.append({"role": "assistant", "content": response})
            session.set("messages", messages)
            st.rerun()

    # 5. Export Utility
    if messages:
        st.divider()
        with st.expander("📥 匯出紀錄"):
            md_content = f"# 智慧分析紀錄 - {mode}\n\n"
            for msg in messages:
                role = "👤 使用者" if msg["role"] == "user" else "🤖 AI 助理"
                md_content += f"### {role}\n{msg['content']}\n\n---\n\n"
            st.download_button(label="📁 下載對話紀錄 (.md)", data=md_content, file_name=f"Analysis_{mode}.md", mime="text/markdown", use_container_width=True)
