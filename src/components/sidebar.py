import streamlit as st
import os
import requests
from src.utils import config
from src.utils import session
from src.utils import logging

logger = logging.logger

def render_sidebar():
    """Render the sidebar and return the selected mode."""
    with st.sidebar:
        st.markdown("### 🎯 功能選擇")
        
        # Initialize selected mode in session state
        if "selected_mode" not in st.session_state:
            st.session_state.selected_mode = config.MODE_HELP
        
        # Help mode as a standalone button
        if st.button("📖 使用說明", use_container_width=True, type="secondary" if st.session_state.selected_mode != config.MODE_HELP else "primary"):
            st.session_state.selected_mode = config.MODE_HELP
            st.rerun()
        
        st.divider()
        
        # Grouped mode selection
        for group_name, modes in config.MODE_GROUPS.items():
            with st.expander(group_name, expanded=st.session_state.selected_mode in modes):
                for mode in modes:
                    # Highlight selected mode
                    btn_type = "primary" if st.session_state.selected_mode == mode else "secondary"
                    if st.button(mode, use_container_width=True, key=f"mode_{mode}", type=btn_type):
                        st.session_state.selected_mode = mode
                        st.rerun()
        
        st.divider()
        
        # Compact status indicator
        render_session_stats_compact()
        
        st.divider()
        
        # Quick Actions - more compact
        col1, col2, col3 = st.columns(3)
        with col1:
            if st.button("🗑️", use_container_width=True, help="清空對話"):
                session.set("messages", [])
                st.rerun()
        with col2:
            if st.button("🔄", use_container_width=True, help="重新載入"):
                session.set("refresh_docs", True)
                st.rerun()
        with col3:
            if st.button("🧹", use_container_width=True, help="全部重置"):
                session.clear_data_state()
                st.rerun()
        
        # SearXNG 連線狀態
        st.divider()
        try:
            from src.services.searxng_service import searxng_service
            if searxng_service.is_available():
                st.caption("🟢 網路搜尋服務 (SearXNG)")
            else:
                st.caption("🔴 網路搜尋服務離線")
        except:
            st.caption("⚪ 搜尋服務未啟動")

    return st.session_state.selected_mode


def render_session_stats_compact():
    """Render compact session statistics in sidebar."""
    current_file = session.get("current_file_path")
    pasted_text = session.get("pasted_text") or ""
    messages = session.get("messages") or []
    
    # Single line status
    if current_file:
        file_name = os.path.basename(current_file)
        st.caption(f"📁 `{file_name[:18]}...`" if len(file_name) > 18 else f"📁 `{file_name}`")
    elif pasted_text:
        st.caption("📝 已載入文字")
    else:
        st.caption("⏳ 尚未載入資料")
    
    if messages:
        st.caption(f"💬 {len(messages)} 則對話")


def render_session_stats():
    """Render session statistics in sidebar (legacy, kept for compatibility)."""
    render_session_stats_compact()




def handle_file_upload(uploaded_files, mode):
    """Process uploaded files."""
    if not isinstance(uploaded_files, list):
        uploaded_files = [uploaded_files]
    
    # Save the first file (or all if we handle list logic properly in services)
    # For compatibility with existing single-file logic:
    first_file = uploaded_files[0]
    
    # Save to disk
    if not os.path.exists(config.DATA_DIR):
        os.makedirs(config.DATA_DIR)
    
    file_path = os.path.join(config.DATA_DIR, first_file.name)
    with open(file_path, "wb") as f:
        f.write(first_file.getbuffer())
    
    # State update
    current_path = session.get("current_file_path")
    if current_path != file_path:
        session.set("current_file_path", file_path)
        session.set("uploaded_files", [f.name for f in uploaded_files]) # Store list for merge
        session.set("messages", [])
        session.set("processing_result", None)
        session.set("analysis_suggestions", [])
        st.toast(f"已載入 {len(uploaded_files)} 個檔案", icon="✅")

