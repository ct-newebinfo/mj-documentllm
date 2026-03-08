import streamlit as st
import os
import shutil
import glob
import tempfile
import sys
import matplotlib
matplotlib.use('Agg')

import re
import io
import pandas as pd
import numpy as np
import plotly.express as px
import plotly.graph_objects as go
from scipy import stats
from sklearn.linear_model import LinearRegression, LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from src.utils import logging
from src.services import llm_service
from src.utils import session
from src.utils.plotter import ChartPlotter, COLOR_SCHEMES, CONTINUOUS_SCALES
from src.utils.report_exporter import generate_html_report, generate_markdown_report
from datetime import datetime

logger = logging.logger

def render_export_buttons(content: str, title: str, key_prefix: str):
    """Render export buttons for AI interpretation content."""
    exp_col1, exp_col2 = st.columns(2)
    with exp_col1:
        html_report = generate_html_report(title, content)
        st.download_button(
            "📄 匯出 HTML 報告",
            html_report,
            file_name=f"{key_prefix}_{datetime.now().strftime('%Y%m%d_%H%M')}.html",
            mime="text/html",
            use_container_width=True,
            key=f"dl_html_{key_prefix}"
        )
    with exp_col2:
        md_report = generate_markdown_report(title, content)
        st.download_button(
            "📝 匯出 Markdown",
            md_report,
            file_name=f"{key_prefix}_{datetime.now().strftime('%Y%m%d_%H%M')}.md",
            mime="text/markdown",
            use_container_width=True,
            key=f"dl_md_{key_prefix}"
        )

