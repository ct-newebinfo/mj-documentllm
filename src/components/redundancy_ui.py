import streamlit as st
import os
import json
import pandas as pd
from src.services import rag_service
from src.services import project_manager
from src.services import llm_service
from src.utils import logging

logger = logging.logger

def render(provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """
    Render Redundancy Analyzer UI.
    Identifies duplicate subsidies across multiple documents in a project.
    """
    st.subheader("🚫 重複補助自動辨識器")
    st.markdown("透過 AI 自動掃描專案內的所有計畫，找出「對象重疊」或「項目相似」的潛在重複補貼風險。")
    
    # 適用情況說明
    with st.expander("ℹ️ 適用情況說明", expanded=False):
        st.info("""
**📄 資料來源**：RAG 索引文件（合併所有 chunks 重組完整文本）

**✅ 適合任務**：
- 比對多個計畫的補助對象/項目/金額
- 找出重複補貼風險
- 政策一致性審查

**⚠️ 限制**：
- 需先建立「專案」並加入文件
- 每份文件截斷至 15,000 字元（萃取特徵足夠）
        """)

    # 1. Project Selection
    pm = project_manager.project_manager
    rag = rag_service.rag_service
    ls = llm_service.LLMService()
    ls.env_api_key = api_key
    
    projects = pm.list_projects()
    if not projects:
        st.warning("⚠️ 尚未建立任何 RAG 專案。請先前往「🔍 RAG 問答」的「專案管理」分頁建立專案並加入文件。")
        return

    # Build project name to info mapping
    project_names = [p.get('name', '未命名') for p in projects]
    project_map = {p.get('name', '未命名'): p for p in projects}
    
    selected_project = st.selectbox("請選擇要分析的專案", project_names)
    project_info = project_map.get(selected_project, {})
    collection_ids = project_info.get('collections', [])

    if not collection_ids:
        st.info("💡 此專案目前沒有文件。請先將文件加入專案。")
        return

    st.info(f"📁 專案：{selected_project} | 包含文件數：{len(collection_ids)}")

    # Fuzzy Matching Settings
    with st.expander("🔧 進階比對設定", expanded=False):
        st.caption("調整模糊比對的敏感度")
        col_fuzz1, col_fuzz2 = st.columns(2)
        with col_fuzz1:
            similarity_threshold = st.slider(
                "相似度門檻", 
                min_value=50, 
                max_value=100, 
                value=75,
                help="低於此門檻的配對將不會被標記為重複（建議 70-85）",
                key="fuzz_threshold"
            )
        with col_fuzz2:
            use_fuzzy = st.checkbox("啟用模糊字串比對", value=True, key="use_fuzzy_match")
            st.caption("使用 TheFuzz 進行近似匹配")

    # 2. Trigger Analysis
    if st.button("🔍 開始執行自動化辨識", type="primary", use_container_width=True):
        profiles = []
        progress_text = "正在從計畫中萃取特徵..."
        my_bar = st.progress(0, text=progress_text)
        
        # Batch Extract Profiles
        successful_docs = []
        failed_docs = []
        for i, col_id in enumerate(collection_ids):
            try:
                # 1. Get raw text (Full read)
                if rag.switch_to_document(col_id):
                    # We reuse logic from mcp_server to get full text
                    res = rag.collection.get()
                    if res and res['documents']:
                        # Sort by ID to ensure order
                        ids = res['ids']
                        docs = res['documents']
                        combined = sorted(zip(ids, docs), key=lambda x: int(x[0].split('_')[-1]) if '_' in x[0] else 0)
                        full_text = "\n\n".join([doc for _, doc in combined])
                        
                        # Debug: Log document length
                        logger.info(f"Document {col_id}: Retrieved {len(full_text)} characters from {len(docs)} chunks")
                        
                        if len(full_text) < 100:
                            logger.warning(f"Document {col_id} has very little content ({len(full_text)} chars)")
                            failed_docs.append((col_id, "文件內容過短"))
                            continue
                        
                        # 2. Extract Profile via LLM (with retry)
                        my_bar.progress((i + 1) / len(collection_ids), text=f"正在分析 ({i+1}/{len(collection_ids)}): {col_id}")
                        
                        # First attempt
                        profile = ls.extract_subsidy_profile(full_text, provider, model_name, local_url)
                        
                        # Retry once if failed
                        if not profile:
                            import time
                            logger.info(f"Retrying extraction for {col_id} after 3 second delay...")
                            time.sleep(3)
                            profile = ls.extract_subsidy_profile(full_text, provider, model_name, local_url)
                        
                        if profile:
                            profile['collection_id'] = col_id
                            profiles.append(profile)
                            successful_docs.append(col_id)
                            logger.info(f"Successfully extracted profile for {col_id}")
                        else:
                            failed_docs.append((col_id, "LLM 未回傳有效 JSON"))
                            logger.warning(f"Failed to extract profile for {col_id}: LLM returned None")
                    else:
                        failed_docs.append((col_id, "RAG 無法取得文件內容"))
                        logger.error(f"No documents found in collection {col_id}")
                else:
                    failed_docs.append((col_id, "無法切換到文件集合"))
                    logger.error(f"Failed to switch to collection {col_id}")
            except Exception as e:
                failed_docs.append((col_id, str(e)))
                logger.error(f"Redundancy extraction error for {col_id}: {e}")
        
        my_bar.empty()
        
        if not profiles:
            st.error("❌ 無法從文件中萃取有效的補助特徵。")
            if failed_docs:
                st.warning("**診斷資訊：**")
                for doc_id, reason in failed_docs:
                    st.markdown(f"- `{doc_id}`: {reason}")
                st.info("💡 **建議**：\n1. 確認 LLM 服務（Osaurus/LM Studio）正在運行\n2. 嘗試切換不同的模型\n3. 確認文件已正確索引")
            return

        # 3. Store results in session
        st.session_state.redundancy_profiles = profiles
        st.session_state.redundancy_report = None
        
        with st.spinner("🧠 正在進行跨計畫對比與重複性分析..."):
            report = ls.analyze_redundancy(profiles, provider, model_name, local_url)
            st.session_state.redundancy_report = report

    # 3. Display Results
    if "redundancy_profiles" in st.session_state:
        st.divider()
        
        # UI: Profile Summary Table
        st.markdown("#### 📄 萃取出的計畫特徵摘要")
        profile_df = pd.DataFrame(st.session_state.redundancy_profiles)
        st.dataframe(profile_df, use_container_width=True)
        
        # Fuzzy String Matching Analysis
        if st.session_state.get("use_fuzzy_match", True) and len(st.session_state.redundancy_profiles) > 1:
            st.markdown("#### 🔍 模糊字串相似度分析")
            try:
                from thefuzz import fuzz
                
                profiles = st.session_state.redundancy_profiles
                threshold = st.session_state.get("fuzz_threshold", 75)
                
                # Compare all pairs
                similarity_results = []
                for i in range(len(profiles)):
                    for j in range(i + 1, len(profiles)):
                        p1, p2 = profiles[i], profiles[j]
                        
                        # Compare key fields
                        target_sim = fuzz.token_set_ratio(
                            str(p1.get('target_group', '')), 
                            str(p2.get('target_group', ''))
                        )
                        subject_sim = fuzz.token_set_ratio(
                            str(p1.get('subjects', '')), 
                            str(p2.get('subjects', ''))
                        )
                        purpose_sim = fuzz.token_set_ratio(
                            str(p1.get('purpose', '')), 
                            str(p2.get('purpose', ''))
                        )
                        avg_sim = (target_sim + subject_sim + purpose_sim) / 3
                        
                        if avg_sim >= threshold:
                            similarity_results.append({
                                "計畫 A": p1.get('collection_id', f'文件{i+1}'),
                                "計畫 B": p2.get('collection_id', f'文件{j+1}'),
                                "對象相似度": f"{target_sim}%",
                                "項目相似度": f"{subject_sim}%",
                                "目的相似度": f"{purpose_sim}%",
                                "平均相似度": f"{avg_sim:.1f}%",
                                "風險等級": "🔴 高" if avg_sim > 85 else "🟡 中" if avg_sim > 70 else "🟢 低"
                            })
                
                if similarity_results:
                    st.warning(f"⚠️ 發現 {len(similarity_results)} 組相似度超過 {threshold}% 的配對！")
                    sim_df = pd.DataFrame(similarity_results)
                    st.dataframe(sim_df, use_container_width=True)
                else:
                    st.success(f"✅ 未發現相似度超過 {threshold}% 的計畫配對。")
                    
            except ImportError:
                st.info("💡 安裝 thefuzz 套件可啟用模糊比對功能: `pip install thefuzz[speedup]`")
            except Exception as e:
                st.error(f"模糊比對失敗: {e}")
        
        # UI: Detailed AI Report
        if st.session_state.get("redundancy_report"):
            st.markdown("---")
            st.markdown("### 🕵️ 辨識結果報告")
            with st.container(border=True):
                st.markdown(st.session_state.redundancy_report)
            
            # Export
            from src.utils.report_exporter import generate_markdown_report
            md_report = generate_markdown_report(f"重複補助辨識 - {selected_project}", st.session_state.redundancy_report)
            st.download_button(
                "📥 下載辨識報告 (.md)",
                md_report,
                file_name=f"Redundancy_Report_{selected_project}.md",
                mime="text/markdown",
                use_container_width=True
            )

    # 4. Help Section
    with st.expander("📖 運作原理說明"):
        st.markdown("""
        **本功能運作機制：**
        1. **全文掃描**：AI 會讀取專案中每一份計畫的完整內容。
        2. **特徵建模**：AI 將非結構化的文字轉換為結構化的「補助特徵模型」（包含目標對象、補助項目、目的等）。
        3. **語意對比**：最後將所有特徵模型進行矩陣式對比。即使計畫用詞不同（如：補助 vs 津貼），AI 也能辨識出實質上的重疊。
        
        **適用建議：**
        - 請先確保文件已在 RAG 介面中成功索引。
        - 建議將相關年度或相關機關的計畫放在同一個專案中進行比對。
        """)
