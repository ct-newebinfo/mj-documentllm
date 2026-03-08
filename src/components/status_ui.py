
"""
System Status UI Component
Displays real-time system metrics including VRAM usage, active sessions, and hardware stats.
"""
import streamlit as st
import psutil
import torch
import requests
import pandas as pd
import time
from src.utils import config, logging

logger = logging.logger

def get_ollama_vram_usage(base_url):
    """Fetch VRAM usage of specific models from Ollama API."""
    try:
        if "api/chat" in base_url:
            ps_url = base_url.replace("/api/chat", "/api/ps")
        elif not base_url.endswith("/api/ps"):
            ps_url = base_url.rstrip("/") + "/api/ps"
        
        response = requests.get(ps_url, timeout=2)
        if response.status_code == 200:
            data = response.json()
            models = data.get('models', [])
            total_bytes = sum(m.get('size_vram', 0) for m in models)
            model_names = [m.get('name') for m in models]
            return total_bytes, model_names
        return 0, []
    except:
        return 0, []

def get_active_session_count():
    """Rankery hack to get active session count in Streamlit."""
    try:
        from streamlit.runtime import Runtime
        return len(Runtime.instance()._session_mgr.list_active_sessions())
    except Exception:
        return "Unknown"

def render(provider, model_name, local_url, api_key, context_window=16384):
    """Render system status dashboard."""
    st.markdown("## 🖥️ 系統資源狀態監控 (System Monitor)")
    
    # Auto-refresh using empty container trick or rerun button
    if st.button("🔄 立即重新整理", use_container_width=True):
        st.rerun()
    
    # 1. System Health & Sessions Row
    c1, c2, c3 = st.columns(3)
    
    # Session Count
    sessions = get_active_session_count()
    c1.metric("👥 活躍連線數 (Sessions)", f"{sessions}", delta=None, help="目前連線到此系統的瀏覽器分頁數量")
    
    # CPU Usage
    cpu_pct = psutil.cpu_percent(interval=None)
    c1.metric("🧠 CPU 使用率", f"{cpu_pct}%")
    
    # RAM Usage
    mem = psutil.virtual_memory()
    c2.metric("💾 系統 RAM", f"{mem.percent}%", f"{mem.used/1024**3:.1f} / {mem.total/1024**3:.1f} GB")
    
    # 2. VRAM Intelligence (GPU)
    st.divider()
    st.markdown("### 🎮 GPU VRAM 分佈")
    
    if torch.cuda.is_available():
        gpu_count = torch.cuda.device_count()
        for i in range(gpu_count):
            gpu_name = torch.cuda.get_device_name(i)
            # Raw Stats
            physical_vram = torch.cuda.get_device_properties(i).total_memory
            reserved_vram = torch.cuda.memory_reserved(i)
            allocated_vram = torch.cuda.memory_allocated(i) # Python/PyTorch only
            
            # [User Config] Adjustable Usable VRAM Limit
            # User reported L4-24Q has 24GB physical but only 20.5GB usable/dedicated.
            # We apply a soft cap if the GPU appears to be a 24GB card.
            usable_vram = physical_vram
            if physical_vram > 22 * 1024**3: # If > 22GB (likely 24GB card)
                usable_vram = 20.5 * 1024**3
            
            # Get Ollama Stats
            ollama_bytes, ollama_models = get_ollama_vram_usage(config.DEFAULT_OLLAMA_URL)
            
            # Calculate Distribution
            # Note: allocated_vram is strictly PyTorch. 
            # Ollama is an external process, so it's NOT in allocated_vram.
            # We need to approximate 'Free' conservatively based on usable_vram.
            
            # Simple visualization
            # 1. Ollama (External)
            # 2. PyTorch (Internal - RAG/Graph)
            # 3. Other/Free (Total - Ollama - PyTorch)
            
            col_gpu_L, col_gpu_R = st.columns([1, 2])
            
            with col_gpu_L:
                st.markdown(f"**{gpu_name}**")
                st.text(f"Total Physical: {physical_vram/1024**3:.1f} GB")
                st.caption(f"Dedicated/Usable: {usable_vram/1024**3:.1f} GB")
                
                # Temperature (if gpustat or similar available, else skip)
                
            with col_gpu_R:
                # Prepare data for chart
                # Free = Usable - Ollama - Reserved (includes allocated)
                free_bytes = usable_vram - ollama_bytes - reserved_vram 
                if free_bytes < 0: free_bytes = 0 # Should not happen unless oversubscribed
                
                data = {
                    "Category": ["Ollama (LLM)", "Python (RAG/Graph)", "PyTorch Cache (Reserved)", "Free"],
                    "VRAM (GB)": [
                        ollama_bytes / 1024**3,
                        allocated_vram / 1024**3,
                        (reserved_vram - allocated_vram) / 1024**3, # Pure cache overhead
                        free_bytes / 1024**3
                    ]
                }
                df = pd.DataFrame(data)
                
                st.bar_chart(df.set_index("Category"), color=["#FF4B4B"]) # Streamlit native chart
                
                # Details
                if ollama_models:
                    st.caption(f"Running Ollama Models: {', '.join(ollama_models)}")
                
    else:
        st.warning("⚠️ No CUDA GPU detected.")

    st.divider()
    st.caption(f"Last Updated: {time.strftime('%H:%M:%S')}")
