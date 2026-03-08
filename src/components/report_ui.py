import streamlit as st
import pandas as pd
from src.utils import logging
from src.services import llm_service
from src.services.searxng_service import searxng_service
from src.utils import session
import io
import json
try:
    from docx import Document
    DOCX_AVAILABLE = True
except ImportError:
    DOCX_AVAILABLE = False

import re
import time
logger = logging.logger

def render(provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """
    Render Report Generation UI.
    """
    st.subheader("📊 專業報告生成")
    
    # 1. Configuration Sidebar / Expander
    with st.expander("📝 報告設定 & 範本選擇", expanded=True):
        col1, col2 = st.columns(2)
        with col1:
            template = st.selectbox("選擇報告範本", [
                "核心數據洞察週報",
                "政策影響評估報告",
                "計畫可行性評估報告（財政審查）",
                "企業生命週期策略諮詢報告",
                "資料結構診斷簡報",
                "自定義自由格式"
            ])
        with col2:
            tone = st.selectbox("語氣風格", ["專業客觀", "敘述性摘要", "行動導向", "批判性分析", "審慎質疑（財政審查）"])
            
        sections = st.multiselect("包含章節", 
            ["摘要 (Executive Summary)", "關鍵發現 (Key Findings)", "趨勢分析 (Trend Analysis)", "風險預警 (Risks)", "具體行動建議 (Actions)", "財務效益分析 (Financial Analysis)", "KPI 有效性評估 (KPI Effectiveness)", "資訊缺口與待釐清事項 (Information Gaps)"],
            default=["摘要 (Executive Summary)", "關鍵發現 (Key Findings)", "具體行動建議 (Actions)"]
        )
        
        st.divider()
        col_opt1, col_opt2 = st.columns(2)
        with col_opt1:
            use_strategy_report = st.toggle("📊 應用企業策略框架分析", value=False, help="啟用後 AI 會根據『商業生命週期』理論與工具（如 PESTEL, Ansoff 等）分析您的政策或專案。")
        with col_opt2:
            use_outline_first = st.toggle("📝 大綱優先模式 (STORM)", value=False, help="先生成報告大綱供您審閱，確認後再展開為完整報告。")
            enable_citations = st.toggle("📚 啟用來源引用 (Citation)", value=True, help="在報告中標註數據來源頁碼，並在文末列出參考文獻。")
            
        if use_outline_first:
            use_deep_research = st.toggle("🌳 深度研究模式 (Deep Research)", value=False, help="針對大綱中的每個章節單獨進行深入研究與撰寫，報告更詳盡但耗時較長。")
            
            if use_deep_research:
                use_web_search = st.toggle("🌐 啟用聯網補充 (Web Search)", value=False, help="允許 AI 上網搜尋最新資訊來補充報告內容（需啟動 SearXNG）。")
        else:
            use_deep_research = False
            use_web_search = False

        enable_fact_checker = st.toggle("🛡️ 啟用 AI 自我查核 (Anti-Hallucination)", value=False, help="在報告生成後，啟動第二位 AI 稽核員比對原始文件，檢查是否有幻覺或錯誤數據。")


    # 2. Main Content Area
    st.info(f"💡 目前範本：{template} | 語氣：{tone}")
    
    # Load Data Context
    path = session.get("current_file_path")
    pasted_text = session.get("pasted_text")
    
    # Initialize session states for outline workflow
    if "report_outline" not in st.session_state:
        st.session_state.report_outline = None
    if "outline_approved" not in st.session_state:
        st.session_state.outline_approved = False
    
    # Outline-First Mode UI
    if use_outline_first:
        col_btn1, col_btn2 = st.columns(2)
        with col_btn1:
            generate_outline_btn = st.button("📝 1. 生成大綱", type="primary" if not st.session_state.report_outline else "secondary", use_container_width=True)
        with col_btn2:
            expand_report_btn = st.button("📄 2. 展開報告", type="primary" if st.session_state.report_outline else "secondary", use_container_width=True, disabled=not st.session_state.report_outline)
        
        # Step 1: Generate Outline
        if generate_outline_btn:
            if not path and not pasted_text:
                st.error("請先上傳文件或在首頁貼上文字。")
            else:
                with st.spinner("AI 正在分析資料並生成報告大綱..."):
                    llm = llm_service.LLMService()
                    llm.env_api_key = api_key
                    
                    # CHECK: Is Data Source?
                    is_data_source = False
                    if path and any(path.lower().endswith(ext) for ext in ['.xlsx', '.xls', '.csv']):
                        is_data_source = True
                    
                    if is_data_source:
                        # DATA-CENTRIC PROMPT
                        outline_prompt = f"""你是一位資深數據分析師。請根據提供的數據檔案，為「{template}」報告生成一份以數據為核心的大綱。
                        
報告應包含以下章節：{', '.join(sections)}
語氣風格：{tone}

【數據分析重點】
1. **量化發現**：優先尋找趨勢、成長率、佔比、極值（Top/Bottom）等具體數字。
2. **異常偵測**：指出數據中的異常點或顯著變化。
3. **關聯性**：分析不同變數之間的潛在關係。

請輸出結構化的報告大綱，格式如下：
# 報告標題
## 1. 章節名稱
   - 1.1 子項目 (預計分析的數據指標)
   - 1.2 子項目 (預計呈現的趨勢或對比)
## 2. 章節名稱
   - 2.1 子項目
（以此類推）

請確保大綱邏輯是建立在「數據證據」之上，而非空泛的文字敘述。"""
                    else:
                        # DOCUMENT-CENTRIC PROMPT (Original)
                        outline_prompt = f"""你是一位資深報告顧問。請根據提供的資料，為「{template}」報告生成一份詳細的大綱。

報告應包含以下章節：{', '.join(sections)}
語氣風格：{tone}

請輸出結構化的報告大綱，格式如下：
# 報告標題
## 1. 章節名稱
   - 1.1 子項目
   - 1.2 子項目
## 2. 章節名稱
   - 2.1 子項目
（以此類推）

請根據資料內容規劃具體的分析點，每個子項目用 1-2 句話說明該段落的預計內容。"""
                    
                    if path:
                        st.session_state.report_outline = llm.analyze_file(path, outline_prompt, provider, model_name, local_url, context_window=context_window)
                    else:
                        st.session_state.report_outline = llm.analyze_text(pasted_text, outline_prompt, provider, model_name, local_url, context_window=context_window)
                    st.rerun()
        
        # Display and edit outline
        if st.session_state.report_outline:
            st.markdown("#### 📝 報告大綱預覽")
            st.caption("您可以直接編輯大綱，修改章節結構後再展開為完整報告。")
            edited_outline = st.text_area("大綱內容", st.session_state.report_outline, height=400, key="outline_editor")
            st.session_state.report_outline = edited_outline
            
            if st.button("🗑️ 重置大綱", key="reset_outline"):
                st.session_state.report_outline = None
                st.rerun()
        
        # Step 2: Expand Outline to Full Report
        if expand_report_btn and st.session_state.report_outline and not use_deep_research:
            with st.spinner("AI 正在根據大綱撰寫完整報告..."):
                llm = llm_service.LLMService()
                llm.env_api_key = api_key
                
                citation_instr = ""
                if enable_citations:
                    citation_instr = """
6. **來源引用**：請在引用具體數據或觀點時，標註來源頁碼或章節，例如：『根據報告顯示 (Page 5)...』。
7. **參考來源列表**：請在報告最後新增一個章節「📚 參考來源」，列出所有引用的來源頁碼與關鍵內容摘要。"""

                # CHECK: Is Data Source?
                is_data_source = False
                if path and any(path.lower().endswith(ext) for ext in ['.xlsx', '.xls', '.csv']):
                    is_data_source = True

                if is_data_source:
                    # DATA-CENTRIC PROMPT
                    expand_prompt = f"""請根據以下大綱與數據檔案，撰寫一份以數據驅動的「{template}」。
語氣風格：{tone}

【報告大綱】
{st.session_state.report_outline}

【核心撰寫要求 - 數據優先】
1. **數據說話**：所有論點都必須有具體的數字支持（如：成長 15%、佔比 30%、金額 500萬）。
2. **趨勢解讀**：不要只列數字，要解釋數字背後的「意義」與「趨勢」。
3. **比較分析**：多做跨年度、跨部門或跨類別的比較。
4. **結構嚴謹**：嚴格按照大綱結構，每個章節 200-300 字。
5. **視覺化建議**：在適當位置標註 `[建議圖表: 圓餅圖/長條圖 - 描述]`，方便後續製作。
{citation_instr}"""
                else:
                    # DOCUMENT-CENTRIC PROMPT
                    expand_prompt = f"""請根據以下大綱，撰寫一份完整的「{template}」報告。
語氣風格：{tone}

【報告大綱】
{st.session_state.report_outline}

【撰寫要求】
1. 嚴格按照大綱結構撰寫，每個章節都要詳細展開
2. 使用專業的繁體中文
3. 適當使用 Markdown 格式（標題、表格、條列清單）
4. 每個章節至少 200-300 字
5. 在適當位置加入數據支持論點{citation_instr}"""

                if path:
                    report_content = llm.analyze_file(path, expand_prompt, provider, model_name, local_url, context_window=context_window)
                else:
                    report_content = llm.analyze_text(pasted_text, expand_prompt, provider, model_name, local_url, context_window=context_window)
                
                st.session_state.current_report = report_content
                st.session_state.report_template = template
                st.success("✅ 報告生成完成")

        # Step 2a: Deep Research Expansion (Recursive)
        if expand_report_btn and st.session_state.report_outline and use_deep_research:
            llm = llm_service.LLMService(); llm.env_api_key = api_key
            full_report = f"# {template} (深度研究報告)\n\n"
            
            # 1. Parse Outline
            sections = []
            for line in st.session_state.report_outline.split('\n'):
                if line.strip().startswith('## '):
                    sections.append(line.strip().replace('## ', ''))
            
            if not sections:
                st.warning("⚠️ 無法識別大綱章節 (需包含 '## ')，將切換回標準模式。")
                sections = ["全整報告"]

            # 2. Iterate and Generate
            progress_bar = st.progress(0)
            status_text = st.empty()
            
            total_sections = len(sections)
            generated_sections = []
            
            try:
                for idx, section_title in enumerate(sections):
                    status_text.markdown(f"**🔍 正在深入研究第 {idx+1}/{total_sections} 章：{section_title}...**")
                    progress_bar.progress((idx) / total_sections)
                    
                    # 2a. Web Search (Optional)
                    search_context = ""
                    if use_web_search:
                         with st.spinner(f"🌐 正在搜尋網路資料: {section_title}..."):
                            try:
                                # Use section title + part of template name for better context
                                query = f"{template} {section_title}"
                                search_context = searxng_service.search_for_context(query, max_results=3)
                            except Exception as e:
                                logger.error(f"Web search failed: {e}")
                                search_context = "[網路搜尋連線失敗]"
                    
                    is_data_source = False
                    if path and any(path.lower().endswith(ext) for ext in ['.xlsx', '.xls', '.csv']):
                        is_data_source = True
                    
                    if is_data_source:
                        section_prompt = f"""你是一位資深數據分析師。請針對報告章節「{section_title}」進行深度數據分析與撰寫。
語氣風格：{tone}

【完整大綱背景】
{st.session_state.report_outline}

【外部網路搜尋資料 (僅供參考補充)】
{search_context}

【本章節撰寫要求 - 數據驅動】
1. **深度數據挖掘**：針對「{section_title}」挖掘具體的數據細節、異常值或統計特徵。
2. **量化論述**：避免空泛形容詞（如「大幅成長」），請用具體數字（如「YoY +25.4%」）。
3. **交叉分析**：若可能，嘗試進行多維度的數據交叉比對。
{citation_instr}
4. 若有參考外部搜尋資料，請務必標註來源（如：[來源: Title]）。

5. 輸出格式：
   ## {section_title}
   (詳細內容...)"""
                    else:
                        section_prompt = f"""你是一位資深研究員。請針對報告章節「{section_title}」進行深度撰寫。
語氣風格：{tone}

【完整大綱背景】
{st.session_state.report_outline}

【外部網路搜尋資料 (僅供參考補充)】
{search_context}

【本章節撰寫要求】
1. 聚焦於「{section_title}」的主題，內容需詳盡深入。
2. 引用數據支持論點{citation_instr}
3. 若有參考外部搜尋資料，請務必標註來源（如：[來源: Title]）。

4. 輸出格式：
   ## {section_title}
請只輸出該章節的內容，不要包含前後文或其他章節。"""
                    
                    if path:
                        sec_content = llm.analyze_file(path, section_prompt, provider, model_name, local_url, context_window=context_window)
                    else:
                        sec_content = llm.analyze_text(pasted_text, section_prompt, provider, model_name, local_url, context_window=context_window)
                    
                    generated_sections.append(sec_content)
                    full_report += sec_content + "\n\n"
                    time.sleep(1) # Prevent rate limiting if api
                
                # 3. Final Polish (Optional, or just combine)
                # Add References if needed
                if enable_citations:
                    ref_prompt = f"""請根據以上生成的所有章節內容，整理出一份「📚 參考來源」列表。
列出所有被引用的頁碼或文件來源。

【已生成的報告內容】
{full_report}"""
                    match_ref = llm.analyze_text(full_report[-4000:], ref_prompt, provider, model_name, local_url) # Analyze last part or summarize? 
                    # Note: analyzing full report might exceed context context window. 
                    # Instead, we instruction each section to include citations, and maybe just append a static note or ask LLM to extract refs from the aggregated text if it fits. 
                    # For now, let's just append a placeholder or try to generate if context allows.
                    full_report += "\n\n## 📚 參考來源\n(由各章節引用匯總)\n"

                progress_bar.progress(1.0)
                status_text.success("✅ 深度研究報告完成！")
                st.session_state.current_report = full_report
                st.session_state.report_template = template

                # FACT CHECKER (Deep Mode)
                if enable_fact_checker:
                    with st.spinner("🛡️ AI 稽核員正在查核報告準確性..."):
                        try:
                            source_content = ""
                            if path:
                                ext = path.split('.')[-1].lower()
                                if ext in ['pdf']: source_content = llm.extract_text_from_pdf(path)
                                elif ext in ['docx', 'doc']: source_content = llm.extract_text_from_word(path)
                                elif ext in ['xlsx', 'xls']: source_content = llm._preprocess_excel_with_unmerge(path)
                                else: source_content = pasted_text if pasted_text else "[Unknown File]"
                            else:
                                source_content = pasted_text

                            audit_result = llm.audit_report(source_content, full_report, provider, model_name, local_url)
                            full_report += f"\n\n---\n### 🛡️ AI 查核報告\n{audit_result}"
                            st.session_state.current_report = full_report # Update with audit
                            st.info("✅ 查核完成，結果已附於報告末尾。")
                        except Exception as e:
                            logger.error(f"Audit failed: {e}")
                            st.warning(f"查核過程發生錯誤: {e}")
                
            except Exception as e:
                st.error(f"生成過程中斷: {e}")
    else:
        # Original single-step generation
        if st.button("🚀 開始生成報表", type="primary", use_container_width=True):
            if not path and not pasted_text:
                st.error("請先上傳文件或在首頁貼上文字，以供 AI 分析生成報表。")
            else:
                with st.spinner("AI 正在閱讀資料並撰寫專業報告..."):
                    llm = llm_service.LLMService()
                    llm.env_api_key = api_key
                
                    # Construct specialized prompt
                    section_str = "、".join(sections)
                    
                    # Check if Financial Analysis section is selected
                    has_financial_analysis = "財務效益分析 (Financial Analysis)" in sections
                    
                    # Build financial analysis instructions if needed
                    financial_analysis_instructions = ""
                    if has_financial_analysis:
                        financial_analysis_instructions = """
6. **📊 財務效益分析（Financial Analysis）**：
   請特別針對計畫的財務可行性進行深度分析，包含以下重點：
   
   **A. NPV (淨現值) 分析**：
   - 評估計畫採用的折現率是否合理（與當前利率環境及計畫風險相符）
   - 檢視現金流量預估的假設是否保守或樂觀
   - NPV 結果對關鍵參數變動的敏感度分析
   
   **B. IRR (內部報酬率) 評估**：
   - IRR 是否高於資金成本或政府要求的最低報酬率
   - 與同類型計畫的 IRR 比較是否合理
   - IRR 計算是否存在多重解或無解的風險
   
   **C. 回收年期 (Payback Period) 檢視**：
   - 回收年期是否在合理範圍內（與計畫性質、產業特性相符）
   - 是否採用折現回收年期以反映資金時間價值
   - 回收年期與計畫生命週期的關係
   
   **D. 營運年期收支評估**：
   - 營運期間收入預估的依據與合理性（市場規模、價格假設、成長率）
   - 營運成本與維護費用的完整性（是否遺漏隱藏成本）
   - 收入與支出假設的一致性與保守程度
   - 營運年期設定是否符合資產壽命與市場趨勢
   
   **E. 財務風險與建議**：
   - 識別主要財務風險因素（如收入不如預期、成本超支）
   - 提出強化財務可行性的具體建議
   - 建議應補充的財務數據或進行的情境分析
"""
                    
                    # Build Feasibility Assessment instructions for Finance Department
                    feasibility_assessment_instructions = ""
                    if template == "計畫可行性評估報告（財政審查）":
                        feasibility_assessment_instructions = """
【🔍 財政部門可行性審查報告專屬指引】

請以**財政審查部門**的立場，對計畫提出**審慎質疑**，從以下三大面向進行可行性評估：

## 一、政策可行性評估 (Policy Feasibility)

**A. 政策目標與邏輯一致性**：
- 計畫目標是否與上位政策（法規、施政方針）一致？有無矛盾？
- 計畫的因果邏輯鏈是否完整？「投入 → 產出 → 成果 → 影響」的假設是否合理？
- 是否存在「願景式目標」缺乏具體可達成路徑？

**B. 利害關係人分析**：
- 主要受益者與受損者為何？是否存在分配公平性問題？
- 是否可能引發社會爭議或政治阻力？
- 執行機關的配合意願與能力評估

**C. 政策替代方案**：
- 是否已充分評估其他政策工具（如法規管制、租稅誘因、市場機制）？
- 本計畫是否為最具成本效益的政策選項？

---

## 二、技術可行性評估 (Technical Feasibility)

**A. 技術成熟度**：
- 採用的技術/方法是否經過驗證？是否有成功案例？
- 是否存在技術風險或不確定性？計畫如何因應？

**B. 執行能力評估**：
- 執行機關是否具備必要的人力、專業與經驗？
- 時程規劃是否合理？是否有關鍵里程碑與風險預警機制？
- 是否需要跨機關協調？協調機制是否明確？

**C. 可複製性與擴展性**：
- 若為試辦計畫，擴大規模的可行性如何？
- 技術或方法是否可移轉至其他情境？

---

## 三、財務可行性評估 (Financial Feasibility)

**A. 成本估算合理性**：
- 成本項目是否完整？是否遺漏重要成本（如維護成本、機會成本）？
- 成本估算依據為何？假設是否合理？
- 與同類型計畫相比，單位成本是否偏高或偏低？

**B. 財源穩定性**：
- 財源籌措計畫是否明確？是否依賴不確定收入？
- 對整體財政的影響為何？是否排擠其他預算？
- 未來年度財務承諾（如長期契約義務）的風險

**C. 效益分析品質**：
- 效益量化的方法與假設是否合理？
- 是否過度樂觀？敏感度分析結果如何？
- 無法量化的效益如何評估？

---

## 四、綜合評估與建議

**A. 風險等級評定**：
- 綜合評估政策/技術/財務三面向的風險等級（高/中/低）

**B. 核心疑慮清單**：
- 列出本計畫最值得質疑的 3-5 項關鍵問題

**C. 審查結論與建議**：
- 【支持】【有條件支持】【需補充說明】【不建議推動】
- 若為有條件支持，明確列出必須滿足的前提條件
- 建議主辦機關應補充的資料或說明
"""
                    strategy_toolkit_instructions = ""
                    # Either triggered by specific template or by generic toggle
                    if template == "企業生命週期策略諮詢報告" or use_strategy_report:
                        toolkit_str = json.dumps(llm.STRATEGY_TOOLKIT, ensure_ascii=False, indent=2)
                        strategy_toolkit_instructions = f"""
11. **📊 策略框架分析 (Strategy Frameworks)**：
    請運用提供的「商業/政策策略工具」知識庫進行深度分析：
    - **知識庫框架**：{toolkit_str}
    - **核心任務**：
        1. 發展階段診斷：判斷目前讀取的專案、政策或企業正處於哪個發展週期。
        2. 外部環境與內部優勢：結合資料，分析關鍵外部影響因素或內部資源優勢。
        3. 工具應用：主動選取適用工具（如 PESTEL 進行環境掃描、Ansoff 評估擴張方向、SWOT 整合現狀）進行具體解讀。
        4. 未來路徑規劃：給出具有策略高度的對策建議。
"""

                    # Build KPI Effectiveness instructions
                    kpi_effectiveness_instructions = ""
                    has_kpi_analysis = "KPI 有效性評估 (KPI Effectiveness)" in sections
                    if has_kpi_analysis:
                        kpi_effectiveness_instructions = """
12. **📈 KPI 有效性評估 (KPI Effectiveness)**：
    請針對計畫所訂定的績效指標 (KPI) 進行深度評估，分析其是否能有效衡量計畫目標的達成：
    
    **A. KPI 與目標對應性分析**：
    - 列出計畫的核心目標與對應的績效指標
    - 評估每個 KPI 是否能直接反映目標達成程度
    - 指出目標與 KPI 之間的「斷鍵」或「錯位」情形
    
    **B. KPI 設計品質評估**：
    - **SMART 原則檢視**：KPI 是否具體(Specific)、可衡量(Measurable)、可達成(Achievable)、相關(Relevant)、有時限(Time-bound)？
    - **領先vs落後指標**：是否兼顧前瞻性指標（預測性）與結果性指標（驗證性）？
    - **量化程度**：指標是否足夠量化，還是過於主觀模糊？
    
    **C. 潛在問題診斷**：
    - **古德哈特定律風險**：是否存在「為達成指標而扭曲行為」的風險？
    - **遺漏關鍵面向**：計畫的重要影響是否有對應指標衡量？
    - **數據可得性**：指標數據是否能實際取得並定期追蹤？
    
    **D. 改善建議**：
    - 建議新增、修改或刪除的績效指標
    - 提出更能反映計畫成效的替代衡量方式
    - 建議的監測頻率與評估機制
"""

                    # Build Information Gaps instructions
                    info_gaps_instructions = ""
                    has_info_gaps = "資訊缺口與待釐清事項 (Information Gaps)" in sections
                    if has_info_gaps:
                        info_gaps_instructions = """
13. **❓ 資訊缺口與待釐清事項 (Information Gaps)**：
    請以審慎審查的角度，列出計畫內容中不合理、不完整或需要補充說明的部分：
    
    **A. 不合理之處（邏輯問題）**：
    | 問題點 | 問題來源（頁碼/章節） | 具體說明 | 影響程度 |
    |--------|---------------------|---------|---------|
    | 例如：目標與手段不一致 | 第X頁/Y章節 | 詳細描述 | 高/中/低 |
    
    請針對以下面向檢視：
    - 因果邏輯是否完整（投入→產出→成果的推論是否合理）
    - 數據是否一致（前後數字有無矛盾）
    - 假設是否過於樂觀或缺乏依據
    - 時程規劃是否合理
    
    **B. 資訊不足或缺漏項目**：
    | 缺漏項目 | 重要性 | 為何需要此資訊 | 建議補充內容 |
    |---------|-------|---------------|-------------|
    | 例如：成本細項拆解 | 高 | 無法評估預算合理性 | 應提供人事/業務/設備等細項 |
    
    請檢查以下資訊是否完整：
    - 背景說明與問題分析
    - 執行策略與方法論
    - 預算編列依據與細項
    - 預期效益的量化估算
    - 風險評估與因應措施
    - 利害關係人分析
    
    **C. 需進一步釐清的疑慮**：
    以問題清單形式列出需要主辦機關回應的事項：
    1. 關於 [主題]：[具體問題描述]？（來源：第X頁）
    2. 關於 [主題]：[具體問題描述]？（來源：第Y頁）
    
    **D. 資料補充優先順序**：
    依重要性和影響程度，建議主辦機關優先補充的前 5 項資料清單。
"""

                    citation_instr = ""
                    if enable_citations:
                        citation_instr = """
6. **來源引用**：請在引用具體數據或觀點時，標註來源頁碼或章節，例如：『根據報告顯示 (Page 5)...』。
7. **參考來源列表**：請在報告最後新增一個章節「📚 參考來源」，列出所有引用的來源頁碼與關鍵內容摘要。"""

                    instr = f"""你是一位資深報告顧問與政策分析專家。請根據提供的資料，撰寫一份專業的「{template}」。
語氣風格請保持「{tone}」。

報告必須包含以下章節：
{section_str}

【撰寫要求】：
1. **深度數據解讀**：分析數字背後的趨勢與意義。
2. **政策與社會意涵**：針對分析結果，提出對「政策計畫」或「社會環境」的影響，並納入「資源配置效率」與「利害關係人影響」的觀點。
3. **結構化呈現**：請多加利用 Markdown 之標題、條列清單以及「表格」來呈現關鍵數據對比。
4. **具體行動建議**：提供 3-5 項可落地執行的具體建議。
5. **🔍 延伸分析建議與資料需求**：針對「{template}」的主題，指出若要進行更深度的分析，還需要搜集哪些相關資料。
{financial_analysis_instructions}
{feasibility_assessment_instructions}
{strategy_toolkit_instructions}
{kpi_effectiveness_instructions}
{info_gaps_instructions}
{citation_instr}
請使用專業的繁體中文撰寫。"""
                    
                    if path:
                        report_content = llm.analyze_file(path, instr, provider, model_name, local_url, context_window=context_window)
                    else:
                        report_content = llm.analyze_text(pasted_text, instr, provider, model_name, local_url, context_window=context_window)
                    
                    st.session_state.current_report = report_content
                    st.session_state.report_template = template # For export filename
                    st.success("✅ 報告生成完成")

                    # FACT CHECKER (Simple Mode)
                    if enable_fact_checker:
                        with st.spinner("🛡️ AI 稽核員正在查核報告準確性..."):
                            try:
                                source_content = ""
                                if path:
                                    # Need basic read method, reuse analyze_file helper or read directly?
                                    # We can reuse llm's internal method but it's not exposed as public util easily.
                                    # Let's use llm.analyze_file but pass a dummy prompt? No.
                                    # Let's call the helper methods directly since we have the instance.
                                    # Actually better to rely on what we have.
                                    # Let's temporarily read it using the helper logic we saw in llm_service.
                                    ext = path.split('.')[-1].lower()
                                    if ext in ['pdf']: source_content = llm.extract_text_from_pdf(path)
                                    elif ext in ['docx', 'doc']: source_content = llm.extract_text_from_word(path)
                                    elif ext in ['xlsx', 'xls']: source_content = llm._preprocess_excel_with_unmerge(path)
                                    else: source_content = pasted_text if pasted_text else "[Unknown File]"
                                else:
                                    source_content = pasted_text

                                audit_result = llm.audit_report(source_content, report_content, provider, model_name, local_url)
                                st.session_state.current_report += f"\n\n---\n### 🛡️ AI 查核報告\n{audit_result}"
                                st.info("✅ 查核完成，結果已附於報告末尾。")
                            except Exception as e:
                                logger.error(f"Audit failed: {e}")
                                st.warning(f"查核過程發生錯誤: {e}")


    # 3. Display and Export
    if "current_report" in st.session_state:
        st.markdown("---")
        with st.container(border=True):
            st.markdown(st.session_state.current_report)
        
        st.divider()
        st.markdown("#### 📥 匯出與管理選項")
        
        c1, c2, c3 = st.columns([1, 1, 1])
        
        # Word Export Logic
        if DOCX_AVAILABLE:
            def create_docx(text):
                doc = Document()
                doc.add_heading(f'AI 生成報告: {st.session_state.get("report_template", "分析報告")}', 0)
                
                lines = text.split('\n')
                i = 0
                while i < len(lines):
                    line = lines[i]
                    if not line.strip(): 
                        i += 1; continue
                        
                    # Handle Headings
                    if line.startswith('# '): doc.add_heading(line[2:], level=1)
                    elif line.startswith('## '): doc.add_heading(line[3:], level=2)
                    elif line.startswith('### '): doc.add_heading(line[4:], level=3)
                    
                    # Handle Tables (Simple Markdown Table Detection)
                    elif '|' in line and (i+1 < len(lines) and '--' in lines[i+1]):
                        # Start of a table
                        header_line = line
                        sep_line = lines[i+1]
                        
                        # Extract table rows
                        table_rows = []
                        table_rows.append([c.strip() for c in header_line.split('|') if c.strip()])
                        
                        j = i + 2
                        while j < len(lines) and '|' in lines[j]:
                            table_rows.append([c.strip() for c in lines[j].split('|') if c.strip()])
                            j += 1
                        
                        # Create Table in Word
                        if table_rows:
                            table = doc.add_table(rows=len(table_rows), cols=max(len(r) for r in table_rows))
                            table.style = 'Table Grid'
                            for ridx, row_data in enumerate(table_rows):
                                row_cells = table.rows[ridx].cells
                                for cidx, val in enumerate(row_data):
                                    if cidx < len(row_cells):
                                        row_cells[cidx].text = val
                        
                        i = j - 1 # Jump j
                    else:
                        # Regular paragraph
                        doc.add_paragraph(line)
                    i += 1
                
                bio = io.BytesIO()
                doc.save(bio)
                return bio.getvalue()

            docx_data = create_docx(st.session_state.current_report)
            c1.download_button(
                label="📥 下載 Word (.docx)",
                data=docx_data,
                file_name=f"Report_{st.session_state.get('report_template','Report').replace(' ','_')}.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True
            )
        else:
            c1.warning("缺少 python-docx")
            
        c2.download_button(
            label="📄 下載 Markdown (.md)",
            data=st.session_state.current_report,
            file_name=f"Report_{st.session_state.get('report_template','Report').replace(' ','_')}.md",
            mime="text/markdown",
            use_container_width=True
        )
        
        if c3.button("🗑️ 清除報告結果", use_container_width=True):
            del st.session_state.current_report
            st.rerun()

    # Help Tip
    if not st.session_state.get("current_report"):
        st.markdown("""
        ---
        ### 📖 如何使用此功能？
        1. **上傳資料**：回到「資料來源」確認已載入 Excel、PDF 或文字。
        2. **選擇範本**：根據您的需求選擇適合的報告類型。
        3. **自訂內容**：勾選您希望在報告中出現的章節。
        4. **生成與匯出**：點擊按鈕，AI 將自動完成撰寫，您隨後可以下載為 Word 文件進行細部調整。
        """)
