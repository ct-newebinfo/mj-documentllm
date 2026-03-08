import networkx as nx
import json
import traceback
import os
import torch
import re
from typing import List, Dict, Set, Optional
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig
from src.utils import logging
from src.utils import config

logger = logging.logger

class GraphRAGService:
    def __init__(self, persist_path: str = None):
        """初始化 Graph RAG 服務"""
        self.persist_path = persist_path or os.path.join(config.DATA_DIR, "knowledge_graph.json")
        self.graph = nx.Graph()
        self._load_graph()
        
        # Local Model state
        self.model = None
        self.tokenizer = None
        self._model_initialized = False

    def _init_local_model(self):
        """初始化本地圖譜模型 (Lazy Loading)"""
        if self._model_initialized:
            return True
            
        try:
            model_id = config.GRAPH_MODEL_ID
            device = config.GRAPH_MODEL_DEVICE
            
            logger.info(f"Loading Graph Model: {model_id} on {device}")
            
            # [VRAM Safety] Unload Ollama model before loading local model
            try:
                from src.services.llm_service import llm_service
                logger.info("🧹 Pre-flight: Unloading Ollama model to free VRAM...")
                llm_service.unload_ollama_model()
            except Exception as e:
                logger.warning(f"⚠️ Failed to unload Ollama model: {e}")

            # Clean up memory
            import gc
            gc.collect()
            torch.cuda.empty_cache()

            self.tokenizer = AutoTokenizer.from_pretrained(model_id, trust_remote_code=True)
            
            quantization_config = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=torch.float16
            )
            
            self.model = AutoModelForCausalLM.from_pretrained(
                model_id,
                device_map=device,
                quantization_config=quantization_config,
                trust_remote_code=True
            )
            
            # Workaround for Breeze-3B / InternVL text-only mode
            if not hasattr(self.model, 'img_context_token_id') or self.model.img_context_token_id is None:
                self.model.img_context_token_id = 0
            
            self._model_initialized = True
            return True
        except Exception as e:
            logger.error(f"Failed to load local graph model: {e}")
            if "CUDA out of memory" in str(e):
                logger.critical("VRAM Insufficient! Please close other GPU applications.")
            return False

    def unload_model(self):
        """強制釋放圖譜模型顯存"""
        if self.model:
            import gc
            logger.info(f"🔻 Unloading Graph Model: {config.GRAPH_MODEL_ID}")
            del self.model
            del self.tokenizer
            self.model = None
            self.tokenizer = None
            gc.collect()
            torch.cuda.empty_cache()
            self._model_initialized = False
            logger.info("✅ Graph Model unloaded via PyTorch cache clear.")
            return True
        return False

    def _load_graph(self):
        """從檔案載入圖譜"""
        if os.path.exists(self.persist_path):
            try:
                with open(self.persist_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    # 重新建構 NetworkX 圖
                    for node_data in data.get("nodes", []):
                        self.graph.add_node(node_data["id"], **node_data.get("metadata", {}))
                    for edge_data in data.get("edges", []):
                        self.graph.add_edge(
                            edge_data["source"], 
                            edge_data["target"], 
                            relation=edge_data.get("relation", ""),
                            weight=edge_data.get("weight", 1.0)
                        )
                logger.info(f"Loaded Knowledge Graph with {self.graph.number_of_nodes()} nodes")
            except Exception as e:
                logger.error(f"Failed to load graph: {e}")
                self.graph = nx.Graph()
        else:
            self.graph = nx.Graph()

    def save_graph(self):
        """將圖譜儲存到檔案"""
        try:
            data = {
                "nodes": [{"id": n, "metadata": self.graph.nodes[n]} for n in self.graph.nodes()],
                "edges": [
                    {
                        "source": u, 
                        "target": v, 
                        "relation": d.get("relation", ""), 
                        "weight": d.get("weight", 1.0)
                    } 
                    for u, v, d in self.graph.edges(data=True)
                ]
            }
            os.makedirs(os.path.dirname(self.persist_path), exist_ok=True)
            with open(self.persist_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            logger.info(f"Saved Knowledge Graph with {self.graph.number_of_nodes()} nodes")
        except Exception as e:
            logger.error(f"Failed to save graph: {e}")

    def _call_graph_model(self, messages: List[Dict], max_tokens: int = None) -> str:
        """
        純粹的圖譜模型調用（解耦邏輯）
        
        Args:
            messages: OpenAI 格式的對話訊息
            max_tokens: 最大輸出 Token 數（None 則使用 config 預設）
        
        Returns:
            str: 模型輸出的原始文本
        """
        if not self._init_local_model():
            logger.warning("Graph model not initialized")
            return ""
        
        max_tokens = max_tokens or config.GRAPH_MAX_OUTPUT_TOKENS
        
        try:
            inputs = self.tokenizer.apply_chat_template(
                messages, 
                tokenize=True, 
                add_generation_prompt=True, 
                return_tensors="pt"
            ).to(self.model.device)
            
            attention_mask = torch.ones_like(inputs)
            
            if self.tokenizer.pad_token_id is None:
                self.tokenizer.pad_token_id = self.tokenizer.eos_token_id
            
            outputs = self.model.generate(
                input_ids=inputs,
                attention_mask=attention_mask,
                pad_token_id=self.tokenizer.pad_token_id,
                pixel_values=None,
                max_new_tokens=max_tokens,
                do_sample=False,
            )
            
            generated_ids = outputs[0][len(inputs[0]):]
            response_text = self.tokenizer.decode(generated_ids, skip_special_tokens=True)
            
            return response_text.strip()
            
        except Exception as e:
            logger.error(f"Graph model call failed: {e}")
            return ""
    
    def _parse_extraction_result(self, raw_text: str) -> Dict:
        """
        解析圖譜萃取結果（解耦 JSON 處理邏輯）
        
        Args:
            raw_text: 模型輸出的原始文本
        
        Returns:
            Dict: {"entities": [...], "relations": [...]}
        """
        # 尋找 JSON 邊界
        start_idx = raw_text.find('{')
        end_idx = raw_text.rfind('}')
        
        if start_idx == -1 or end_idx == -1:
            logger.warning("No JSON brackets found in graph model response")
            return {"entities": [], "relations": []}
        
        json_text = raw_text[start_idx : end_idx + 1]
        
        # 嘗試解析 JSON
        try:
            result = json.loads(json_text)
            return result
        except json.JSONDecodeError:
            # Recovery Strategy
            if "{" in json_text and "}" in json_text:
                try:
                    # Attempt 1: Wrap in list
                    fixed_text = f"[{json_text}]"
                    result = json.loads(fixed_text)
                    
                    # Normalize
                    normalized = {"entities": [], "relations": []}
                    if isinstance(result, list):
                        for item in result:
                            if "subject" in item and "relation" in item:
                                normalized["relations"].append(item)
                            elif "name" in item and "type" in item:
                                normalized["entities"].append(item)
                    result = normalized
                    logger.warning("Recovered JSON from malformed output")
                except:
                    logger.warning(f"Failed to recover JSON. Raw: {json_text[:200]}...")
                    result = {"entities": [], "relations": []}
            else:
                result = {"entities": [], "relations": []}
        
        return result


    def extract_entities_from_chunk(
        self, 
        text: str, 
        chunk_id: Optional[str] = None,
        max_tokens: int = None
    ) -> Dict:
        """
        從單一文本 Chunk 萃取實體與關係（重構後的核心方法）
        
        Args:
            text: 文本片段
            chunk_id: Chunk 識別碼（用於 Debug）
            max_tokens: 最大輸出 Token（None 則使用預設）
        
        Returns:
            Dict: {"entities": [...], "relations": [...]}
        """
        if not self._init_local_model():
            logger.warning("Graph model not initialized, skipping extraction")
            return {"entities": [], "relations": []}
        
        system_prompt = """You are an expert Knowledge Graph technician.
Your task is to extract entities (people, places, organizations, concepts) and their relationships from the given text.
Return the result strictly in JSON format with two keys: "entities" and "relations".
- "entities": list of objects with "name", "type", "description".
- "relations": list of objects with "subject", "relation", "object".

Example Output:
{
  "entities": [
    {"name": "Alice", "type": "Person", "description": "A researcher"},
    {"name": "AI Lab", "type": "Organization", "description": "Research facility"}
  ],
  "relations": [
    {"subject": "Alice", "relation": "works at", "object": "AI Lab"}
  ]
}
Do not output any markdown code blocks or additional text. Just the JSON valid string."""
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Text to analyze:\n{text}"}
        ]
        
        # 調用模型（解耦）
        raw_response = self._call_graph_model(messages, max_tokens)
        
        if not raw_response:
            return {"entities": [], "relations": []}
        
        # 解析 JSON（解耦）
        result = self._parse_extraction_result(raw_response)
        
        # Debug Log
        if chunk_id:
            logger.debug(f"Chunk {chunk_id}: Extracted {len(result.get('entities', []))} entities, {len(result.get('relations', []))} relations")
        
        return result
    
    def extract_entities(self, text: str) -> Dict:
        """
        向後相容的舊 API（呼叫新方法）
        
        ⚠️ Deprecated: 請使用 extract_entities_from_chunk 或 build_graph_from_text
        """
        logger.warning("extract_entities is deprecated, use build_graph_from_text for large documents")
        return self.extract_entities_from_chunk(text)
    
    def build_graph_from_text(
        self, 
        text: str, 
        doc_id: str = "doc",
        progress_callback = None
    ) -> int:
        """
        從大型文本建構知識圖譜（支援分段處理）
        
        Args:
            text: 完整文本
            doc_id: 文檔識別碼前綴
            progress_callback: Optional[Callable[[int, int, str], None]]
                進度回報函數 (current, total, message)
        
        Returns:
            int: 成功萃取的 Chunk 數量
        """
        # Step 1: 文本切分（Sliding Window）
        chunk_size = config.GRAPH_CHUNK_SIZE
        overlap = config.GRAPH_OVERLAP_SIZE
        
        chunks = []
        start = 0
        while start < len(text):
            end = min(start + chunk_size, len(text))
            chunk_text = text[start:end]
            chunks.append(chunk_text)
            start += (chunk_size - overlap)  # Sliding window
        
        total_chunks = len(chunks)
        logger.info(f"📊 Graph Building: Split into {total_chunks} chunks (Size: {chunk_size} chars, Overlap: {overlap})")
        
        # Step 2: 平行萃取（Map Phase）
        success_count = 0
        for i, chunk in enumerate(chunks):
            chunk_id = f"{doc_id}_chunk_{i+1}"
            
            # 進度回報
            if progress_callback:
                progress_callback(i+1, total_chunks, f"Extracting entities from chunk {i+1}/{total_chunks}")
            
            logger.info(f"📊 Graph Extraction {i+1}/{total_chunks} | Chunk: {len(chunk)} chars")
            
            # 萃取實體與關係
            extraction_result = self.extract_entities_from_chunk(chunk, chunk_id=chunk_id)
            
            # 驗證結果
            entities_count = len(extraction_result.get("entities", []))
            relations_count = len(extraction_result.get("relations", []))
            
            if entities_count > 0 or relations_count > 0:
                # Step 3: 累加到圖譜（Reduce Phase）
                self.add_triplets(extraction_result, chunk_id)
                success_count += 1
                logger.info(f"✅ Chunk {i+1}: Added {entities_count} entities, {relations_count} relations")
            else:
                logger.warning(f"⚠️ Chunk {i+1}: No entities extracted")
        
        # 儲存圖譜
        self.save_graph()
        
        logger.info(f"🎉 Graph Building Complete: {success_count}/{total_chunks} chunks processed successfully")
        return success_count

    def add_triplets(self, extraction_data: Dict, chunk_id: str):
        """
        將萃取數據加入圖譜 (SA-RAG 強化版)
        
        Args:
            extraction_data: {"entities": [...], "relations": [...]}
            chunk_id: 關聯的文本區塊 ID (Document Node)
        """
        entities = extraction_data.get("entities", [])
        relations = extraction_data.get("relations", [])
        
        # 1. 加入 Document 節點
        self.graph.add_node(chunk_id, type="document")
        
        # 2. 處理實體與描述
        for ent in entities:
            name = ent.get("name", "").strip()
            if not name: continue
            
            # 實體節點 (Entity Node)
            if name not in self.graph:
                self.graph.add_node(name, type="entity", aliases=ent.get("aliases", []), ent_type=ent.get("type", ""))
            
            # 建立 Document -> Entity 的 describes 邊
            self.graph.add_edge(chunk_id, name, relation="describes", type="describes", weight=1.0)
            
            # 描述節點 (Description Node)
            desc_text = ent.get("description", "").strip()
            if desc_text:
                desc_id = f"desc_{hash(desc_text)}"
                self.graph.add_node(desc_id, type="description", text=desc_text)
                # 建立 Description -> Entity 的 describes 邊
                self.graph.add_edge(desc_id, name, relation="describes", type="describes", weight=1.0)

        # 3. 處理關係 (Entity -> Entity)
        for rel in relations:
            # 增強 Robustness: 處理非字串型別
            sub_raw = rel.get("subject")
            obj_raw = rel.get("object")
            rel_raw = rel.get("relation")
            
            # Helper to sanitize input
            def sanitize(val):
                if isinstance(val, list):
                    return " ".join([str(v) for v in val]).strip()
                if val is None:
                    return ""
                return str(val).strip()

            sub = sanitize(sub_raw)
            obj = sanitize(obj_raw)
            rel_text = sanitize(rel_raw)
            
            if not sub or not obj: continue
            
            # 確保節點存在
            for node in [sub, obj]:
                if node not in self.graph:
                    self.graph.add_node(node, type="entity")
            
            # 建立或更新 related_to 邊
            if self.graph.has_edge(sub, obj):
                self.graph[sub][obj]['weight'] = self.graph[sub][obj].get('weight', 1.0) + 0.1
            else:
                self.graph.add_edge(sub, obj, type="related_to", relation=rel_text, weight=1.0)

    def spreading_activation(
        self, 
        seed_entities: List[str], 
        max_steps: int = 3, 
        decay: float = 0.7, 
        threshold: float = 0.5,
        c: float = 0.4
    ) -> List[str]:
        """
        擴散激活演算法 (符合 SA-RAG 論文公式)
        
        aj = min(1, aj + sum(ai * w_prime))
        w_prime = (w - c) / (1 - c)
        """
        if not seed_entities:
            return []

        # 初始化激活值
        activations = {entity: 1.0 for entity in seed_entities if entity in self.graph}
        
        # 開始擴散 (BFS 方式)
        import collections
        queue = collections.deque(seed_entities)
        
        for _ in range(max_steps):
            if not queue: break
            level_size = len(queue)
            for _ in range(level_size):
                u = queue.popleft()
                ai = activations.get(u, 0)
                
                for v in self.graph.neighbors(u):
                    # 取得原始權重
                    w = self.graph[u][v].get('weight', 1.0)
                    
                    # 邊權重重縮放 (Edge Rescaling)
                    # 假設原始 w 至少為 c，否則設為 0
                    w_prime = max(0, (w - c) / (1 - c)) if w > c else 0
                    if w_prime == 0: continue
                    
                    # 傳播公式: aj = min(1, aj + ai * w_prime)
                    delta = ai * w_prime * decay
                    old_aj = activations.get(v, 0)
                    new_aj = min(1.0, old_aj + delta)
                    
                    if new_aj > old_aj:
                        activations[v] = new_aj
                        if v not in queue:
                            queue.append(v)

        # 篩選激活的節點並收集關聯的 Document (Chunk IDs)
        activated_docs = []
        for node, val in activations.items():
            if val >= threshold:
                # 如果是實體，找出連向它的 Document
                if self.graph.nodes[node].get('type') == 'entity':
                    for neighbor in self.graph.neighbors(node):
                        if self.graph.nodes[neighbor].get('type') == 'document':
                            activated_docs.append(neighbor)
                # 如果本身就是 Document
                elif self.graph.nodes[node].get('type') == 'document':
                    activated_docs.append(node)
        
        return list(set(activated_docs))

# Singleton
graph_rag_service = GraphRAGService()
