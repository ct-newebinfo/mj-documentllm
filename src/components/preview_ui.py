import streamlit as st
import pandas as pd
from src.utils import logging
from src.utils import session

logger = logging.logger

def render(df, **kwargs):
    """
    Render a dedicated Data Preview UI.
    """
    st.subheader("📋 資料預覽與結構分析")
    
    if df is None or df.empty:
        st.warning("⚠️ 目前尚未載入有效數據。請先上傳 Excel 或 CSV 檔案。")
        return

    # 1. High-level Metrics
    st.markdown("#### 📊 資料概覽")
    m1, m2, m3 = st.columns(3)
    m1.metric("總列數 (Rows)", f"{df.shape[0]:,}")
    m2.metric("總欄位數 (Cols)", f"{df.shape[1]:,}")
    
    missing_count = df.isnull().sum().sum()
    m3.metric("缺失值總數", f"{missing_count:,}", delta=f"{missing_count/df.size*100:.1f}%", delta_color="inverse")

    # 2. Main Data View
    st.markdown("#### 📑 數據內容檢視")
    st.dataframe(df, use_container_width=True, height=450)
    
    # 3. Schema & Info
    st.divider()
    col1, col2 = st.columns([1, 1])
    
    with col1:
        st.markdown("#### 🏗️ 欄位架構 (Schema)")
        schema_df = pd.DataFrame({
            "欄位名稱": df.columns,
            "資料型態": [str(t) for t in df.dtypes],
            "非空值數量": [df[c].notnull().sum() for c in df.columns],
            "空值比例": [f"{(df[c].isnull().sum() / len(df)) * 100:.1f}%" for c in df.columns]
        })
        st.table(schema_df)

    with col2:
        st.markdown("#### 🔍 數據樣本 (Head & Tail)")
        with st.expander("查看前 5 筆資料 (Head)", expanded=True):
            st.write(df.head())
        with st.expander("查看後 5 筆資料 (Tail)", expanded=False):
            st.write(df.tail())

    st.info("💡 提示：您可以使用表格右上角的搜尋或點擊標題進行排序，以便快速尋找特定數值。")
