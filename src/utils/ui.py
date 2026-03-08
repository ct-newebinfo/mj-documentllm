import streamlit as st
import os
from src.utils import logging

logger = logging.logger

def show_header():
    """Show the main application header."""
    # This style is usually injected via CSS, but we can keep the header definition here
    st.markdown('<h2 class="main-header">📊 Document Analysis Agent</h2>', unsafe_allow_html=True)

def show_toast(message: str, icon: str = "✅"):
    """Wrapper for st.toast to add logging."""
    logger.info(f"Toast: {message}")
    st.toast(message, icon=icon)

def load_css(css_path: str):
    """Load custom CSS."""
    if os.path.exists(css_path):
        # 加上 encoding="utf-8" 強制用萬國碼讀取
        with open(css_path, "r", encoding="utf-8") as f:
            st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)
    else:
        logger.warning(f"CSS file not found at {css_path}")
