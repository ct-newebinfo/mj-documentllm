"""
RAG UI Component - 用戶中心化進階文件問答介面
採用 Tab 結構分離「管理」與「問答」工作流,提供美觀且直覺的體驗。
"""

import json
import os

import streamlit as st
from src.services import project_manager, rag_service
from src.services.document_metadata_service import document_metadata_service
from src.services.searxng_service import searxng_service
from src.utils import logging, session

logger = logging.logger

def render(provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """Render customer-centric RAG interface with Tab structure."""
    
    # Initialize services
    rag = rag_service.rag_service
    pm = project_manager.project_manager
    
    # 1. Header with custom styling (Richmond Aesthetics)
    st.markdown("""
        <div style='display: flex; align-items: center; gap: 1rem; margin-bottom: 2rem;'>
            <h1 style='margin: 0; font-size: 2.2rem; background: linear-gradient(135deg, #4f46e5 0%, #7c3aed 100%); -webkit-background-clip: text; -webkit-text-fill-color: transparent;'>
                🔍 RAG Intelligence Agent
            </h1>
        </div>
    """, unsafe_allow_html=True)
    
    # Get indexed documents (with caching)
    if 'indexed_docs_cache' not in st.session_state or st.session_state.get('refresh_docs', False):
        indexed_docs = rag.list_indexed_documents()
        st.session_state['indexed_docs_cache'] = indexed_docs
        st.session_state['refresh_docs'] = False
    else:
        indexed_docs = st.session_state['indexed_docs_cache']
    
    # 2. Main Tabbed Layout
    tab_chat, tab_data, tab_projects = st.tabs(["💬 智能問答", "📄 資料中心", "📁 專案管理"])
    
    # --- Tab 1: Smart Chat ---
    with tab_chat:
        render_chat_tab(indexed_docs, provider, model_name, local_url, api_key, context_window=context_window)
        
    # --- Tab 2: Data Center ---
    with tab_data:
        render_data_tab(indexed_docs)
        
    # --- Tab 3: Projects ---
    with tab_projects:
        render_projects_tab(indexed_docs)

def render_chat_tab(indexed_docs, provider, model_name, local_url, api_key, context_window: int = 16384):
    """Render the immersive chat interface."""
    rag = rag_service.rag_service
    
    # 適用情況說明
    with st.expander("ℹ️ 適用情況說明", expanded=False):
        st.info("""
**📄 資料來源**：RAG 向量索引（檢索相關片段）

**✅ 適合任務**：
- 跨多文件精確查詢（找條款、數據）
- 事實查證與資料驗證
- 大型文件的關鍵字搜尋

**⚠️ 注意事項**：
- Chunk 切分可能影響跨段落理解
- 需理解整體脈絡 → 請用「對話分析」
        """)
    
    if not indexed_docs:
        st.info("💡 尚未有已索引的文件。請前往「📄 資料中心」分頁進行文件索引。")
        return

    # Compact Source Selector at top
    with st.container(border=True):
        c1, c2, c3 = st.columns([1.5, 3, 1])
        with c1:
            st.markdown("**🎯 搜尋範圍**")
            search_mode = st.radio(
                "搜尋模式", 
                ["單一文件", "多個文件", "專案模式"],
                index=0,
                key="chat_search_mode_radio",
                horizontal=True,
                label_visibility="collapsed"
            )
        
        with c2:
            st.markdown("**📄 選擇對象**")
            selected_collections = []
            
            # Build display name mapping using metadata service
            def get_doc_display_name(collection_name: str) -> str:
                return document_metadata_service.get_display_name(
                    collection_name, 
                    fallback=next((d['file_name'] for d in indexed_docs if d['collection_name'] == collection_name), 'Unknown')
                )
            
            if search_mode == "單一文件":
                doc_options = [d['collection_name'] for d in indexed_docs]
                selected_col = st.selectbox(
                    "選擇文件", 
                    options=doc_options,
                    format_func=get_doc_display_name,
                    label_visibility="collapsed",
                    key="sel_single"
                )
                selected_collections = [selected_col]
            
            elif search_mode == "多個文件":
                doc_options = [d['collection_name'] for d in indexed_docs]
                selected_cols = st.multiselect(
                    "選擇多個文件",
                    options=doc_options,
                    format_func=get_doc_display_name,
                    label_visibility="collapsed",
                    key="sel_multi"
                )
                selected_collections = selected_cols
                
            elif search_mode == "專案模式":
                pm = project_manager.project_manager
                projects_raw = pm.list_projects()
                if projects_raw:
                    proj_names = list(projects_raw.keys())
                    selected_proj = st.selectbox(
                        "選擇專案", 
                        options=proj_names,
                        label_visibility="collapsed",
                        key="sel_proj"
                    )
                    selected_collections = projects_raw[selected_proj].get('collections', [])
                else:
                    st.warning("尚無專案,請至「📁 專案管理」建立")
        
        with c3:
            st.markdown("**⚙️ 進階**")
            use_rerank = st.toggle("🚀 Re-rank", value=True, help="提升精確度")
            
            # AI Search & Verification Controls
            st.divider()
            searxng_available = searxng_service.is_available()
            use_web_search = st.checkbox(
                "🌐 啟用 AI 上網查證", 
                value=False,
                disabled=not searxng_available,
                help="啟用後 AI 會：草稿 → 反思 → 搜尋 → 修正回答"
            )
            
            search_source = "一般網路 (Web)"
            use_multi_source = False
            use_keyword_expand = False
            save_snapshots = False
            
            if use_web_search:
                search_source = st.selectbox(
                    "搜尋來源",
                    options=["🔄 多來源整合", "一般網路 (Web)", "學術論文 (Scholar)", "政府開放資料 (data.gov.tw)"],
                    index=0,
                    label_visibility="collapsed"
                )
                use_multi_source = search_source == "🔄 多來源整合"
                
                with st.expander("⚙️ 進階搜尋設定"):
                    use_keyword_expand = st.checkbox("🔍 智慧關鍵字擴展", value=False, help="使用 AI 生成相關搜尋詞")
                    save_snapshots = st.checkbox("💾 保存網頁快照", value=False, help="儲存搜尋結果供日後查證")
            
            use_strategy = st.toggle("📊 應用企業策略框架", value=False, help="啟用後 AI 會根據『商業生命週期』理論提供對策建議")

    # Chat UI
    st.divider()
    render_chat_history(
        selected_collections, provider, model_name, local_url, api_key, 
        use_rerank, use_web_search, search_source, use_strategy, 
        context_window=context_window,
        use_multi_source=use_multi_source if use_web_search else False,
        use_keyword_expand=use_keyword_expand if use_web_search else False,
        save_snapshots=save_snapshots if use_web_search else False
    )

def render_data_tab(indexed_docs):
    """Render document management and indexing."""
    rag = rag_service.rag_service
    
    st.markdown("#### 📂 文件庫管理")
    
    # Upload Section
    with st.expander("➕ 索引新文件", expanded=not bool(indexed_docs)):
        uploaded_file = st.file_uploader("選擇 PDF 或文字檔進行索引", type=['pdf', 'txt', 'docx', 'xlsx'], key="data_uploader")
        if uploaded_file:
            if st.button("🚀 開始建立向量索引", use_container_width=True, key="start_index_btn"):
                from src.utils import config
                save_path = os.path.join(config.DATA_DIR, uploaded_file.name)
                with open(save_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                
                with st.spinner(f"正在分析並索引 {uploaded_file.name}..."):
                    try:
                        if rag.create_index_from_file(save_path):
                            # 索引成功後，儲存原始檔名到元數據
                            indexed = rag.list_indexed_documents()
                            for doc in indexed:
                                if doc['file_name'] == uploaded_file.name:
                                    document_metadata_service.update_metadata(
                                        doc['collection_name'],
                                        original_file_name=uploaded_file.name
                                    )
                                    break
                            st.session_state['refresh_docs'] = True
                            st.success(f"✅ {uploaded_file.name} 索引完成！")
                            st.rerun()
                    except Exception as e:
                        st.error(f"❌ 索引失敗: {str(e)}")
            
            # [VRAM Safety] Manual Unload Button for Graph Model
            from src.services.graph_rag_service import graph_rag_service
            st.divider()
            if st.button("📉 釋放圖譜模型VRAM (Unload Graph Model)", use_container_width=True, type="secondary"):
                if graph_rag_service.unload_model():
                    st.success("✅ 圖譜模型已卸載，VRAM 已釋放！")
                else:
                    st.info("ℹ️ 目前沒有載入的圖譜模型。")

    st.divider()
    
    # Edit Dialog (using session state)
    if 'editing_doc' in st.session_state and st.session_state['editing_doc']:
        _render_edit_dialog()
        st.divider()
    
    # Document List Card View
    if indexed_docs:
        cols = st.columns(2)
        for i, doc in enumerate(indexed_docs):
            with cols[i % 2]:
                _render_document_card(doc, rag)
    else:
        st.info("目前沒有已載入的文件。")


def _render_edit_dialog():
    """Render the metadata edit dialog."""
    doc_info = st.session_state['editing_doc']
    collection_name = doc_info['collection_name']
    meta = document_metadata_service.get_metadata(collection_name)
    
    with st.container(border=True):
        st.markdown("#### ✏️ 編輯文件資訊")
        st.caption(f"原始檔案：{doc_info['file_name']}")
        
        # Form inputs
        new_display_name = st.text_input(
            "顯示名稱",
            value=meta.get('display_name', ''),
            placeholder="輸入自訂的顯示名稱...",
            key="edit_display_name"
        )
        new_description = st.text_area(
            "描述",
            value=meta.get('description', ''),
            placeholder="輸入文件描述...",
            height=80,
            key="edit_description"
        )
        new_tags_str = st.text_input(
            "標籤（以逗號分隔）",
            value=", ".join(meta.get('tags', [])),
            placeholder="例如：預算, 財政, 2025",
            key="edit_tags"
        )
        
        # Action buttons
        col1, col2 = st.columns(2)
        with col1:
            if st.button("❌ 取消", use_container_width=True, key="cancel_edit"):
                st.session_state['editing_doc'] = None
                st.rerun()
        with col2:
            if st.button("💾 儲存", type="primary", use_container_width=True, key="save_edit"):
                # Parse tags
                tags = [t.strip() for t in new_tags_str.split(',') if t.strip()]
                
                # Save metadata
                success = document_metadata_service.update_metadata(
                    collection_name,
                    display_name=new_display_name,
                    description=new_description,
                    tags=tags,
                    original_file_name=doc_info['file_name']
                )
                
                if success:
                    st.session_state['editing_doc'] = None
                    st.session_state['refresh_docs'] = True
                    st.success("✅ 已儲存")
                    st.rerun()
                else:
                    st.error("❌ 儲存失敗")


def _render_document_card(doc: dict, rag):
    """Render a single document card with metadata display."""
    collection_name = doc['collection_name']
    meta = document_metadata_service.get_metadata(collection_name)
    
    # Determine display name
    display_name = meta.get('display_name') or doc['file_name']
    original_file = meta.get('original_file_name') or doc['file_name']
    description = meta.get('description', '')
    tags = meta.get('tags', [])
    
    with st.container(border=True):
        # Header with display name and action buttons
        header_col, action_col = st.columns([3, 1])
        with header_col:
            st.markdown(f"##### 📄 {display_name}")
            if display_name != original_file:
                st.caption(f"📎 {original_file}")
        with action_col:
            btn_c1, btn_c2 = st.columns(2)
            with btn_c1:
                if st.button("✏️", key=f"edit_{collection_name}", help="編輯"):
                    st.session_state['editing_doc'] = doc
                    st.rerun()
            with btn_c2:
                if st.button("🗑️", key=f"del_{collection_name}", help="刪除"):
                    if rag.delete_document_index(collection_name):
                        document_metadata_service.delete_metadata(collection_name)
                        st.session_state['refresh_docs'] = True
                        st.rerun()
        
        # Description
        if description:
            st.markdown(f"*{description}*")
        
        # Tags
        if tags:
            tags_html = " ".join([f"<span style='background:#e0e7ff;color:#3730a3;padding:2px 8px;border-radius:12px;font-size:0.8em;margin-right:4px;'>🏷️ {t}</span>" for t in tags])
            st.markdown(tags_html, unsafe_allow_html=True)
        
        # Stats Row
        stat_col1, stat_col2 = st.columns(2)
        with stat_col1:
            st.caption(f"🔢 文本塊：**{doc['count']}**")
        with stat_col2:
            time_str = doc['indexed_at'][:10] if doc['indexed_at'] != 'Unknown' else '未知'
            st.caption(f"🕒 索引：**{time_str}**")

def render_projects_tab(indexed_docs):
    """Render project management UI."""
    pm = project_manager.project_manager
    projects = pm.list_projects()
    
    st.markdown("#### 📁 專案組織器")
    
    # Create Project
    with st.expander("➕ 建立新專案"):
        new_name = st.text_input("專案名稱", placeholder="例如：114年度預算分析", key="new_proj_name")
        new_desc = st.text_area("描述", placeholder="專注於...的文件集", key="new_proj_desc")
        if st.button("建立專案", use_container_width=True, key="create_proj_btn"):
            if new_name:
                if pm.create_project(new_name, new_desc):
                    st.success(f"專案「{new_name}」已建立")
                    st.rerun()
                else:
                    st.error("專案建立失敗或名稱已存在")
    
    st.divider()
    
    if projects:
        for proj in projects:
            name = proj.get('name', '未命名')
            info = proj
            with st.container(border=True):
                c1, c2 = st.columns([3, 1])
                with c1:
                    st.markdown(f"##### 📁 {name}")
                    st.caption(info.get('description', '無描述'))
                with c2:
                    if st.button("🗑️ 刪除", key=f"del_proj_{proj['id']}", use_container_width=True):
                        pm.delete_project(proj['id'])
                        st.rerun()
                
                # Manage Project Docs
                with st.expander("📋 管理文件內容", expanded=False):
                    doc_names = {d['collection_name']: d['file_name'] for d in indexed_docs}
                    current_docs = info.get('collections', [])
                    
                    if current_docs:
                        st.markdown("**專案內文件:**")
                        for col_id in current_docs:
                            cc1, cc2 = st.columns([4, 1])
                            with cc1:
                                st.markdown(f"- {doc_names.get(col_id, '已移除文件')}")
                            with cc2:
                                if st.button("移除", key=f"rm_{proj['id']}_{col_id}"):
                                    pm.remove_from_project(proj['id'], col_id)
                                    st.rerun()
                    else:
                        st.info("此專案目前沒有文件。")
                    
                    # Add documents
                    available_docs = {k: v for k, v in doc_names.items() if k not in current_docs}
                    if available_docs:
                        st.divider()
                        to_add = st.selectbox("新增文件", options=list(available_docs.keys()), format_func=lambda x: available_docs[x], key=f"add_sel_{proj['id']}")
                        if st.button("➕ 新增到專案", key=f"add_btn_{proj['id']}", use_container_width=True):
                            pm.add_to_project(proj['id'], to_add)
                            st.rerun()
    else:
        st.info("尚未建立任何專案。")

def render_chat_history(
    selected_collections, provider, model_name, local_url, api_key, 
    use_rerank, use_web_search=False, search_source="一般網路 (Web)", 
    use_strategy=False, context_window: int = 16384,
    use_multi_source: bool = False, use_keyword_expand: bool = False, 
    save_snapshots: bool = False
):
    """Shared chat history and input logic with enhanced web search."""
    rag = rag_service.rag_service
    messages = session.get("messages") or []
    
    # Display message history
    for msg in messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])
    
    # Chat Input
    if prompt := st.chat_input("請針對選定的文件範圍提問..."):
        if not selected_collections:
            st.warning("⚠️ 請先選擇搜尋範圍（文件或專案）")
            return
            
        # Add user message
        messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)
        
        # Generation
        with st.chat_message("assistant"):
            with st.spinner("🧠 正在檢索並思考..."):
                try:
                    # Search and Query logic
                    if len(selected_collections) > 1:
                        from src.utils import config
                        results = rag.search_across_collections(selected_collections, prompt, n_results=config.RAG_TOP_K_MULTI, use_rerank=use_rerank)
                        # Build context with source info
                        context_parts = []
                        for i, r in enumerate(results, 1):
                            source_info = f"[來源: {r.get('source_file', 'Unknown')}]"
                            context_parts.append(f"{source_info}\n{r['content']}")
                        context = "\n\n".join(context_parts)
                    else:
                        from src.utils import config
                        rag.switch_to_document(selected_collections[0])
                        context = rag.get_context_for_query(prompt, n_results=config.RAG_TOP_K_SINGLE, use_rerank=use_rerank)
                        # Proxy results for consistency in UI
                        results = [{'content': c, 'source_file': selected_collections[0]} for c in context.split('\n\n') if c.strip()]
                    
                    # Generate answer
                    from src.services import llm_service
                    ls = llm_service.LLMService()
                    
                    # Prepare strategy framework context if enabled
                    strategy_instruction = ""
                    if use_strategy:
                        toolkit_str = json.dumps(ls.STRATEGY_TOOLKIT, ensure_ascii=False, indent=2)
                        strategy_instruction = f"""
【商業策略框架整合啟動】
請參考以下「商業生命週期與策略工具」知識庫：
{toolkit_str}

在回答問題時，請嘗試：
1. **階段判斷**：根據文件內容判斷相關企業或專案目前處於哪個生命週期階段。
2. **工具建議**：引用具體的策略工具（如 Ansoff, BCG, 五力分析等）來強化你的分析與洞察。
3. **對策建議**：基於該生命週期的核心目標與挑戰提供建議。
"""

                    # Store variables for potential refinement
                    final_response = ""
                    draft_response = ""
                    web_context = ""
                    search_queries = ""
                    
                    # 階段 1: 草稿 (Draft) - 基於文件的回答
                    # Build enriched prompt if strategy is on
                    prompt_with_strategy = prompt + strategy_instruction if use_strategy else prompt
                    draft_response = ls.rag_answer(prompt_with_strategy, context, provider=provider, model_name=model_name, local_url=local_url, context_window=context_window)
                    final_response = draft_response
                    
                    # 階段 2-4: 反思與修正 (如果啟用)
                    if use_web_search and searxng_service.is_available():
                        status_box = st.empty()
                        
                        # 階段 2: 反思 (Reflect)
                        status_box.info("🤔 AI 正在反思文件內容不足之處...")
                        reflect_prompt = f"""你剛根據內部文件回答了一個問題。請反思並判斷是否需要外部資訊來驗證或補充。

問題：{prompt}
你的回答：{draft_response[:1000]}

請判斷資訊缺口：
1. **數據缺口 (Data)**: 文件中的數據是否過時？是否需要外部最新數據驗證？
2. **觀點缺口 (Viewpoint)**: 是否需要外部專家觀點或宏觀背景？

請用 JSON 格式回答：
{{
    "data_gaps": "需要查證的數據 (若無則留空)",
    "viewpoint_gaps": "需要補充的觀點 (若無則留空)",
    "data_queries": "數據搜尋關鍵字",
    "viewpoint_queries": "觀點搜尋關鍵字"
}}"""
                        try:
                            # Use a simpler direct call for reflection to avoid context window issues
                            reflect_res = ls._call_provider(
                                provider, model_name, local_url, api_key,
                                system_prompt="你是嚴謹的研究員，請用 JSON 回答。",
                                user_prompt=reflect_prompt,
                                context_window=context_window
                            )
                            
                            if "{" in reflect_res:
                                json_str = reflect_res[reflect_res.find("{"):reflect_res.rfind("}")+1]
                                r_data = json.loads(json_str)
                                d_q = r_data.get("data_queries", "")
                                v_q = r_data.get("viewpoint_queries", "")
                                search_queries = f"{d_q} {v_q}".strip()
                        except Exception as e:
                            logger.error(f"Reflection error: {e}")
                        
                        # 階段 3: 搜尋 (Search) - 使用增強型搜尋
                        if search_queries:
                            if use_multi_source:
                                status_box.info(f"🔍 多來源整合搜尋：{search_queries}")
                            else:
                                status_box.info(f"🔍 AI 正在上網查證：{search_queries}")
                            
                            # 使用增強型搜尋
                            search_result = searxng_service.enhanced_search_for_context(
                                query=search_queries,
                                use_multi_source=use_multi_source,
                                use_cache=True,
                                expand_keywords=use_keyword_expand,
                                save_snapshots=save_snapshots,
                                llm_service=ls if use_keyword_expand else None,
                                provider=provider if use_keyword_expand else None,
                                model_name=model_name if use_keyword_expand else None,
                                local_url=local_url if use_keyword_expand else None
                            )
                            
                            web_context = search_result.get("context", "")
                            web_citations = search_result.get("citations", [])
                            
                            # 階段 4: 修正 (Refine)
                            if web_context and not web_context.startswith("[網路搜尋"):
                                status_box.info("✨ AI 正在整合外部資訊修正回答...")
                                
                                # Truncate for safety
                                safe_draft = draft_response[:2000]
                                safe_web = web_context[:1500]
                                
                                refine_prompt = f"""你根據內部文件回答了問題，現在有外部網路資料作為補充。
                                
問題：{prompt}

原始回答（基於內部文件）：
{safe_draft}

外部補充資料（{search_source}）：
{safe_web}

請整合兩者，產出最終且完整的回答。
請保留內部文件的核心發現，並用外部資料進行：
1. **驗證**：確認文件數據是否準確或過時。
2. **補充**：提供文件未提及的背景或觀點。

【嚴格規則】
1. **絕對禁止捏造數據**：只能使用上述「外部補充資料」中明確出現的數字。
2. **標註來源**：引用外部數據時，請說明來源（例如：「根據搜尋結果 1...」）。
3. **若無相關資料**：如果外部資料中沒有針對您反思缺口的具體數字，請誠實說明「目前搜尋資料不足以驗證」，不要強行填寫。

請在回答末尾加上【外部資料補充】區塊，列出查證結果 (需註明來源)。"""
                                
                                final_response = ls._call_provider(
                                    provider, model_name, local_url, api_key,
                                    system_prompt="你是嚴格的事實查核員 (Fact Checker)。你的任務是僅根據提供的資料驗證內容，絕對禁止編造數據。",
                                    user_prompt=refine_prompt,
                                    context_window=context_window
                                )
                                status_box.empty()
                            else:
                                status_box.empty()
                        else:
                            status_box.empty()

                    # Display Answer
                    st.markdown(final_response)
                    
                    # Save state
                    messages.append({"role": "assistant", "content": final_response})
                    session.set("messages", messages)
                    session.set("last_contexts", results)
                    session.set("last_question", prompt)
                    session.set("last_answer", final_response)
                    
                    # Show Search Process in Expander if used
                    if web_context:
                        with st.expander("🌐 網路查證過程 (AI Process)", expanded=False):
                            st.caption(f"搜尋關鍵字: {search_queries}")
                            st.markdown(web_context)
                    
                    # Show chunks
                    with st.expander("📄 查看檢索來源 (Chunks)", expanded=False):
                        if results:
                            for i, res in enumerate(results, 1):
                                st.markdown(f"**Chunk {i}** - 來源: `{res.get('source_file', 'Unknown')}`")
                                if 'rerank_score' in res:
                                    st.caption(f"🎯 Re-rank 分數: {res['rerank_score']:.4f}")
                                elif 'distance' in res:
                                    st.caption(f"📏 相似度: {1 - res['distance']:.4f}")
                                st.markdown(f"```text\n{res['content']}\n```")
                                st.divider()
                        else:
                            st.info("未檢索到相關文本塊。")
                            
                except Exception as e:
                    st.error(f"❌ 發生錯誤: {str(e)}")
                    logger.error(f"RAG Chat Error: {e}", exc_info=True)
