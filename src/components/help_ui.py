import streamlit as st

def render(**kwargs):
    """Render the comprehensive usage instructions."""
    st.markdown('<h1 style="text-align: center;">📖 使用說明手冊</h1>', unsafe_allow_html=True)
    st.markdown('<p style="text-align: center; color: #666;">歡迎使用 Document LLM Agent！本指南將協助您快速上手各項強大功能。</p>', unsafe_allow_html=True)
    
    st.divider()

    # --- Section: Quick Start ---
    with st.expander("🚀 快速開始：三步驟啟動分析", expanded=True):
        col1, col2, col3 = st.columns(3)
        with col1:
            st.markdown("### 1. 載入資料")
            st.write("在右上角的 **📥 資料來源** 中選擇『上傳檔案』或『貼上文字』。支援 XLSX, PDF, DOCX, CSV 等格式。")
        with col2:
            st.markdown("### 2. 配置模型")
            st.write("在 **⚙️ 模型配置** 中選擇 AI 提供商（如 Gemini, OpenAI 或本地 Ollama）並輸入金鑰。")
        with col3:
            st.markdown("### 3. 開始分析")
            st.write("從左側邊欄選擇您要執行的功能模式，AI 將根據您的資料進行智慧處理。")

    # --- Section: Deep Dive into Modes ---
    st.markdown("## 🔍 功能模組詳解")
    
    tab1, tab2, tab3, tab4, tab5 = st.tabs(["📝 專業報告撰寫", "📈 統計與視覺化", "📊 Excel 處理", "💬 智慧對話", "🛠️ 公用工具"])
    
    with tab1:
        st.markdown("### 📝 專業報告撰寫 (Advanced Reporting)")
        st.write("這是本系統最強大的寫作引擎，結合了 **STORM** 與 **GPT-Researcher** 的研究方法。")
        
        st.markdown("#### 🚀 核心功能")
        st.info("**1. 大綱優先模式 (STORM)**：系統會先生成一份架構嚴謹的大綱供您審閱與修改，確認邏輯無誤後再進行撰寫，避免內容偏題。")
        st.success("**2. 深度研究模式 (Deep Research)**：針對長篇報告，AI 會「逐章」進行深度撰寫，而非一次生成。適合需要數千字詳盡內容的場景。")
        st.warning("**3. 聯網補充 (Web Search)**：啟用後，AI 在撰寫每一章時會自動上網搜尋最新資料（如市場趨勢、新聞），彌補文件內容的不足。")
        st.write("- **📚 來源引用 (Citation)**：自動標註內容來源頁碼 (e.g., `[Page 5]`)，並在文末列出參考文獻。")

    with tab2:
        st.markdown("### 📈 統計與視覺化 (Advanced Stats)")
        st.write("專為數據分析師設計的整合介面，包含四大模組：")
        st.markdown("""
        1. **📊 資料總覽與診斷**：
           - 自動檢查缺失值、唯一值與資料型態。
           - **AutoViz**：一鍵生成多角度的 exploratory charts。
           - **Outlier Detection**：自動偵測並標記離群值。
        2. **📈 進階探索分析**：
           - **Correlation Heatmap**：相關係數矩陣，並提供「發送至迴歸模型」的變數挑選建議。
           - GroupBy 分組統計與趨勢圖。
        3. **🤖 預測模型**：
           - **T-Test / ANOVA**：差異檢定。
           - **Regression**：線性與邏輯斯迴歸分析。
           - **Prophet**：時間序列預測。
        4. **🛠️ 進階工具**：
           - PCA 主成分分析、ML 異常偵測 (Isolation Forest)、特徵工程。
        """)

    with tab3:
        st.markdown("### 📊 Excel 專項工具")
        st.info("**Excel 多檔彙總 (Multi-Merge)**: 適合處理大量格式相似的 Excel 報表。您可以上傳多個檔案，AI 會自動偵測欄位並協助彙總成單一表格。")
        st.success("**Excel 數值驗算 (Validator)**: 診斷數值錯誤原因，確保數據準確性。")

    with tab4:
        st.markdown("### 💬 智慧分析工作台")
        st.write("- **💬 對話分析**: 自由提問，或透過功能面板一鍵生成摘要。")
        st.write("- **🔍 RAG 問答**: 針對大型文件（如長篇 PDF），精確找出檔案中的答案。")
        st.write("- **📝 文件比對**: 上傳兩份文件，AI 自動分析其「實質差異」（如條款變更、數據增減）。")

    with tab5:
        st.markdown("### 🛠️ 公用工具")
        st.write("- **🌐 文件翻譯**: 支援多國語言對譯，保持文件結構。")
        st.write("- **✏️ 文件校對**: 修正錯別字並提升文筆流暢度。")

    # --- Section: Tips & Tricks ---
    st.markdown("---")
    col_left, col_right = st.columns(2)
    with col_left:
        st.markdown("### 💡 使用小技巧")
        st.write("- 使用 **⚡ 快捷操作** 中的『清空對話』可重置上下文，避免干扰。")
        st.write("- 如果 AI 回覆不如預期，可以試著切換至更強大的模型（如 Gemini 2.0 Pro）。")
        st.write("- 本系統支援 **本地端模型 (Ollama/LM Studio)**，確保您的隱私數據無需離線上傳。")
    with col_right:
        st.markdown("### ⚠️ 注意事項")
        st.warning("1. 上傳機密文件前，請確認模型提供商的隱私政策。")
        st.warning("2. 外部 API (Gemini/OpenAI) 需要有效的 API Key 才能運行。")
        st.warning("3. Excel 彙總建議檔案欄位名稱一致性越高，效果越佳。")

    st.markdown('<div style="text-align: center; margin-top: 50px; color: #aaa; font-size: 0.8rem;">Document LLM Agent v1.0 | 讓數據與文件處理更聰明</div>', unsafe_allow_html=True)
