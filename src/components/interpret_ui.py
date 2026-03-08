# interpret_ui.py
"""
純資料解讀 UI
上傳資料後，AI 直接解讀資料集的特徵、趨勢、問題
不包含圖表功能
"""

import streamlit as st
import pandas as pd
from src.services.llm_service import LLMService
from src.services.searxng_service import searxng_service
from src.utils import session, logging

logger = logging.logger


def render(df: pd.DataFrame, provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """渲染資料解讀 UI"""
    
    st.markdown("## 🧠 AI 資料解讀")
    st.caption("上傳資料後，AI 會自動解讀資料集的特徵、模式與潛在問題")
    
    # 檢查資料
    if df is None or df.empty:
        st.info("📥 請先上傳資料檔案（Excel, CSV, JSON）")
        return
    
    # 顯示資料概覽
    col1, col2, col3 = st.columns(3)
    with col1:
        st.metric("📊 資料筆數", f"{len(df):,}")
    with col2:
        st.metric("📋 欄位數", len(df.columns))
    with col3:
        numeric_cols = df.select_dtypes(include=['number']).columns
        st.metric("🔢 數值欄位", len(numeric_cols))
    
    # 顯示欄位清單
    with st.expander("📋 欄位列表", expanded=False):
        col_info = []
        for col in df.columns:
            col_data = df[col]
            if isinstance(col_data, pd.DataFrame):
                col_data = col_data.iloc[:, 0] # Handle duplicate columns
            dtype = str(col_data.dtype)
            non_null = col_data.notna().sum()
            sample = str(col_data.dropna().iloc[0])[:50] if non_null > 0 else "N/A"
            col_info.append({
                "欄位名稱": col,
                "資料類型": dtype,
                "非空值數": non_null,
                "範例值": sample
            })
        st.dataframe(pd.DataFrame(col_info), use_container_width=True, hide_index=True)
    
    # 顯示資料預覽
    with st.expander("👀 資料預覽（前 5 筆）", expanded=False):
        st.dataframe(df.head(5), use_container_width=True)
    
    st.divider()
    
    # SearXNG 狀態
    searxng_available = searxng_service.is_available()
    
    col_search, col_status = st.columns([3, 1])
    with col_status:
        if searxng_available:
            st.success("🌐 網路搜尋可用")
        else:
            st.warning("🔌 網路搜尋離線")
    
    with col_search:
        use_web_search = st.checkbox(
            "🌐 啟用 AI 上網查找資料修正報告", 
            value=False,
            disabled=not searxng_available,
            help="啟用後 AI 會先寫草稿 → 反思不足 → 上網搜尋 → 完善報告"
        )
        
        if use_web_search:
            col_key, col_source = st.columns([2, 1])
            with col_key:
                search_query = st.text_input(
                    "搜尋關鍵字（可選）",
                    placeholder="例如：台灣經濟指標、產業趨勢...",
                    help="留空則 AI 會根據資料內容自動決定"
                )
            with col_source:
                search_source = st.selectbox(
                    "搜尋來源",
                    options=["一般網路 (Web)", "學術論文 (Scholar)", "政府開放資料 (data.gov.tw)"],
                    index=0,
                    help="選擇搜尋一般網頁、學術文獻或政府開放資料"
                )
                search_category = "science" if "Scholar" in search_source else "general"
                search_suffix = " site:data.gov.tw" if "data.gov.tw" in search_source else ""
    
    # 解讀按鈕
    if st.button("🚀 開始 AI 解讀", type="primary", use_container_width=True):
        try:
            # 準備資料摘要
            data_summary = _prepare_data_summary(df)
            
            # 安全截斷：如果資料摘要太長，只取前 6000 字元（約 2000-3000 tokens）
            # 這是為了避免 LM Studio 預設 4096 tokens 溢出
            if len(data_summary) > 6000:
                data_summary = data_summary[:6000] + "\n...(資料過長已截斷)..."
                
            llm_service = LLMService()
            import json
            
            # ========== 階段 1: AI 撰寫草稿報告 ==========
            with st.spinner("📝 AI 正在撰寫初步分析報告..."):
                draft_result = _interpret_with_llm(
                    llm_service, data_summary, "",  # 不含網路資料
                    provider, model_name, local_url, api_key, context_window=context_window
                )
            
            # 顯示草稿
            with st.expander("📋 **階段 1: 初步分析報告** (草稿)", expanded=False):
                st.markdown(draft_result)
            
            final_result = draft_result  # 預設最終結果 = 草稿
            
            # ========== 階段 2-4: 反思、搜尋、完善（如果啟用）==========
            if use_web_search and searxng_available:
                # 階段 2: 反思不足
                with st.spinner("🤔 AI 正在反思報告不足之處..."):
                    reflect_prompt = f"""你剛寫了一份資料分析報告，請**自主判斷**報告目前最缺乏的是什麼：

請選擇重點補充方向（可擇一或兩者皆選，視報告需求而定）：
1. **數據缺口 (Data)**: 若報告包含未經證實的推測數字，請提出數據查證需求。
2. **觀點缺口 (Viewpoint)**: 若報告分析過於單薄，請提出專家觀點或背景補充需求。

**注意：不需要為了填滿而填寫。如果某個面向不需要補充，請留空。**

你的報告摘要：
{draft_result[:1500]}

請用以下 JSON 格式回答：
{{
    "data_gaps": "需要查證的數據點 (若無則留空)",
    "viewpoint_gaps": "需要補充的觀點面向 (若無則留空)",
    "data_queries": "數據搜尋關鍵字",
    "viewpoint_queries": "觀點搜尋關鍵字"
}}"""
                    
                    reflect_result = llm_service._call_provider(
                        provider=provider,
                        model_name=model_name,
                        local_url=local_url,
                        api_key_input=api_key,
                        system_prompt="你是資料分析專家，請用繁體中文回答。",
                        user_prompt=reflect_prompt,
                        context_window=context_window
                    )
                    
                    try:
                        if "{" in reflect_result:
                            json_str = reflect_result[reflect_result.find("{"):reflect_result.rfind("}")+1]
                            reflect_data = json.loads(json_str)
                            
                            # 提取兩類缺口
                            data_gaps = reflect_data.get("data_gaps", "")
                            viewpoint_gaps = reflect_data.get("viewpoint_gaps", "")
                            
                            # 提取兩類關鍵字
                            data_queries = reflect_data.get("data_queries", "")
                            viewpoint_queries = reflect_data.get("viewpoint_queries", "")
                            
                            search_queries = f"{data_queries} {viewpoint_queries}".strip()
                        else:
                            data_gaps, viewpoint_gaps = "", ""
                            search_queries = _infer_search_query(df)
                    except:
                        data_gaps, viewpoint_gaps = "", ""
                        search_queries = _infer_search_query(df)
                
                # 顯示 AI 的選擇
                if data_gaps and viewpoint_gaps:
                    st.info(f"🤔 **AI 決定雙管齊下**：\n- 查證數據：{data_gaps}\n- 補充觀點：{viewpoint_gaps}")
                elif data_gaps:
                    st.info(f"🔢 **AI 決定專注數據驗證**：{data_gaps}")
                elif viewpoint_gaps:
                    st.info(f"💡 **AI 決定專注觀點補充**：{viewpoint_gaps}")
                else:
                    if search_queries:
                         st.info(f"🔎 **AI 進行一般搜尋**：{search_queries}")
                
                # 階段 3: 針對性搜尋 (Logic continues...)
                query = search_query if search_query else search_queries
                web_context = ""
                if query:
                    final_query = query + search_suffix
                    with st.spinner(f"🔍 搜尋補充資料 ({search_source})：{final_query}"):
                        web_context = searxng_service.search_for_context(
                            final_query, categories=search_category
                        )
                    
                    if web_context and not web_context.startswith("[網路搜尋"):
                        with st.expander("🌐 **階段 3: 網路補充資料**", expanded=True):
                            st.caption(f"搜尋詞：{query} | 來源：{search_source}")
                            st.markdown(web_context)
                
                # 階段 4: 完善報告
                if web_context and not web_context.startswith("[網路搜尋"):
                    with st.spinner("✨ AI 正在整合網路資料，完善報告..."):
                        # 截斷過長的內容以避免 Context Window 溢出 (4096 tokens)
                        safe_draft = draft_result[:2000] if len(draft_result) > 2000 else draft_result
                        safe_web = web_context[:1500] if len(web_context) > 1500 else web_context
                        
                        refine_prompt = f"""根據網路補充資料，完善報告。

原報告摘要：
{safe_draft}

網路資料摘要：
{safe_web}

請根據網路資料進行以下完善：
1. **數據驗證**：若網路資料包含具體數字，請用來驗證或修正報告中的推論。
2. **觀點補充**：若網路資料包含專家評論或政策背景，請用來豐富分析視角。

【嚴格規則】
1. **絕對禁止捏造數據**：只能使用上述「網路資料摘要」中明確出現的數字。
2. **標註來源**：引用外部數據時，請說明來源（例如：「根據搜尋結果 1...」）。
3. **若無相關資料**：如果網路資料中沒有針對您反思缺口的具體數字，請誠實說明「目前搜尋資料不足以驗證」，不要強行填寫。

請輸出完整的最終報告，並在末尾加上兩個獨立段落：
- **【數據驗證】**：列出經網路資料查證的事實 (需註明來源)。
- **【觀點視角】**：列出網路資料提供的額外觀點。"""
                        
                        final_result = llm_service._call_provider(
                            provider=provider,
                            model_name=model_name,
                            local_url=local_url,
                            api_key_input=api_key,
                            # 改用更嚴格的角色設定，對抗 Local LLM 的幻覺
                            system_prompt="你是嚴格的事實查核員 (Fact Checker)。你的任務是僅根據提供的資料驗證內容，絕對禁止編造數據。",
                            user_prompt=refine_prompt,
                            context_window=context_window
                        )
            
            # 顯示最終結果
            st.markdown("---")
            st.markdown("### 📊 AI 完整解讀報告")
            st.markdown(final_result)
            session.set("interpret_result", final_result)
            
        except Exception as e:
            logger.error(f"資料解讀錯誤: {e}")
            st.error(f"解讀過程發生錯誤：{e}")
    
    # 顯示歷史結果
    if session.get("interpret_result"):
        with st.expander("📜 上次解讀結果", expanded=False):
            st.markdown(session.get("interpret_result"))


def _prepare_data_summary(df: pd.DataFrame) -> str:
    """準備資料摘要給 LLM"""
    summary = []
    
    # 基本資訊
    summary.append(f"## 資料集概覽")
    summary.append(f"- 總筆數: {len(df):,}")
    summary.append(f"- 欄位數: {len(df.columns)}")
    
    # 欄位詳情
    summary.append(f"\n## 欄位資訊")
    for col in df.columns:
        col_data = df[col]
        if isinstance(col_data, pd.DataFrame):
            col_data = col_data.iloc[:, 0]
            
        dtype = str(col_data.dtype)
        null_count = col_data.isna().sum()
        null_pct = null_count / len(df) * 100
        
        if pd.api.types.is_numeric_dtype(col_data):
            stats = col_data.describe()
            summary.append(f"- **{col}** (數值): 平均={stats['mean']:.2f}, 範圍=[{stats['min']:.2f}, {stats['max']:.2f}], 空值={null_pct:.1f}%")
        else:
            unique = col_data.nunique()
            top_values = col_data.value_counts().head(3).to_dict()
            top_str = ", ".join([f"{k}({v})" for k, v in top_values.items()])
            summary.append(f"- **{col}** (文字): 唯一值={unique}, 常見值: {top_str}, 空值={null_pct:.1f}%")
    
    # 資料樣本 - 安全處理複雜資料類型（如 ndarray）
    summary.append(f"\n## 資料樣本（前 3 筆）")
    try:
        # 嘗試直接轉換
        sample_text = df.head(3).to_markdown(index=False)
    except (ValueError, TypeError):
        # 如果失敗，先轉換所有值為字串
        sample_df = df.head(3).astype(str)
        sample_text = sample_df.to_markdown(index=False)
    summary.append(sample_text)
    
    return "\n".join(summary)


def _infer_search_query(df: pd.DataFrame) -> str:
    """從資料中推測搜尋關鍵字"""
    # 使用欄位名稱作為關鍵字
    cols = [str(c) for c in df.columns[:5]]
    keywords = " ".join(cols)
    return keywords[:100]  # 限制長度


def _interpret_with_llm(
    llm_service: LLMService,
    data_summary: str,
    web_context: str,
    provider: str,
    model_name: str,
    local_url: str,
    api_key: str = None,
    context_window: int = 16384
) -> str:
    """使用 LLM 解讀資料"""
    
    system_prompt = "你是一位資料分析專家，擅長解讀各類資料集。請用繁體中文回答，語言簡潔專業。"
    
    user_prompt = f"""請根據以下資料集資訊，提供深入的解讀報告。

{data_summary}

{f"### 相關背景資料（來自網路搜尋）{chr(10)}{web_context}" if web_context else ""}

請按照以下結構提供分析報告：

## 1. 資料概述
這是什麼類型的資料？可能的用途或來源？

## 2. 欄位分析
每個重要欄位的意義、資料品質評估

## 3. 關鍵發現
資料中的有趣模式、趨勢或異常

## 4. 資料品質問題
需要注意的空值、異常值或資料品質問題

## 5. 建議分析方向
基於這個資料集，可以進一步探索什麼問題？"""

    try:
        response = llm_service._call_provider(
            provider=provider,
            model_name=model_name,
            local_url=local_url,
            api_key_input=api_key,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            context_window=context_window
        )
        return response
    except Exception as e:
        return f"LLM 呼叫失敗：{e}"