def handle_paste_input():
    """Process pasted text."""
    pasted_text = st.text_area(
        "貼上要分析的文字內容",
        height=200,
        value=session.get("pasted_text") or "",
        placeholder="請在此貼上您要分析的文字..."
    )
    
    if st.button("✅ 確認使用此文字", use_container_width=True):
        if pasted_text.strip():
            session.set("pasted_text", pasted_text)
            session.set("current_file_path", None)
            session.set("messages", [])
            st.toast("已載入貼上的文字！", icon="✅")
        else:
            st.warning("請先貼上文字內容")

import google.generativeai as genai

@st.cache_data(ttl=3600)
def fetch_gemini_models(api_key):
    """Fetch available Gemini models from Google API."""
    try:
        genai.configure(api_key=api_key)
        models = []
        for m in genai.list_models():
            if 'generateContent' in m.supported_generation_methods:
                # API returns 'models/gemini-pro', we usually want just the name or keep as is
                # The SDK usually accepts 'models/...' or just name. Let's strip 'models/' for cleaner UI
                name = m.name.replace("models/", "")
                models.append(name)
        
        # Sort models: users prefer 'flash' and 'latest' models at the top
        def sort_key(name):
            score = 0
            if 'flash' in name: score += 2
            if 'latest' in name: score += 1
            # version number? 1.5 > 1.0. Simple string sort handles most, but let's just use reverse alpha as base
            return (score, name)
            
        return sorted(models, key=sort_key, reverse=True)
    except Exception as e:
        logger.error(f"Failed to fetch Gemini models: {e}")
        return []

@st.cache_data(ttl=60)
def fetch_ollama_models(base_url):
    """Fetch available models from Ollama."""
    try:
        if not base_url.startswith("http"):
            return []
        response = requests.get(f"{base_url}/api/tags", timeout=3)
        if response.status_code == 200:
            data = response.json()
            return [m['name'] for m in data.get('models', [])]
        return []
    except Exception:
        return []

