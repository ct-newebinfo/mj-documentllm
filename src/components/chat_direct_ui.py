"""
純對話測試 UI - 用於測試 LLM 和 GPU 效能
整合自 test_ollama_direct.py
"""
import streamlit as st
import requests
import time
from src.utils import config
from src.utils import session
from src.utils import logging

logger = logging.logger

def render(provider: str, model_name: str, local_url: str, api_key: str = None):
    """
    Render direct chat testing interface
    """
    st.subheader("🧪 純對話測試模式")
    
    st.info("""
**📌 此模式用途**
- 測試 LLM 回應速度與 GPU 使用情況
- 驗證模型載入是否正確
- 調整 Context Window 等參數

**💡 使用提示**
- 開啟工作管理員 → 效能 → GPU → 觀察 "Cuda" 活動
- 查看下方效能統計資訊確認 GPU 是否運作
""")
    
    # Test Parameters
    with st.expander("🛠️ 測試參數設定", expanded=True):
        # Add Test Mode Selection
        test_mode = st.radio(
            "測試模式",
            ["⚡ 快速反應測試 (Short)", "🐢 長文本負載測試 (Long)"],
            horizontal=True,
            help="Short: 512 tokens / 30s timeout | Long: 8192 tokens / 600s timeout"
        )
        
        # Dynamic Defaults based on Mode
        if "Short" in test_mode:
            default_max_tokens = 512
            max_token_limit = 2048
            timeout_setting = 30
        else:
            default_max_tokens = 4096
            max_token_limit = 8192
            timeout_setting = 600
        
        col1, col2 = st.columns(2)
        
        with col1:
            context_window = st.select_slider(
                "Context Window",
                options=[4096, 8192, 16384, 24576, 32768],
                value=16384,
                key="chat_context"
            )
            
            temperature = st.slider(
                "Temperature",
                min_value=0.0,
                max_value=2.0,
                value=0.3,
                step=0.1,
                key="chat_temp"
            )
        
        with col2:
            max_tokens = st.number_input(
                "Max Tokens",
                min_value=50,
                max_value=max_token_limit,
                value=default_max_tokens,
                step=50,
                key="chat_max_tokens"
            )
            
            num_gpu = st.selectbox(
                "GPU 設定",
                options=[("全部 GPU", -1), ("CPU only", 0), ("1 個 GPU", 1)],
                format_func=lambda x: x[0],
                index=0,
                key="chat_gpu"
            )
    
    # Test Prompts Templates
    with st.expander("📝 測試 Prompt 範本"):
        templates = {
            "短回應測試（~50 tokens）": "請用一句話說明什麼是人工智慧。",
            "中等回應測試（~200 tokens）": "請簡述機器學習的基本原理，約 100 字。",
            "長回應測試（~500 tokens）": "請寫一篇關於人工智慧未來發展的短文，約 300 字。",
            "推理測試": "小明有 5 顆蘋果，他給了小華 2 顆，又買了 3 顆。請問小明現在有幾顆蘋果？請逐步推理。",
            "翻譯測試": "請將以下文字翻譯成英文：「台灣是一個美麗的島嶼，擁有豐富的文化和美食。」"
        }
        
        selected_template = st.selectbox(
            "選擇範本",
            options=list(templates.keys()),
            key="chat_template"
        )
        
        if st.button("📋 載入範本", key="load_template"):
            st.session_state['template_text'] = templates[selected_template]
            st.rerun()
    
    st.divider()
    
    # Chat Interface
    st.markdown("### 💬 對話介面")
    
    # Display chat history
    messages = session.get("chat_direct_messages", [])
    
    for message in messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            if "stats" in message:
                with st.expander("📊 效能統計"):
                    stats = message["stats"]
                    col1, col2, col3 = st.columns(3)
                    col1.metric("總耗時", f"{stats.get('total_time', 0):.2f} 秒")
                    col2.metric("生成速度", f"{stats.get('tokens_per_sec', 0):.2f} tokens/sec")
                    col3.metric("生成 Tokens", stats.get('eval_count', 0))
    
    # Chat input
    user_input = st.chat_input("請輸入訊息...")
    
    # Use template if available
    if 'template_text' in st.session_state and st.session_state['template_text']:
        user_input = st.session_state['template_text']
        del st.session_state['template_text']
    
    if user_input:
        # Add user message
        messages.append({"role": "user", "content": user_input})
        session.set("chat_direct_messages", messages)
        
        with st.chat_message("user"):
            st.markdown(user_input)
        
        # AI Response
        with st.chat_message("assistant"):
            with st.spinner("AI 正在思考中..."):
                try:
                    # Prepare payload
                    if provider == "Ollama" or provider == "LM Studio":
                        # Direct Ollama API call
                        if not local_url.endswith("/api/chat"):
                            api_url = local_url.rstrip("/") + "/api/chat"
                        else:
                            api_url = local_url
                        
                        payload = {
                            "model": model_name,
                            "messages": [{"role": "user", "content": user_input}],
                            "stream": False,
                            "keep_alive": -1,  # 永久駐留在 VRAM，不要卸載
                            "options": {
                                "num_gpu": num_gpu[1],
                                "num_ctx": context_window,
                                "num_predict": max_tokens,
                                "temperature": temperature
                            }
                        }
                        
                        start_time = time.time()
                        response = requests.post(api_url, json=payload, timeout=timeout_setting)
                        elapsed_time = time.time() - start_time
                        
                        if response.status_code == 200:
                            result = response.json()
                            content = result.get('message', {}).get('content', '無回應內容')
                            
                            # Display response
                            st.markdown(content)
                            
                            # Collect stats
                            stats = {
                                "total_time": elapsed_time,
                                "eval_count": result.get('eval_count', 0),
                                "prompt_eval_count": result.get('prompt_eval_count', 0)
                            }
                            
                            # Calculate tokens/sec
                            if 'eval_duration' in result and result['eval_duration'] > 0:
                                eval_duration = result['eval_duration'] / 1e9
                                stats['tokens_per_sec'] = stats['eval_count'] / eval_duration
                            else:
                                stats['tokens_per_sec'] = 0
                            
                            # Display stats
                            st.divider()
                            st.markdown("##### 📊 效能統計")
                            col1, col2, col3, col4 = st.columns(4)
                            col1.metric("總耗時", f"{stats['total_time']:.2f} 秒")
                            col2.metric("生成速度", f"{stats['tokens_per_sec']:.2f} t/s")
                            col3.metric("生成 Tokens", stats['eval_count'])
                            col4.metric("Prompt Tokens", stats['prompt_eval_count'])
                            
                            st.success("✅ 請檢查工作管理員的 GPU 使用情況！")
                            
                            # Add to history
                            messages.append({
                                "role": "assistant",
                                "content": content,
                                "stats": stats
                            })
                        else:
                            error_msg = f"❌ 請求失敗 (狀態碼: {response.status_code})\n{response.text}"
                            st.error(error_msg)
                            messages.append({"role": "assistant", "content": error_msg})
                    
                    else:
                        st.warning("純對話測試模式目前只支援 Ollama/LM Studio")
                        messages.append({"role": "assistant", "content": "⚠️ 請切換到 Ollama 或 LM Studio"})
                
                except requests.exceptions.Timeout:
                    error_msg = f"❌ 請求逾時（超過 {timeout_setting} 秒）\n若需要更長回應時間，請切換至「🐢 長文本負載測試」模式。"
                    st.error(error_msg)
                    messages.append({"role": "assistant", "content": error_msg})
                except requests.exceptions.ConnectionError:
                    error_msg = "❌ 連線錯誤：無法連接到 LLM 服務\n請確認服務是否正在運行"
                    st.error(error_msg)
                    messages.append({"role": "assistant", "content": error_msg})
                except Exception as e:
                    error_msg = f"❌ 發生錯誤: {str(e)}"
                    st.error(error_msg)
                    logger.error(f"Direct chat error: {e}", exc_info=True)
                    messages.append({"role": "assistant", "content": error_msg})
                
                session.set("chat_direct_messages", messages)
                st.rerun()
    
    # Clear button
    if messages:
        st.divider()
        if st.button("🗑️ 清除對話紀錄", key="clear_chat"):
            session.set("chat_direct_messages", [])
            st.rerun()
