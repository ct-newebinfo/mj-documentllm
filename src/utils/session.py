import streamlit as st
from typing import Any

def init_session_state():
    """Initialize all session state variables."""
    defaults = {
        "messages": [],
        "current_file_path": None,
        "pasted_text": None,
        "data_source": "upload", # "upload" or "paste"
        "processing_result": None,
        "preview_data": None,
        "filtered_data": None,
        "analysis_suggestions": [],
        "query_input": "",
        "custom_query_input": "",
        "analysis_interpretation": None,
        "chat_settings": {},
        "validator_state": {}, # For Excel Validator specific state
        "excel_header_rows": 1,
        "excel_unmerge": True
    }

    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

def get(key: str, default: Any = None) -> Any:
    """Get a value from session state."""
    return st.session_state.get(key, default)

def set(key: str, value: Any):
    """Set a value in session state."""
    st.session_state[key] = value

def update(updates: dict):
    """Update multiple values in session state."""
    for key, value in updates.items():
        st.session_state[key] = value

def clear_data_state():
    """Clear data-related session state."""
    keys_to_reset = [
        "current_file_path", 
        "pasted_text", 
        "messages", 
        "processing_result",
        "preview_data",
        "filtered_data",
        "analysis_suggestions",
        "query_input",
        "custom_query_input",
        "analysis_interpretation"
    ]
    for key in keys_to_reset:
        if key == "messages" or key == "analysis_suggestions":
             st.session_state[key] = []
        else:
             st.session_state[key] = None