def render_llm_settings(compact=False, key_prefix="global"):
    """Render LLM provider settings with cleaner UI."""
    if not compact:
        st.markdown('<h2 style="font-size: 1.1rem; font-weight: 600;">🤖 模型配置</h2>', unsafe_allow_html=True)
    else:
        st.markdown("##### 🤖 模型配置")
    
    provider = st.selectbox("核心提供商", config.PROVIDERS, index=0, label_visibility="collapsed", key=f"{key_prefix}_provider")
    
    # [VRAM Safety] Check if provider changed, if so, we might need to unload previous Ollama model
    if f"{key_prefix}_prev_provider" not in st.session_state:
        st.session_state[f"{key_prefix}_prev_provider"] = provider
    
    if st.session_state[f"{key_prefix}_prev_provider"] != provider:
        # Provider changed! If previous was Ollama, unload it.
        if st.session_state[f"{key_prefix}_prev_provider"] == config.PROVIDER_OLLAMA:
             # Try to unload the PREVIOUS model (best effort)
             # Note: We might not know the exact previous model name here easily without more state,
             # but we can try to unload the default or current config one.
             # Better approach: Just warn or rely on the model_name check below if staying within Ollama.
             # If switching AWAY from Ollama, we should definitely unload.
             from src.services.llm_service import llm_service
             st.toast(f"正在釋放 VRAM資源 ({st.session_state[f'{key_prefix}_prev_provider']})...", icon="🧹")
             llm_service.unload_ollama_model() # Uses defaults, might need refinement but better than nothing
        
        st.session_state[f"{key_prefix}_prev_provider"] = provider

    api_key = ""
    local_url = ""
    model_name = ""
    
    # Advanced settings in a collapsed expander by default
    with st.expander("⚙️ 進階模型設定", expanded=False):
        if provider == config.PROVIDER_GEMINI:
            api_key = st.text_input("Google API Key", type="password", key=f"{key_prefix}_gemini_key")
            if os.getenv("GOOGLE_API_KEY") and not api_key:
                st.caption("✅ 已自動偵測系統金鑰")
                api_key = os.getenv("GOOGLE_API_KEY")
            
            gemini_options = config.DEFAULT_GEMINI_MODELS
            if api_key:
                fetched_models = fetch_gemini_models(api_key)
                if fetched_models:
                     gemini_options = fetched_models
            model_name = st.selectbox("模型版本", gemini_options, key=f"{key_prefix}_gemini_model")
            
        elif provider == config.PROVIDER_OPENAI:
            api_key = st.text_input("OpenAI API Key", type="password", key=f"{key_prefix}_openai_key")
            if os.getenv("OPENAI_API_KEY") and not api_key:
                st.caption("✅ 已自動偵測系統金鑰")
                api_key = os.getenv("OPENAI_API_KEY")
            model_name = st.selectbox("模型版本", config.DEFAULT_OPENAI_MODELS, key=f"{key_prefix}_openai_model")


            
        elif provider == config.PROVIDER_VLLM:
             # vLLM Configuration
            local_url = st.text_input("vLLM 端點", value=config.DEFAULT_VLLM_URL, key=f"{key_prefix}_vllm_url")
            # Reuse fetch_ollama_models if vLLM supports similar tags endpoint, otherwise manual input
            # vLLM is OpenAI compatible, so we might want a fetch_vllm_models later
            # For now, simple text input or manual override
            model_name = st.text_input("模型名稱", value="meta-llama/Meta-Llama-3-8B-Instruct", key=f"{key_prefix}_vllm_model")
            st.caption("✅ vLLM 模式 (OpenAI Compatible)")

        elif provider == config.PROVIDER_OLLAMA:
            local_url = st.text_input("Ollama 端點", value=config.DEFAULT_OLLAMA_URL, key=f"{key_prefix}_ollama_url")
            ollama_models = fetch_ollama_models(local_url)
            if ollama_models:
                # 嘗試自動選擇預設模型
                default_index = 0
                if config.DEFAULT_OLLAMA_MODEL in ollama_models:
                    default_index = ollama_models.index(config.DEFAULT_OLLAMA_MODEL)
                model_name = st.selectbox("模型名稱", ollama_models, index=default_index, key=f"{key_prefix}_ollama_model")
                
                # [VRAM Safety] Model Switch Detection within Ollama
                if f"{key_prefix}_prev_ollama_model" not in st.session_state:
                     st.session_state[f"{key_prefix}_prev_ollama_model"] = model_name
                
                if st.session_state[f"{key_prefix}_prev_ollama_model"] != model_name:
                    # Model changed! Unload the previous one.
                    prev_model = st.session_state[f"{key_prefix}_prev_ollama_model"]
                    st.toast(f"正在卸載舊模型: {prev_model}...", icon="📉")
                    from src.services.llm_service import llm_service
                    llm_service.unload_ollama_model(model_name=prev_model, local_url=local_url)
                    st.session_state[f"{key_prefix}_prev_ollama_model"] = model_name
            else:
                model_name = st.text_input("手動輸入模型", value=config.DEFAULT_OLLAMA_MODEL, key=f"{key_prefix}_ollama_manual")
        
        # Universal settings for all providers (moved outside of else block)
        st.divider()
        context_window = st.slider(
            "分析長度 (Context Length)", 
            min_value=1024, 
            max_value=32768, 
            value=config.DEFAULT_CONTEXT_WINDOW, 
            step=1024,
            help="設定模型可處理的文字量上限。在 L4 GPU (20G VRAM) 上執行 20B 模型時，建議勿超過 16K 以避免 OOM。",
            key=f"{key_prefix}_context_window"
        )
            
    return provider, model_name, api_key, local_url, context_window