def render(df: pd.DataFrame, provider: str, model_name: str, local_url: str, api_key: str = None, context_window: int = 16384):
    """
    Render the Statistical Analysis UI.
    Organized into Top-Level Tabs:
    1. Visualization (Suggestions, Configuration, Plotting, Interpretation)
    2. Statistics (Diagnostics, Correlation, Crosstabs)
    3. Data Prep (Feature Engineering, Cleaning, Binning)
    """
    st.subheader("🔬 專業數據與統計分析")
    
    if df is None or df.empty:
        st.info("""
        📥 **尚未載入資料**
        
        請點擊右上角「📥 資料來源」按鈕，上傳 Excel、CSV 或 JSON 檔案即可開始分析。
        
        **支援的分析功能：**
        - 📈 趨勢分析、結構分析、比較分析
        - 🔗 相關性矩陣、統計診斷
        - 🧪 T-檢定、ANOVA、回歸分析
        """)
        return

    # initialize state variables
    if "chart_suggestions" not in st.session_state:
        st.session_state.chart_suggestions = None
    if "chart_figure" not in st.session_state:
        st.session_state.chart_figure = None
    if "chart_interpretation" not in st.session_state:
        st.session_state.chart_interpretation = None
    if "feature_code_list" not in st.session_state:
        st.session_state.feature_code_list = []

    # Step 0: Apply existing features to df
    base_df = df.copy() # Keep a base copy for filtering options
    if st.session_state.feature_code_list:
        try:
            for code_snippet in st.session_state.feature_code_list:
                exec_context = {"df": base_df, "pd": pd, "np": np}
                exec(code_snippet, exec_context)
        except Exception as e:
            st.error(f"❌ 應用特徵工程失敗: {e}")

    # Step 0.5: Global Data Slicing (Logic only - UI moved into Visualization tab)
    if "global_filter_cols" not in st.session_state:
        st.session_state.global_filter_cols = []
    
    filtered_df = base_df.copy()
    if st.session_state.global_filter_cols:
        for col in st.session_state.global_filter_cols:
            filter_key = f"filter_val_{col}"
            if filter_key in st.session_state and st.session_state[filter_key]:
                filtered_df = filtered_df[filtered_df[col].isin(st.session_state[filter_key])]
    
    # Update df reference for all subsequent tabs
    df = filtered_df

    # Top-Level Tabs - New Structure
    tab_overview, tab_explore, tab_model, tab_advanced = st.tabs([
        "📊 資料總覽與診斷 (Diagnostic Overview)", 
        "📈 進階探索分析 (Exploratory Analysis)",
        "🤖 預測模型與推論 (Predictive Modeling)",
        "🛠️ 進階工具 (Advanced Tools)"
    ])

    # --- Tab 1: Diagnostic Overview ---
    with tab_overview:
        st.markdown("### 📊 資料總覽與品質診斷")
        
        # 1. Basic Stats
        col_info1, col_info2, col_info3 = st.columns(3)
        col_info1.metric("樣本數", f"{len(df):,}")
        col_info2.metric("欄位數", len(df.columns))
        col_info3.metric("數值欄位", len(df.select_dtypes(include='number').columns))
        
        st.divider()

        st.divider()

        # 2. Data Quality & Diagnostics (Consolidated)
        with st.expander("🩺 描述性統計與品質診斷", expanded=True):
            st.info("💡 提供資料分佈、缺失值檢測、異常值偵測與常態性檢定。")
            
            # Sub-tabs for clarity
            diag_tab1, diag_tab2, diag_tab3 = st.tabs(["📊 基礎統計 & 品質報告", "🔍 異常值與分佈診斷", "🤖 AI 深度解讀"])
            
            num_df = df.select_dtypes(include=['number'])
            
            # Tab 1: Basic Stats & Quality Report
            with diag_tab1:
                if st.button("🚀 生成完整品質報告", key="btn_dq_gen"):
                    with st.spinner("正在掃描資料品質..."):
                        # Check if num_df has columns
                        if num_df.empty or len(num_df.columns) == 0:
                            st.warning("⚠️ 沒有數值欄位可供分析")
                        else:
                            # 1. Descriptive Stats
                            desc = num_df.describe().T
                        desc['Skewness'] = num_df.skew()
                        desc['Kurtosis'] = num_df.kurtosis()
                        desc['Missing %'] = (num_df.isnull().sum()/len(num_df))*100
                        st.session_state.diag_results = desc
                        
                        # 2. Detailed Quality Table
                        quality_data = []
                        for col in df.columns:
                            dtype = df[col].dtype
                            missing_count = df[col].isnull().sum()
                            missing_percent = (missing_count / len(df)) * 100
                            unique_count = df[col].nunique()
                            if pd.api.types.is_numeric_dtype(df[col]):
                                min_val = df[col].min(); max_val = df[col].max(); mean_val = df[col].mean(); std_val = df[col].std()
                                quality_data.append([col, dtype, missing_count, f"{missing_percent:.2f}%", unique_count, min_val, max_val, mean_val, std_val, "N/A"])
                            elif pd.api.types.is_datetime64_any_dtype(df[col]):
                                min_val = df[col].min(); max_val = df[col].max()
                                quality_data.append([col, dtype, missing_count, f"{missing_percent:.2f}%", unique_count, min_val, max_val, "N/A", "N/A", "N/A"])
                            else:
                                top_5 = df[col].value_counts().head(5).index.tolist()
                                quality_data.append([col, dtype, missing_count, f"{missing_percent:.2f}%", unique_count, "N/A", "N/A", "N/A", "N/A", str(top_5)])
                        
                        st.session_state.data_quality_report = pd.DataFrame(quality_data, columns=["欄位名稱", "資料類型", "缺失值數量", "缺失值比例", "唯一值數量", "最小值", "最大值", "平均值", "標準差", "前5唯一值/備註"])
                        st.session_state.diag_interpretation = None
                        st.rerun()

                if "diag_results" in st.session_state:
                    st.markdown("##### 基礎統計指標")
                    st.dataframe(st.session_state.diag_results.style.background_gradient(cmap='Blues', subset=['Skewness', 'Kurtosis']), use_container_width=True)
                
                if st.session_state.get("data_quality_report") is not None:
                    st.divider()
                    st.markdown("##### 詳細資料品質表")
                    st.dataframe(st.session_state.data_quality_report, use_container_width=True)

            # Tab 2: Advanced Diagnostics
            with diag_tab2:
                diag_mode = st.radio("診斷項目", ["異常值偵測 (Outliers)", "數據分佈常態性檢定"], horizontal=True, key="quality_diag_mode_ov")
                if not num_df.empty:
                    if diag_mode == "異常值偵測 (Outliers)":
                        col_to_check = st.selectbox("選擇偵測欄位", num_df.columns, key="outlier_col_ov")
                        if st.button("🚀 執行異常偵測", key="btn_outlier_ov"):
                            Q1 = df[col_to_check].quantile(0.25); Q3 = df[col_to_check].quantile(0.75); IQR = Q3 - Q1
                            lower = Q1 - 1.5 * IQR; upper = Q3 + 1.5 * IQR
                            outliers = df[(df[col_to_check] < lower) | (df[col_to_check] > upper)]
                            
                            c1, c2, c3 = st.columns(3)
                            c1.metric("低端門檻", f"{lower:.2f}"); c2.metric("高端門檻", f"{upper:.2f}"); c3.metric("異常筆數", f"{len(outliers)}")
                            
                            if not outliers.empty:
                                st.dataframe(outliers.head(10), use_container_width=True)
                                fig = px.box(df, y=col_to_check, points="all", title=f"{col_to_check} 異常值分布圖")
                                fig.add_hline(y=lower, line_dash="dash", line_color="red"); fig.add_hline(y=upper, line_dash="dash", line_color="red")
                                st.plotly_chart(fig, use_container_width=True)
                            else: st.success("✅ 未偵測到顯著異常。")

                    elif diag_mode == "數據分佈常態性檢定":
                        col_to_check = st.selectbox("選擇檢定欄位", num_df.columns, key="norm_col_ov")
                        if st.button("🚀 執行檢定", key="btn_norm_ov"):
                            data = df[col_to_check].dropna()
                            if len(data) > 3:
                                stat, p_val = stats.shapiro(data)
                                st.metric("P-Value", f"{p_val:.4f}", delta="符合常態" if p_val > 0.05 else "非常態 (需轉化)", delta_color="normal" if p_val > 0.05 else "inverse")
                                fig = px.histogram(df, x=col_to_check, marginal="box", title=f"{col_to_check} 分佈圖")
                                st.plotly_chart(fig, use_container_width=True)
                            else: st.error("樣本太少")
                else: st.warning("無數值欄位")

            # Tab 3: AI Interpretation
            with diag_tab3:
                if "diag_results" in st.session_state:
                    if st.button("🤖 AI 深度診斷解讀", key="btn_diag_ai_overview_new", type="primary"):
                        with st.spinner("AI 正在深度掃描統計指標並進行分析..."):
                            llm = llm_service.LLMService(); llm.env_api_key = api_key
                            results_str = st.session_state.diag_results.to_markdown()
                            cq_str = st.session_state.data_quality_report.to_markdown() if st.session_state.get("data_quality_report") is not None else "N/A"
                            
                            diag_prompt = f"""請針對以下描述性統計與資料品質診斷結果進行深度分析。
【基礎統計】
{results_str}
【品質報告摘要】
{cq_str}

請提供以下面向的解讀（使用繁體中文，專業且具洞察力）：
1. **📌 資料品質評估**：檢查是否存在嚴重的缺失值或異常值。
2. **📈 分佈特徵解讀**：根據 Skewness（偏度）與 Kurtosis（峰度）判斷分佈特性。
3. **⚠️ 潛在風險**：指出哪些欄位與業務邏輯可能存在的數據風險。
4. **💡 統計意涵與政策建議**：這些分佈特徵對於決策有何啟發？

請使用 Markdown 格式輸出。"""
                            st.session_state.diag_interpretation = llm.analyze_text("", diag_prompt, provider, model_name, local_url, context_window=context_window)
                    
                    if st.session_state.get("diag_interpretation"):
                        st.markdown("### 🤖 Diagnostic Insight")
                        st.markdown(st.session_state.diag_interpretation)
                        st.divider()
                        render_export_buttons(st.session_state.diag_interpretation, "統計診斷報告", "diag_analysis")
                else:
                    st.info("請先於「基礎統計 & 品質報告」分頁生成報告。")

        st.divider()


        # 3. AutoViz Integration
        with st.expander("🎨 AutoViz 自動圖表生成", expanded=False):
            st.markdown("#### 自動生成變數視覺化")
            col_av1, col_av2 = st.columns([2, 1])
            with col_av1:
                av_target = st.selectbox("目標變數 (預測目標)", [None] + df.columns.tolist(), key="autoviz_target_ov")
            with col_av2:
                av_max_charts = st.slider("最大圖表數", 5, 30, 15, key="autoviz_max_ov")
            
            if st.button("🔮 執行 AutoViz 分析", type="primary", use_container_width=True, key="btn_autoviz_ov"):
                try:
                    from autoviz import AutoViz_Class
                    from contextlib import redirect_stdout, redirect_stderr

                    output_dir = os.path.join(os.getcwd(), "AutoViz_Plots")
                    if not os.path.exists(output_dir): os.makedirs(output_dir)
                    
                    log_capture = io.StringIO()
                    with st.spinner("AutoViz 正在分析資料並生成圖表..."):
                        with tempfile.NamedTemporaryFile(suffix='.csv', delete=False, dir='.') as tmp:
                            df.to_csv(tmp.name, index=False)
                            tmp_path = os.path.abspath(tmp.name)
                        
                        AV = AutoViz_Class()
                        target_col = av_target if av_target else ""
                        with redirect_stdout(log_capture), redirect_stderr(log_capture):
                            try:
                                dft = AV.AutoViz(tmp_path, depVar=target_col, verbose=2, lowess=False, chart_format="svg", max_rows_analyzed=min(len(df), 10000), max_cols_analyzed=min(len(df.columns), 30))
                            except Exception as e: print(f"AutoViz debug: {e}")
                        
                        if os.path.exists(tmp_path): os.unlink(tmp_path)
                        
                        # Move files
                        files_in_root = [f for f in os.listdir('.') if (f.endswith('.png') or f.endswith('.svg')) and 'AutoViz' in f]
                        for f in files_in_root:
                            try: shutil.move(f, os.path.join(output_dir, f))
                            except: pass
                        
                        files = os.listdir(output_dir) if os.path.exists(output_dir) else []
                        if len(files) > 0:
                            st.success(f"✅ AutoViz 分析完成！已生成 {len(files)} 張圖表。")
                            st.rerun()
                        else:
                            st.error("❌ 未生成圖表，請檢查日誌。")
                            with st.expander("日誌"): st.code(log_capture.getvalue())

                except Exception as e:
                    st.error(f"AutoViz 錯誤: {e}")

            # AutoViz Gallery Display
            plot_dir = "AutoViz_Plots"
            if os.path.exists(plot_dir):
                image_files = []
                for ext in ['*.svg', '*.png']: image_files.extend(glob.glob(os.path.join(plot_dir, "**", ext), recursive=True))
                
                if image_files:
                    st.success(f"📁 已生成 {len(image_files)} 張圖表")
                    c_av_btn1, c_av_btn2 = st.columns(2)
                    if c_av_btn1.button("📂 開啟資料夾", key="open_av_dir"):
                         import subprocess, platform
                         abs_path = os.path.abspath(plot_dir)
                         if platform.system() == "Darwin": subprocess.call(["open", abs_path])
                         elif platform.system() == "Windows": os.startfile(abs_path)
                         else: subprocess.call(["xdg-open", abs_path])
                    
                    if c_av_btn2.button("🗑️ 清除圖表", key="clean_av_dir"):
                        import shutil
                        shutil.rmtree(plot_dir)
                        st.rerun()

                    view_mode = st.radio("檢視模式", ["Grid", "Large"], horizontal=True, label_visibility="collapsed", key="vm_av")
                    n_cols = 2 if view_mode == "Grid" else 1
                    cols = st.columns(n_cols)
                    for idx, img_path in enumerate(sorted(image_files)):
                        with cols[idx % n_cols]:
                            st.image(img_path, caption=os.path.basename(img_path), use_container_width=True)


        # 4. Custom Chart Analysis
        st.divider()
        st.markdown("### 📊 自定義圖表分析")
        
        with st.expander("🛠️ 選擇分析模板 (Select Analysis Template)", expanded=True):
            chart_type = st.selectbox(
                "選擇圖表類型", 
                ["Bar", "Line", "Area", "Pie", "Scatter", "Heatmap", "Box", "Violin", "Histogram", "Funnel", "Radar", "Treemap", "Sunburst", "Sankey", "Gauge"],
                index=0,
                key="chart_type_select"
            )
            
            # Dynamic selectors based on chart type
            x_col, y_cols, color_col, value_col, path_cols = None, None, None, None, None
            num_cols = df.select_dtypes(include='number').columns.tolist()
            # 修復：使用 pd.api.types 進行安全的型別檢查
            cat_cols = []
            for c in df.columns:
                try:
                    if pd.api.types.is_object_dtype(df[c]) or pd.api.types.is_categorical_dtype(df[c]) or df[c].nunique() < 20:
                        cat_cols.append(c)
                except:
                    # 如果檢查失敗，跳過此欄位
                    pass
            
            c1, c2 = st.columns(2)
            
            if chart_type in ["Bar", "Line", "Area", "Scatter", "Funnel"]:
                with c1: x_col = st.selectbox("X 軸 (類別/時間)", df.columns, key="x_col")
                with c2: y_cols = st.multiselect("Y 軸 (數值)", num_cols, default=num_cols[:1] if num_cols else None, key="y_cols")
                color_col = st.selectbox("分組/顏色 (選填)", [None] + cat_cols, key="color_col")
                
            elif chart_type in ["Pie", "Donut"]:
                with c1: x_col = st.selectbox("類別標籤 (Labels)", cat_cols, key="pie_labels")
                with c2: y_cols = st.selectbox("數值大小 (Values)", num_cols, key="pie_values") # y_cols used as single value here
                
            elif chart_type in ["Box", "Violin"]:
                with c1: x_col = st.selectbox("分組 (X)", [None] + cat_cols, key="box_x")
                with c2: y_cols = st.selectbox("數值分佈 (Y)", num_cols, key="box_y")
                color_col = st.selectbox("顏色分組 (選填)", [None] + cat_cols, key="box_color")
                
            elif chart_type == "Histogram":
                with c1: x_col = st.selectbox("數值分佈 (X)", num_cols, key="hist_x")
                color_col = st.selectbox("堆疊分組 (Color)", [None] + cat_cols, key="hist_color")
                
            elif chart_type == "Heatmap":
                st.info("💡 適用於矩陣資料或相關性分析")
                with c1: x_col = st.selectbox("X 軸", cat_cols, key="heat_x")
                with c2: y_cols = st.selectbox("Y 軸", cat_cols, key="heat_y") # y_cols as single col
                value_col = st.selectbox("熱力數值 (Value)", num_cols, key="heat_val")
                
            elif chart_type in ["Treemap", "Sunburst"]:
                path_cols = st.multiselect("層級路徑 (Hierarchy)", cat_cols, key="tree_path")
                value_col = st.selectbox("區塊大小 (Value)", num_cols, key="tree_val")
                color_col = st.selectbox("顏色映射 (選填)", [None] + num_cols + cat_cols, key="tree_color")
                
            elif chart_type == "Radar":
                with c1: x_col = st.selectbox("維度軸 (Theta)", cat_cols, key="radar_theta")
                with c2: y_cols = st.multiselect("數值指標 (R)", num_cols, key="radar_r")
                color_col = st.selectbox("分組 (Color)", [None] + cat_cols, key="radar_color")

            elif chart_type == "Sankey":
                with c1: x_col = st.multiselect("節點層級 (Source -> Target)", cat_cols, key="sankey_nodes") # reusing x_col as list
                with c2: value_col = st.selectbox("流量 (Value)", num_cols, key="sankey_val")
                y_cols = None # Not used

            elif chart_type == "Gauge":
                value_col = st.selectbox("儀表數值", num_cols, key="gauge_val")

        # Color scheme selection
        st.markdown("**5. 外觀設定**")
        c_cs1, c_cs2 = st.columns(2)
        with c_cs1:
            if chart_type == "Heatmap":
                color_scale_name = st.selectbox("選擇色階", list(CONTINUOUS_SCALES.keys()), index=0)
                selected_color_scale = CONTINUOUS_SCALES[color_scale_name]
                selected_color_scheme = None
            else:
                color_scheme_name = st.selectbox("選擇配色", list(COLOR_SCHEMES.keys()), index=0)
                selected_color_scheme = COLOR_SCHEMES[color_scheme_name]
                selected_color_scale = None

        if st.button("🎨 執行資料繪圖與分析", key="btn_draw", type="primary", use_container_width=True):
            try:
                # Calculate active filter summary for the title
                filter_info = []
                if st.session_state.global_filter_cols:
                    for col in st.session_state.global_filter_cols:
                        vals = st.session_state.get(f"filter_val_{col}", [])
                        if vals and len(vals) < base_df[col].nunique():
                            filter_info.append(f"{col}: {', '.join(map(str, vals))}")
                filter_suffix = f" ({' | '.join(filter_info)})" if filter_info else ""

                plotter = ChartPlotter(); fig = None
                if chart_type in ["Bar", "Line", "Area"]:
                    t = f"{chart_type} Chart{filter_suffix}"
                    if chart_type == "Bar": fig = plotter.plot_bar_plotly(df, x_col, y_cols, color_col, title=t, color_scheme=selected_color_scheme)
                    elif chart_type == "Line": fig = plotter.plot_line_plotly(df, x_col, y_cols, color_col, title=t, color_scheme=selected_color_scheme)
                    elif chart_type == "Area": fig = plotter.plot_area_plotly(df, x_col, y_cols, color_col, title=t, color_scheme=selected_color_scheme)
                elif chart_type == "Pie": fig = plotter.plot_pie_plotly(df, x_col, y_cols, title=f"Pie Chart{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Scatter": fig = plotter.plot_scatter_plotly(df, x_col, y_cols, color_col, title=f"Scatter Plot{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Heatmap": fig = plotter.plot_heatmap_plotly(df, x_col, y_cols, value_col, title=f"Heatmap{filter_suffix}", color_scale=selected_color_scale)
                elif chart_type == "Treemap": fig = plotter.plot_treemap_plotly(df, path_cols, value_col, title=f"Treemap{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Sunburst": fig = plotter.plot_sunburst_plotly(df, path_cols, value_col, title=f"Sunburst Chart{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Box": fig = plotter.plot_box_plotly(df, y_cols, x_col, color_col, title=f"Box Plot{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Violin": fig = plotter.plot_violin_plotly(df, y_cols, x_col, color_col, title=f"Violin Plot{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Histogram": fig = plotter.plot_histogram_plotly(df, x_col, color_col, title=f"Histogram{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Radar": fig = plotter.plot_radar_plotly(df, y_cols, x_col, color_col, title=f"Radar Chart{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Funnel": fig = plotter.plot_funnel_plotly(df, x_col, y_cols, title=f"Funnel Chart{filter_suffix}", color_scheme=selected_color_scheme)
                elif chart_type == "Gauge": fig = plotter.plot_gauge_plotly(df[value_col].sum(), title=f"Gauge: {value_col}{filter_suffix}")
                elif chart_type == "Sankey": fig = plotter.plot_sankey_plotly(df, x_col, y_cols, value_col, title=f"Sankey Diagram{filter_suffix}", color_scheme=selected_color_scheme)
                
                if fig: st.session_state.chart_figure = fig; st.session_state.chart_interpretation = None; st.success("✅ 繪製完成")
            except Exception as e: st.error(f"❌ 繪圖失敗: {e}"); logger.error(f"Plot error: {e}")

        if st.session_state.chart_figure:
            st.plotly_chart(st.session_state.chart_figure, use_container_width=True)
            st.divider()
            st.markdown("#### 🤖 AI 智慧解讀與政策建議")
            if st.button("🧐 執行深度數據洞察與政策分析", key="btn_interp", use_container_width=True):
                with st.spinner("AI 正在觀察數據並思考政策建議..."):
                    llm = llm_service.LLMService(); llm.env_api_key = api_key
                    cols_to_check = []
                    for c in [x_col, y_cols, value_col, path_cols, color_col]:
                        if isinstance(c, list): cols_to_check.extend(c)
                        elif isinstance(c, str): cols_to_check.append(c)
                    
                    used_cols = list(set([c for c in cols_to_check if c and c in df.columns]))
                    summary = df[used_cols].describe().to_markdown() if used_cols else "無數據摘要"
                    st.session_state.chart_interpretation = llm.interpret_results(
                        question="請從『計畫成本效益』與『政府財政負擔審查者』的觀點，針對此統計資料提供關鍵發現、成因洞察、政策與營運建議（含財政衝擊評估）、具體後續行動方案，以及「延伸分析建議與資料需求」（說明若要深化分析還需要哪些資料）。",
                        results_summary=f"分析類型: {chart_type}\n欄位資訊: {used_cols}\n數據摘要:\n{summary}", 
                        provider=provider, 
                        model_name=model_name, 
                        local_url=local_url,
                        context_window=context_window
                    )
            if st.session_state.chart_interpretation:
                st.markdown(f'<div style="background:rgba(102,126,234,0.05);border:1px solid rgba(102,126,234,0.2);border-radius:12px;padding:20px;">{st.session_state.chart_interpretation}</div>', unsafe_allow_html=True)
                st.divider()
                render_export_buttons(st.session_state.chart_interpretation, "圖表分析報告", "chart_analysis")

    # --- Tab 2: Exploratory Analysis ---
    with tab_explore:
        st.markdown("### 📈 進階探索分析")
        
        tab_exp1, tab_exp2, tab_exp3, tab_exp4 = st.tabs([
            "🔗 相關性熱力圖", 
            "🗂️ 分組摘要 (Group)", 
            "🥧 結構與趨勢", 
            "🔄 交叉透視 (Pivot)"
        ])

        # 1. Correlation Heatmap
        with tab_exp1:
            st.info("💡 分析數值變數之間的線性相關程度。")
            if st.button("🗺️ 生成相關性熱力圖", key="btn_corr_exp"):
                num_df = df.select_dtypes(include=['number'])
                if num_df.shape[1] > 1:
                    corr_mat = num_df.corr()
                    fig = px.imshow(corr_mat, text_auto=True, color_continuous_scale='RdBu_r', zmin=-1, zmax=1, title="Pearson Correlation Matrix", height=850)
                    st.session_state.corr_figure = fig
                    st.session_state.corr_matrix = corr_mat
                    st.session_state.corr_interpretation = None
                else: st.warning("至少需要兩個數值欄位")

            if st.session_state.get("corr_figure"):
                st.plotly_chart(st.session_state.corr_figure, use_container_width=True)
                st.divider()
                if st.button("🧐 AI 相關性關係解讀", key="btn_corr_ai_exp", use_container_width=True):
                    with st.spinner("AI 正在分析變數間的關聯性..."):
                        llm = llm_service.LLMService(); llm.env_api_key = api_key
                        corr_str = st.session_state.corr_matrix.to_markdown()
                        p = f"請針對以下變數相關性矩陣進行專業解讀：\n\n{corr_str}\n\n請分析：\n1. **核心正相關**：哪些變數呈現強烈連動？\n2. **顯著負相關**：是否存在消長關係？\n3. **隱藏關聯**：是否有出乎意料的弱相關或強相關？\n4. **決策建議**：這對資源分配或重點關注對象有何啟示？\n5. **變數選擇建議 (重要)**：若要進行「線性回歸」或「邏輯斯回歸」，根據相關性，建議優先將哪些變數納入模型？哪些變數因共線性太高(彼此太像)應該排除？\n\n請用繁體中文回覆。"
                        st.session_state.corr_interpretation = llm.analyze_text("", p, provider, model_name, local_url, context_window=context_window)
                
                if st.session_state.get("corr_interpretation"):
                    with st.chat_message("assistant"): st.markdown(st.session_state.corr_interpretation)
                    render_export_buttons(st.session_state.corr_interpretation, "相關性分析報告", "corr_analysis")
                    
                    if st.button("📋 傳送建議變數至回歸分析", key="btn_send_corr_to_reg"):
                        st.session_state.regression_advice = st.session_state.corr_interpretation
                        st.toast("✅ 已傳送至回歸分析區域！請切換至「預測模型」分頁查看。", icon="📨")


        # 2. GroupBy Analysis
        with tab_exp2:
            st.info("💡 依據類別分組，比較不同群體的統計表現。")
            g_col = st.selectbox("分組欄位 (Group By)", df.columns.tolist(), key="g_col_exp")
            t_col = st.selectbox("目標數值 (Target)", df.select_dtypes(include=['number']).columns.tolist(), key="t_col_exp")
            agg = st.selectbox("合計方式", ["平均值 (Mean)", "總和 (Sum)", "中位數 (Median)", "標準差 (Std)"], key="agg_exp")
            
            if st.button("📈 執行分組分析", key="btn_cross_exp"):
                m = "mean" if "Mean" in agg else "sum" if "Sum" in agg else "median" if "Median" in agg else "std"
                res = df.groupby(g_col)[t_col].agg([m, 'count']).reset_index()
                st.session_state.cross_res = res
                st.session_state.cross_interpretation = None

            if st.session_state.get("cross_res") is not None:
                st.dataframe(st.session_state.cross_res, use_container_width=True)
                if st.button("💡 AI 分組差異洞察", key="btn_cross_ai_exp", use_container_width=True):
                    with st.spinner("AI 正在比較各組別差異..."):
                        llm = llm_service.LLMService(); llm.env_api_key = api_key
                        res_str = st.session_state.cross_res.to_markdown()
                        p = f"分組：{g_col}\n目標：{t_col}\n結果：\n{res_str}\n請分析領先/落後組別、差距原因與改善政策 (繁體中文)。"
                        st.session_state.cross_interpretation = llm.analyze_text("", p, provider, model_name, local_url, context_window=context_window)
                
                if st.session_state.get("cross_interpretation"):
                    st.markdown(st.session_state.get("cross_interpretation"))

        # 3. Structure & Trends (From Quick Templates)
        with tab_exp3:
            st.info("💡 快速觀察時間趨勢與結構佔比。")
            # Reuse template logic logic simplified
            # Safe column filtering - handle duplicate columns
            cat_cols = []
            for c in df.columns:
                try:
                    col_data = df[c]
                    if isinstance(col_data, pd.DataFrame):
                        col_data = col_data.iloc[:, 0]
                    if col_data.nunique() < 50:
                        cat_cols.append(c)
                except:
                    pass
            num_cols = df.select_dtypes(include=['number']).columns.tolist()
            
            c_tr1, c_tr2 = st.columns(2)
            with c_tr1:
                st.markdown("**趨勢分析**")
                tr_x = st.selectbox("時間/序列軸", df.columns.tolist(), key="tr_x")
                tr_y = st.selectbox("數值軸", num_cols, key="tr_y")
                tr_c = st.selectbox("分組 (Color)", [None] + cat_cols, key="tr_c")
                if st.button("📈 繪製趨勢圖", key="btn_draw_trend"):
                    fig = px.line(df, x=tr_x, y=tr_y, color=tr_c, markers=True, title=f"{tr_y} by {tr_x}")
                    st.plotly_chart(fig, use_container_width=True)

            with c_tr2:
                st.markdown("**結構分析 (圓餅圖)**")
                pie_n = st.selectbox("類別標籤", cat_cols, key="pie_n")
                pie_v = st.selectbox("數值大小", num_cols, key="pie_v")
                if st.button("🥧 繪製圓餅圖", key="btn_draw_pie"):
                    fig = px.pie(df, names=pie_n, values=pie_v, title=f"{pie_v} by {pie_n}")
                    st.plotly_chart(fig, use_container_width=True)

        # 4. Pivot Table
        with tab_exp4:
            st.info("💡 若需要多維度交叉分析 (如同 Excel 透視表)，請使用此功能。")
            p_idx = st.multiselect("列 (Index)", df.columns.tolist(), default=df.columns[0], key="p_idx")
            p_col = st.multiselect("欄 (Columns)", df.columns.tolist(), key="p_col")
            p_val = st.multiselect("值 (Values)", df.select_dtypes(include='number').columns.tolist(), key="p_val")
            p_agg = st.selectbox("匯總方式", ["mean", "sum", "count", "min", "max"], key="p_agg")
            
            if st.button("items 執行透視分析", key="btn_pivot"):
                if p_idx and p_val:
                    try:
                        pv = pd.pivot_table(df, values=p_val, index=p_idx, columns=p_col, aggfunc=p_agg)
                        st.dataframe(pv, use_container_width=True)
                    except Exception as e: st.error(f"透視表錯誤: {e}")
                else: st.warning("請至少選擇列 (Index) 與值 (Values)")

    # --- Tab 3: Predictive Modeling ---
    with tab_model:
        st.markdown("### 🤖 預測模型與統計推論")
        
        tab_mod1, tab_mod2, tab_mod3 = st.tabs(["🧪 推論統計 (T-Test/ANOVA)", "📈 回歸預測模型", "🔮 時間序列預測"])
        
        # 1. Inferential Stats
        with tab_mod1:
            st.info("💡 從樣本推斷母體特徵，檢驗差異顯著性。")
            inf_mode = st.radio("選擇檢定類型", ["獨立樣本 T-檢定 (比較兩組)", "ANOVA (比較多組)"], horizontal=True)
            
            if "T-檢定" in inf_mode:
                c1, c2 = st.columns(2)
                group_col = c1.selectbox("分組變數", [c for c in df.columns if df[c].nunique() < 20], key="tt_g")
                num_cols = df.select_dtypes(include='number').columns.tolist()
                target_col = c2.selectbox("檢定指標", num_cols, key="tt_t")
                
                if group_col:
                    grps = df[group_col].dropna().unique()
                    sel_grps = st.multiselect("選擇比較的兩個群體", grps, default=grps[:2] if len(grps)>=2 else None, max_selections=2)
                    if st.button("🚀 執行 T-檢定", key="btn_tt"):
                        if len(sel_grps) == 2:
                            g1 = df[df[group_col] == sel_grps[0]][target_col].dropna()
                            g2 = df[df[group_col] == sel_grps[1]][target_col].dropna()
                            t_stat, p_val = stats.ttest_ind(g1, g2)
                            st.metric("P-Value", f"{p_val:.4f}", delta="顯著差異" if p_val < 0.05 else "無顯著差異")
                            st.write(f"平均值: {sel_grps[0]}={g1.mean():.2f}, {sel_grps[1]}={g2.mean():.2f}")
                            
                            fig = px.box(df[df[group_col].isin(sel_grps)], x=group_col, y=target_col, color=group_col, points="all")
                            st.plotly_chart(fig, use_container_width=True)

            elif "ANOVA" in inf_mode:
                c1, c2 = st.columns(2)
                group_col = c1.selectbox("分組變數 (多組)", [c for c in df.columns if df[c].nunique() < 20], key="av_g")
                target_col = c2.selectbox("檢定指標", df.select_dtypes(include='number').columns.tolist(), key="av_t")
                if st.button("🚀 執行 ANOVA", key="btn_av"):
                    groups = [df[df[group_col]==g][target_col].dropna() for g in df[group_col].dropna().unique()]
                    f_stat, p_val = stats.f_oneway(*groups)
                    st.metric("ANOVA P-Value", f"{p_val:.4f}", delta="顯著差異" if p_val < 0.05 else "無顯著差異")
                    fig = px.violin(df, x=group_col, y=target_col, color=group_col, box=True, points="all")
                    st.plotly_chart(fig, use_container_width=True)

        # 2. Regression Models
        with tab_mod2:
            st.info("💡 建立數學模型以預測數值 (線性) 或 機率 (邏輯斯)。")
            reg_mode = st.radio("模型類型", ["線性回歸 (Linear)", "邏輯斯回歸 (Logistic)"], horizontal=True)
            num_cols = df.select_dtypes(include='number').columns.tolist()

            if "regression_advice" in st.session_state and st.session_state.regression_advice:
                with st.expander("🤖 來自相關性分析的變數選擇建議", expanded=True):
                    st.markdown(st.session_state.regression_advice)
                    if st.button("🗑️ 清除建議", key="btn_clear_reg_advice"):
                        del st.session_state.regression_advice
                        st.rerun()


            if "Linear" in reg_mode:
                c1, c2 = st.columns(2)
                y = c1.selectbox("應變數 (Y)", num_cols, key="lr_y")
                X = c2.multiselect("自變數 (X)", num_cols, default=[c for c in num_cols if c!=y][:2], key="lr_x")
                if st.button("🚀 執行線性回歸", key="btn_lr"):
                    if X and y:
                        data = df[X+[y]].dropna()
                        model = LinearRegression().fit(data[X], data[y])
                        st.metric("R-Squared (解釋力)", f"{model.score(data[X], data[y]):.4f}")
                        cf = pd.DataFrame({"變數": X, "係數": model.coef_})
                        st.table(cf)
                        if len(X)==1:
                            fig = px.scatter(data, x=X[0], y=y, trendline="ols", title="回歸適配圖")
                            st.plotly_chart(fig, use_container_width=True)
            
            elif "Logistic" in reg_mode:
                st.write("邏輯斯回歸適用於「分類預測」(如: 買/不買)。")
                with st.expander("ℹ️ 如何選擇正確的變數？(重要觀念)", expanded=True):
                    st.markdown("""
                    **「選對變數」比「全部都選」更重要！**
                    1. **避免「垃圾進，垃圾出」**：不要放入無關變數。
                    2. **避開共線性**：X變數之間不應高度相關。
                    3. **觀察係數**：係數近 0 者可移除。
                    """)
                # (Simplified logic for brevity, full logic similar to before)
                bin_cols = [c for c in df.columns if df[c].nunique() == 2]
                y = st.selectbox("目標變數 (二元分類)", bin_cols, key="log_y") if bin_cols else None
                X = st.multiselect("特徵變數 (X)", num_cols, key="log_x")
                
                if st.button("🚀 執行邏輯斯回歸", key="btn_log"):
                    if X and y:
                        st.toast("⏳ 分析執行中...", icon="🏃")
                        try:
                            d = df[X+[y]].dropna()
                            if d.empty: st.error("無有效資料"); st.stop()
                            
                            from sklearn.preprocessing import LabelEncoder
                            le = LabelEncoder()
                            y_enc = le.fit_transform(d[y])
                            if len(set(y_enc)) < 2: st.error("目標變數類別不足"); st.stop()
                            
                            model = LogisticRegression(max_iter=1000).fit(d[X], y_enc)
                            acc = accuracy_score(y_enc, model.predict(d[X]))
                            st.metric("準確率 (Accuracy)", f"{acc:.2%}")
                            st.success("✅ 分析完成")
                        except Exception as e: st.error(f"錯誤: {e}")
                    else: st.warning("請選擇變數 (若無二元欄位請先整理資料)")

        # 3. Time Series (Simple Prophet Placeholder)
        with tab_mod3:
            st.info("💡 針對時間序列資料進行未來趨勢預測。")
            
            date_cols = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c]) or any(kw in c.lower() for kw in ['年', 'year', 'date', '日期', '月', 'month', '季', '時間'])]
            num_cols = df.select_dtypes(include=['number']).columns.tolist()

            if not date_cols:
                st.warning("未偵測到時間欄位。請確認資料中包含日期或年份欄位。")
            else:
                c1, c2 = st.columns(2)
                with c1:
                    ts_time_col = st.selectbox("時間欄位", date_cols, key="ts_time_mod")
                with c2:
                    ts_value_col = st.selectbox("數值欄位", num_cols, key="ts_value_mod")
                
                st.divider()
                st.markdown("##### 🔮 Prophet 時間預測")
                st.caption("使用 Facebook Prophet 進行趨勢預測")
                
                prophet_col1, prophet_col2 = st.columns([2, 1])
                with prophet_col1:
                    forecast_periods = st.slider("預測期數", 1, 24, 6, key="prophet_periods_mod")
                with prophet_col2:
                    include_uncertainty = st.checkbox("顯示信賴區間", value=True, key="prophet_ci_mod")
                
                if st.button("🔮 執行 Prophet 預測", key="btn_prophet_mod", type="primary"):
                    try:
                        from prophet import Prophet
                        
                        with st.spinner("Prophet 正在分析時間序列..."):
                            # Prepare data for Prophet (requires 'ds' and 'y' columns)
                            prophet_df = df[[ts_time_col, ts_value_col]].dropna().copy()
                            prophet_df.columns = ['ds', 'y']
                            
                            # Convert to datetime if needed
                            if not pd.api.types.is_datetime64_any_dtype(prophet_df['ds']):
                                prophet_df['ds'] = pd.to_datetime(prophet_df['ds'], errors='coerce')
                            
                            prophet_df = prophet_df.dropna()
                            
                            if len(prophet_df) < 2:
                                st.error("❌ 時間序列資料點太少，無法預測。")
                            else:
                                # Fit Prophet model
                                model = Prophet(yearly_seasonality='auto', weekly_seasonality=False, daily_seasonality=False)
                                model.fit(prophet_df)
                                
                                # Make future dataframe
                                future = model.make_future_dataframe(periods=forecast_periods, freq='M')
                                forecast = model.predict(future)
                                
                                # Plot with Plotly
                                fig = go.Figure()
                                
                                # Actual values
                                fig.add_trace(go.Scatter(
                                    x=prophet_df['ds'], 
                                    y=prophet_df['y'], 
                                    mode='markers', 
                                    name='實際值',
                                    marker=dict(color='blue', size=8)
                                ))
                                
                                # Prediction
                                fig.add_trace(go.Scatter(
                                    x=forecast['ds'], 
                                    y=forecast['yhat'], 
                                    mode='lines', 
                                    name='預測值',
                                    line=dict(color='green', width=2)
                                ))
                                
                                # Confidence interval
                                if include_uncertainty:
                                    fig.add_trace(go.Scatter(
                                        x=forecast['ds'].tolist() + forecast['ds'].tolist()[::-1],
                                        y=forecast['yhat_upper'].tolist() + forecast['yhat_lower'].tolist()[::-1],
                                        fill='toself',
                                        fillcolor='rgba(0,176,80,0.2)',
                                        line=dict(color='rgba(255,255,255,0)'),
                                        name='信賴區間'
                                    ))
                                
                                fig.update_layout(
                                    title=f"🔮 {ts_value_col} 趨勢預測 (未來 {forecast_periods} 期)",
                                    xaxis_title="日期",
                                    yaxis_title=ts_value_col
                                )
                                st.plotly_chart(fig, use_container_width=True)
                                
                                st.markdown("##### 預測結果")
                                st.dataframe(forecast[['ds', 'yhat', 'yhat_lower', 'yhat_upper']].tail(forecast_periods), use_container_width=True)
                                
                                # AI Interpretation for Prophet
                                if st.button("🤖 AI 預測解讀", key="ai_prophet_mod"):
                                    with st.spinner("AI 正在解讀預測結果..."):
                                        llm = llm_service.LLMService(); llm.env_api_key = api_key
                                        forecast_str = forecast[['ds', 'yhat', 'yhat_lower', 'yhat_upper']].tail(forecast_periods).to_markdown()
                                        p = f"""請針對以下時間序列預測結果進行專業解讀：
時間欄位: {ts_time_col}
數值欄位: {ts_value_col}
預測期數: {forecast_periods}

預測數據 (未來 {forecast_periods} 期):
{forecast_str}

請分析：
1. **主要趨勢**：未來 {forecast_periods} 期的整體趨勢如何？
2. **季節性/週期性**：是否存在明顯的季節性或週期性模式？
3. **不確定性**：信賴區間的寬度代表什麼？
4. **決策建議**：這些預測結果對業務或政策制定有何啟示？
請用繁體中文回覆。"""
                                        st.session_state.prophet_interp = llm.analyze_text(
                                            text_content="", 
                                            user_instruction=p, 
                                            provider=provider, 
                                            model_name=model_name, 
                                            local_url=local_url,
                                            context_window=context_window
                                        )
                                
                                if st.session_state.get("prophet_interp"):
                                    st.markdown(st.session_state.prophet_interp)
                                    render_export_buttons(st.session_state.prophet_interp, "時間序列預測報告", "prophet_analysis")

                    except ImportError:
                        st.error("❌ 尚未安裝 Prophet 庫。請執行 `pip install prophet` 安裝。")
                    except Exception as e:
                        st.error(f"❌ Prophet 預測失敗: {e}")
                        import traceback
                        st.code(traceback.format_exc())

    # --- Tab 4: Advanced Tools & Data Governance ---
    with tab_advanced:
        st.markdown("### 🔬 進階工具與資料治理")
        
        # Ensure session state for prep
        if 'feature_code_list' not in st.session_state: st.session_state.feature_code_list = []
        
        adv_tab3, adv_tab4, adv_tab5, adv_tab6 = st.tabs([
            "🧬 PCA 主成分分析",
            "🚨 ML 異常偵測",
            "🛠️ 資料加工 (Prep)",
            "📥 資料匯出 (Export)"
        ])
        
        num_cols = df.select_dtypes(include=['number']).columns.tolist()

        # 3. PCA
        with adv_tab3:
            st.markdown("#### 🧬 主成分分析 (PCA)")
            st.info("💡 **用途**：將多個變數縮減為少數幾個主要成分，以視覺化高維數據或去除雜訊。\n\n**解釋變異**：代表主成分保留了原始資料多少百分比的資訊量。")
            pca_cols = st.multiselect("選擇分析欄位", num_cols, default=num_cols[:5] if len(num_cols) >= 5 else num_cols, key="pca_cols_new")
            n_components = st.slider("主成分數量", 2, min(len(pca_cols), 10) if pca_cols else 2, 2, key="n_pca_new")
            
            if st.button("🧬 執行 PCA", key="btn_pca_new", type="primary"):
                if len(pca_cols) >= 2:
                    try:
                        from sklearn.decomposition import PCA
                        from sklearn.preprocessing import StandardScaler
                        pca_df = df[pca_cols].dropna()
                        scaler = StandardScaler()
                        scaled_data = scaler.fit_transform(pca_df)
                        pca = PCA(n_components=n_components)
                        components = pca.fit_transform(scaled_data)
                        
                        var_exp = pca.explained_variance_ratio_
                        st.metric("累積解釋變異", f"{sum(var_exp)*100:.1f}%")
                        fig = px.bar(x=[f"PC{i+1}" for i in range(n_components)], y=var_exp*100, title="各主成分解釋變異 %")
                        st.plotly_chart(fig, use_container_width=True)
                        
                        if n_components >= 2:
                            fig_s = px.scatter(x=components[:,0], y=components[:,1], labels={'x':'PC1', 'y':'PC2'}, title="主成分散佈圖 (PC1 vs PC2)")
                            st.plotly_chart(fig_s, use_container_width=True)
                        
                        loadings = pd.DataFrame(pca.components_.T, columns=[f"PC{i+1}" for i in range(n_components)], index=pca_cols)
                        st.markdown("**成分負載矩陣 (Loadings)**")
                        st.dataframe(loadings.style.background_gradient(cmap='RdBu_r', vmin=-1, vmax=1), use_container_width=True)
                    except Exception as e: st.error(f"PCA 失敗: {e}")
                else: st.warning("請選擇至少 2 個欄位")

        # 4. ML Anomaly
        with adv_tab4:
            st.markdown("#### 🚨 ML 異常偵測 (Isolation Forest)")
            st.info("💡 **用途**：使用機器學習 (孤立森林) 演算法，自動識別與大多數數據顯著不同的異常點。\n\n**異常比例 (Contamination)**：預計資料中異常值的比例 (預設 0.05 代表 5%)。")
            iso_cols = st.multiselect("選擇分析欄位", num_cols, default=num_cols[:3] if len(num_cols) >= 3 else num_cols, key="iso_cols_new")
            contamination = st.slider("預期異常比例", 0.01, 0.2, 0.05, key="iso_contam_new")
            
            if st.button("🚨 執行異常偵測", key="btn_iso_new", type="primary"):
                if len(iso_cols) >= 1:
                    try:
                        from sklearn.ensemble import IsolationForest
                        iso_df = df[iso_cols].dropna()
                        iso = IsolationForest(contamination=contamination, random_state=42)
                        labels = iso.fit_predict(iso_df)
                        iso_df['異常'] = ['異常' if l == -1 else '正常' for l in labels]
                        n_out = sum(labels == -1)
                        st.metric("偵測異常數", f"{n_out} ({n_out/len(iso_df)*100:.1f}%)")
                        if len(iso_cols) >= 2:
                            fig = px.scatter(iso_df, x=iso_cols[0], y=iso_cols[1], color='異常', color_discrete_map={'異常':'red', '正常':'blue'})
                            st.plotly_chart(fig, use_container_width=True)
                        st.dataframe(iso_df[iso_df['異常']=='異常'].head(20), use_container_width=True)
                    except Exception as e: st.error(f"失敗: {e}")
                else: st.warning("請選擇欄位")

        # 5. Data Prep
        with adv_tab5:
            st.markdown("#### 🛠️ 資料加工 & 特徵工程")
            st.info("💡 **AI 輔助**：用自然語言描述需求，讓 AI 自動產生 Python 代碼來新增或修改欄位。\n\n**範例**：\n- `新增『總價』=『單價』*『數量』`\n- `將『日期』欄位轉為 datetime 格式`")
            
            # AI Feature Gen
            ai_req = st.text_input("描述需求 (如: 產生一個新欄位 '利潤率' = '利潤' / '營收')", key="ai_prep_req")
            if st.button("🪄 AI 生成代碼", key="btn_ai_prep"):
                if ai_req:
                    # Check if previous response exists or regenerate
                    prompt = f"Data columns: {df.columns.tolist()}. User: {ai_req}. Write 1 line of Python code to create/modify column in 'df'. Code only."
                    llm = llm_service.LLMService(); llm.env_api_key = api_key
                    code = llm.analyze_text("", prompt, provider, model_name, local_url).strip().replace("```python", "").replace("```", "")
                    st.session_state.temp_ai_code = code
            
            if "temp_ai_code" in st.session_state:
                c = st.text_area("確認代碼", st.session_state.temp_ai_code, key="txt_ai_code")
                if st.button("✅ 套用代碼", key="btn_apply_ai_code"):
                    try:
                        exec(c, {"df": df.head(1).copy(), "pd": pd, "np": np}) # Test run
                        st.session_state.feature_code_list.append(c)
                        st.session_state.temp_ai_code = None
                        st.success("代碼已加入排程！")
                        st.rerun()
                    except Exception as e: st.error(f"代碼錯誤: {e}")

            st.divider()
            st.markdown("**常用工具**")
            col_t = st.selectbox("目標欄位", num_cols, key="feat_col_new") if num_cols else None
            if col_t:
                c1, c2, c3, c4 = st.columns(4)
                if c1.button("Log 轉換"): st.session_state.feature_code_list.append(f"df['{col_t}_log'] = np.log1p(df['{col_t}'])"); st.rerun()
                if c2.button("標準化 (Z-Score)"): st.session_state.feature_code_list.append(f"df['{col_t}_z'] = (df['{col_t}'] - df['{col_t}'].mean())/df['{col_t}'].std()"); st.rerun()
                if c3.button("歸一化 (Min-Max)"): st.session_state.feature_code_list.append(f"df['{col_t}_norm'] = (df['{col_t}'] - df['{col_t}'].min())/(df['{col_t}'].max()-df['{col_t}'].min())"); st.rerun()
                if c4.button("補 0"): st.session_state.feature_code_list.append(f"df['{col_t}'] = df['{col_t}'].fillna(0)"); st.rerun()

            st.divider()
            st.markdown("##### 📐 資料重塑 (Melt)")
            id_vars = st.multiselect("保留欄位 (ID)", df.columns, key="melt_id")
            val_vars = st.multiselect("融合欄位 (Value)", [c for c in df.columns if c not in id_vars], key="melt_val")
            if st.button("🔄 執行寬轉長 (Melt)", key="btn_melt"):
                if id_vars and val_vars:
                    try:
                        melted = df.melt(id_vars=id_vars, value_vars=val_vars, var_name="Variable", value_name="Value")
                        st.session_state.melted_df = melted
                        st.success(f"轉換成功: {len(melted)} 筆")
                    except Exception as e: st.error(f"失敗: {e}")
            
            if st.session_state.get("melted_df") is not None:
                st.dataframe(st.session_state.melted_df.head(), use_container_width=True)
                if st.button("📥 下載 Melt 結果 CSV"):
                    st.download_button("Download", st.session_state.melted_df.to_csv(index=False).encode('utf-8-sig'), "melted.csv", "text/csv")

            st.divider()
            st.markdown("**📝 排程代碼預覽**")
            for i, code in enumerate(st.session_state.feature_code_list):
                st.code(f"{i+1}. {code}")
                if st.button(f"刪除 #{i+1}", key=f"del_code_{i}"):
                    st.session_state.feature_code_list.pop(i)
                    st.rerun()

        # 6. Export
        with adv_tab6:
            st.markdown("#### 📥 資料匯出")
            st.info("💡 **用途**：將經過清理、加工或分析後的資料匯出為 CSV 或 Excel 檔案，以便進行後續使用。")
            c1, c2 = st.columns(2)
            with c1:
                st.download_button("📥 下載目前資料 (CSV)", df.to_csv(index=False).encode('utf-8-sig'), "data.csv", "text/csv", use_container_width=True)
            with c2:
                try:
                    buffer = io.BytesIO()
                    with pd.ExcelWriter(buffer, engine='openpyxl') as writer: df.to_excel(writer, index=False)
                    st.download_button("📥 下載 Excel", buffer.getvalue(), "data.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
                except: st.warning("無法匯出 Excel (可能缺少 openpyxl)")



