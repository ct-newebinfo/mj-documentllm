"""
RAG Service - 優化版文件問答系統
使用 ChromaDB + BGE 大型嵌入模型 + Apple Silicon MPS 加速
針對 MacBook Air M4 24GB RAM 優化
"""

import os
from typing import List, Dict, Optional
import hashlib
import torch
from src.utils import config
from src.utils import logging
from src.services.graph_rag_service import graph_rag_service

logger = logging.logger

class RAGService:
    def __init__(self, persist_directory: str = None):
        """初始化 RAG 服務"""
        self.persist_directory = persist_directory or os.path.join(config.DATA_DIR, "chroma_db")
        self.collection = None
        self.embedder = None
        self.reranker = None
        self._initialized = False
        self.device = self._get_device()
        
    def _get_device(self):
        """自動檢測最佳設備 (MPS > CUDA > CPU)"""
        if torch.backends.mps.is_available():
            logger.info("Using Apple Silicon MPS acceleration")
            return "mps"
        elif torch.cuda.is_available():
            logger.info("Using CUDA GPU acceleration")
            return "cuda"
        else:
            logger.info("Using CPU (consider enabling MPS for better performance)")
            return "cpu"
        
    def _lazy_init(self):
        """延遲初始化（首次使用時才載入模型）"""
        if self._initialized:
            return True
            
        try:
            import chromadb
            from sentence_transformers import SentenceTransformer, CrossEncoder
            
            logger.info("Initializing RAG Service with optimized models...")
            
            # 改用 Multilingual-E5-Large 模型
            # intfloat/multilingual-e5-large: 支援多語言, 需要 query: / passage: 前綴
            model_name = 'intfloat/multilingual-e5-large'
            logger.info(f"Loading embedding model: {model_name} on {self.device}")
            
            self.embedder = SentenceTransformer(model_name, device=self.device)
            
            # 載入 Re-ranker 模型 (提升檢索精確度)
            # nvidia/llama-nemotron-rerank-1b-v2: 精準度更高, 支援 GPU 加速
            reranker_name = 'nvidia/llama-nemotron-rerank-1b-v2'
            logger.info(f"Loading reranker model: {reranker_name}")
            self.reranker = CrossEncoder(
                reranker_name, 
                device=self.device,
                trust_remote_code=True,
                model_kwargs={"torch_dtype": "auto"}
            )
            
            # 確保目錄存在
            os.makedirs(self.persist_directory, exist_ok=True)
            
            # 初始化 ChromaDB
            self.client = chromadb.PersistentClient(path=self.persist_directory)
            
            self._initialized = True
            logger.info("RAG Service initialized successfully")
            return True
            
        except ImportError as e:
            logger.error(f"RAG dependencies not installed: {e}")
            logger.error("Please install: pip install chromadb sentence-transformers torch")
            return False
        except Exception as e:
            logger.error(f"RAG init failed: {e}")
            return False
    
    def _get_or_create_collection(self, collection_name: str, file_metadata: Dict = None):
        """取得或建立集合"""
        if not self._lazy_init():
            return None
        
        from datetime import datetime
        metadata = {"hnsw:space": "cosine"}
        if file_metadata:
            metadata.update({
                "file_name": file_metadata.get("file_name", "Unknown"),
                "file_type": file_metadata.get("file_type", "Unknown"),
                "indexed_at": datetime.now().isoformat()
            })
        
        return self.client.get_or_create_collection(
            name=collection_name,
            metadata=metadata
        )
    
    def _chunk_text_advanced(self, text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
        """
        改進的文本切片策略
        - 使用更大的 chunk_size (500) 以保留更多上下文
        - 智能邊界檢測
        - 支援中英文混合
        """
        chunks = []
        start = 0
        text_len = len(text)
        
        while start < text_len:
            end = start + chunk_size
            chunk = text[start:end]
            
            # 嘗試在句子邊界切割
            if end < text_len:
                # 優先級: 段落 > 句子 > 標點
                separators = ['\n\n', '。\n', '。', '！', '？', '.', '!', '?', '\n']
                for sep in separators:
                    last_sep = chunk.rfind(sep)
                    if last_sep > chunk_size // 2:  # 至少切一半
                        chunk = chunk[:last_sep + len(sep)]
                        end = start + last_sep + len(sep)
                        break
            
            if chunk.strip():
                chunks.append(chunk.strip())
            
            start = end - overlap
        
        logger.info(f"Text chunked into {len(chunks)} pieces (chunk_size={chunk_size}, overlap={overlap})")
        return chunks
    
    def index_document(self, file_path: str, content: str, metadata: Dict = None, build_graph: bool = True, llm_model_name: str = None) -> Dict[str, any]:
        """
        索引文件 (支援元數據與知識圖譜)
        
        Args:
            file_path: 文件路徑
            content: 文件內容
            metadata: 額外的元數據 (如文件類型、日期等)
            build_graph: 是否同步建立知識圖譜
            llm_model_name: 指定用於知識圖譜抽取的 LLM 模型名稱 (選填)
        """
        if not self._lazy_init():
            return {"success": False, "error": "RAG Service not initialized"}
        # 使用檔案路徑的雜湊作為集合名稱
        doc_id = hashlib.md5(file_path.encode()).hexdigest()[:16]
        collection_name = f"doc_{doc_id}"
        
        try:
            # 準備元數據
            base_metadata = {
                "file_type": os.path.splitext(file_path)[1],
                "file_name": os.path.basename(file_path),
                "doc_id": doc_id
            }
            if metadata:
                base_metadata.update(metadata)
            
            # 檢查集合是否已存在
            try:
                existing_collection = self.client.get_collection(collection_name)
                logger.info(f"Collection {collection_name} already exists, will update it")
                # 刪除舊集合以重新索引
                self.client.delete_collection(collection_name)
            except:
                pass
            
            # 建立新集合
            collection = self._get_or_create_collection(collection_name, base_metadata)
            
            # 使用改進的切片策略
            chunks = self._chunk_text_advanced(content)
            
            if not chunks:
                return {"success": False, "error": "Document has no content"}
            
            # 生成嵌入向量 (批次處理以提升效率)
            # E5 模型需要 "passage: " 前綴
            logger.info(f"Generating embeddings for {len(chunks)} chunks...")
            embeddings = self.embedder.encode(
                [f"passage: {chunk}" for chunk in chunks], 
                batch_size=32,  # 批次處理
                show_progress_bar=True,
                convert_to_numpy=True  # 確保轉換為 numpy
            )
            
            # 轉換為列表
            if hasattr(embeddings, 'tolist'):
                embeddings = embeddings.tolist()
            elif isinstance(embeddings, list):
                # 已經是 list,不需要轉換
                pass
            else:
                # 嘗試轉換
                embeddings = list(embeddings)
            
            # 準備chunk元數據
            chunk_base_metadata = {"source": file_path, "doc_id": doc_id}
            
            metadatas = [
                {**chunk_base_metadata, "chunk_id": f"{doc_id}_{i}", "chunk_text_preview": chunk[:100]}
                for i, chunk in enumerate(chunks)
            ]
            
            # 加入集合
            collection.add(
                ids=[f"chunk_{i}" for i in range(len(chunks))],
                embeddings=embeddings,
                documents=chunks,
                metadatas=metadatas
            )
            
            self.collection = collection
            
            # --- 知識圖譜擴展 ---
            if build_graph:
                logger.info(f"Building Knowledge Graph for {len(chunks)} chunks...")
                from src.services.llm_service import llm_service
                
                # 為了節省資源，我們先處理前 20 個 chunk
                process_limit = min(len(chunks), 20) 
                
                # 決定使用的模型 (本地圖譜模型由 GraphRAGService 內部管理)
                # extraction_model = llm_model_name or config.DEFAULT_OLLAMA_MODEL
                
                for i in range(process_limit):
                    chunk = chunks[i]
                    cid = f"{doc_id}_{i}"
                    # 改用 GraphRAGService 內部的 extract_entities (使用本地模型)
                    extraction_data = graph_rag_service.extract_entities(chunk)
                    if extraction_data:
                        graph_rag_service.add_triplets(extraction_data, cid)
                
                graph_rag_service.save_graph()
            
            logger.info(f"Document indexed successfully: {len(chunks)} chunks (Graph built: {build_graph})")
            return {
                "success": True,
                "collection_name": collection_name,
                "chunks_count": len(chunks),
                "embedding_dim": len(embeddings[0]) if embeddings else 0
            }
            
        except Exception as e:
            logger.error(f"Error indexing document: {e}", exc_info=True)
            return {"success": False, "error": str(e)}
    
    def list_indexed_documents(self) -> List[Dict]:
        """列出所有已索引的文件"""
        if not self._lazy_init():
            return []
        
        try:
            collections = self.client.list_collections()
            docs = []
            for col in collections:
                if col.name.startswith('doc_'):
                    # 從 metadata 獲取文件資訊
                    file_name = col.metadata.get('file_name', 'Unknown')
                    
                    # 如果元數據中沒有文件名,嘗試從文檔中獲取
                    if file_name == 'Unknown' and col.count() > 0:
                        try:
                            # 獲取第一個文檔的元數據
                            result = col.get(limit=1, include=['metadatas'])
                            if result and result['metadatas'] and len(result['metadatas']) > 0:
                                source = result['metadatas'][0].get('source', '')
                                if source:
                                    file_name = os.path.basename(source)
                        except:
                            pass
                    
                    docs.append({
                        'collection_name': col.name,
                        'file_name': file_name,
                        'file_type': col.metadata.get('file_type', 'Unknown'),
                        'indexed_at': col.metadata.get('indexed_at', 'Unknown'),
                        'count': col.count()
                    })
            
            # 按索引時間排序 (最新的在前)
            docs.sort(key=lambda x: x['indexed_at'], reverse=True)
            return docs
        except Exception as e:
            logger.error(f"Error listing documents: {e}")
            return []
    
    def switch_to_document(self, collection_name: str) -> bool:
        """切換到指定的文件集合"""
        if not self._lazy_init():
            return False
        
        try:
            self.collection = self.client.get_collection(collection_name)
            logger.info(f"Switched to collection: {collection_name}")
            return True
        except Exception as e:
            logger.error(f"Error switching to collection {collection_name}: {e}")
            return False
    
    def delete_document_index(self, collection_name: str) -> bool:
        """刪除指定文件的索引"""
        if not self._lazy_init():
            return False
        
        try:
            self.client.delete_collection(collection_name)
            logger.info(f"Deleted collection: {collection_name}")
            if self.collection and hasattr(self.collection, 'name') and self.collection.name == collection_name:
                self.collection = None
            return True
        except Exception as e:
            logger.error(f"Error deleting collection {collection_name}: {e}")
            return False
    
    def search_across_collections(
        self, 
        collection_names: List[str], 
        query: str, 
        n_results: int = 5,
        use_rerank: bool = True
    ) -> List[Dict]:
        """
        在多個文件中搜索
        
        Args:
            collection_names: 要搜索的集合名稱列表
            query: 查詢文本
            n_results: 最終返回結果數
            use_rerank: 是否使用 re-ranking
        """
        if not collection_names:
            return []
        
        all_results = []
        doc_info_map = {}  # 用於存儲文件資訊
        
        # 獲取所有文件資訊
        indexed_docs = self.list_indexed_documents()
        for doc in indexed_docs:
            doc_info_map[doc['collection_name']] = doc['file_name']
        
        # 在每個集合中搜索
        for col_name in collection_names:
            if self.switch_to_document(col_name):
                try:
                    if use_rerank and self.reranker:
                        results = self.search_with_rerank(query, n_results * 2)
                    else:
                        results = self.search(query, n_results * 2)
                    
                    # 添加來源資訊
                    for r in results:
                        r['source_collection'] = col_name
                        r['source_file'] = doc_info_map.get(col_name, 'Unknown')
                    
                    all_results.extend(results)
                    logger.info(f"Found {len(results)} results in {col_name}")
                except Exception as e:
                    logger.error(f"Error searching in {col_name}: {e}")
        
        # 按相關度排序
        if use_rerank and all_results and 'rerank_score' in all_results[0]:
            all_results.sort(key=lambda x: x.get('rerank_score', 0), reverse=True)
        else:
            all_results.sort(key=lambda x: x.get('distance', 1.0))
        
        logger.info(f"Total {len(all_results)} results from {len(collection_names)} collections")
        return all_results[:n_results]
    
    def search(self, query: str, n_results: int = 5) -> List[Dict]:
        """基礎語義搜索"""
        if not self.collection:
            logger.warning("No collection available for search")
            return []
        
        try:
            # 生成查詢的嵌入向量
            # E5 模型需要 "query: " 前綴
            query_embedding = self.embedder.encode([f"query: {query}"], convert_to_numpy=True).tolist()
            
            # 搜索
            results = self.collection.query(
                query_embeddings=query_embedding,
                n_results=n_results
            )
            
            # 格式化結果
            formatted = []
            if results['documents'] and results['documents'][0]:
                for i, doc in enumerate(results['documents'][0]):
                    formatted.append({
                        "content": doc,
                        "distance": results['distances'][0][i] if results['distances'] else 0,
                        "metadata": results['metadatas'][0][i] if results['metadatas'] else {}
                    })
            
            return formatted
            
        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []
    
    def search_with_rerank(self, query: str, n_results: int = 5, initial_k: int = 20) -> List[Dict]:
        """
        使用 Re-ranking 的進階搜索
        
        Args:
            query: 查詢文本
            n_results: 最終返回結果數
            initial_k: 初步檢索數量 (應大於 n_results)
        """
        if not self.collection or not self.reranker:
            logger.warning("Collection or reranker not available, falling back to basic search")
            return self.search(query, n_results)
        
        try:
            # 步驟 1: 初步檢索更多結果
            initial_results = self.search(query, min(initial_k, 50))
            
            if not initial_results:
                return []
            
            # 步驟 2: Re-ranking
            logger.info(f"Re-ranking {len(initial_results)} results...")
            
            # Nvidia Llama-Nemotron 專用 Prompt 格式
            sanitized_query = str(query).strip() if query else ""
            pairs = []
            valid_indices = []

            for i, r in enumerate(initial_results):
                content = r.get('content')
                if content is None:
                    content = ""
                else:
                    content = str(content)
                
                # 建構 prompt
                # CrossEncoder 改為接收 [query, content] 的 List[List[str]]
                pairs.append([sanitized_query, content])
                valid_indices.append(i)

            if not pairs:
                logger.warning("No valid pairs for reranking")
                return []

            scores = self.reranker.predict(pairs, show_progress_bar=False)
            
            # 步驟 3: 按分數排序
            ranked = sorted(
                zip(initial_results, scores),
                key=lambda x: x[1],
                reverse=True
            )
            
            # 返回 top-k
            final_results = []
            for result, score in ranked[:n_results]:
                result['rerank_score'] = float(score)
                final_results.append(result)
            
            logger.info(f"Returned top {len(final_results)} re-ranked results")
            return final_results
            
        except Exception as e:
            logger.error(f"Re-ranking failed: {e}, falling back to basic search")
            return self.search(query, n_results)
    
    def get_context_for_query(
        self, 
        query: str, 
        n_results: int = 5, 
        use_rerank: bool = True,
        use_graph: bool = False,
        tau_a: float = 0.5,
        tau_d: float = 0.45,
        tau_r: float = 0.5
    ) -> str:
        """
        取得查詢的相關上下文（SA-RAG 強化版）
        """
        # 1. 向量檢索
        results = []
        if use_rerank and self.reranker:
            results = self.search_with_rerank(query, n_results * 2)
        else:
            results = self.search(query, n_results * 2)
        
        # 門檻值過濾 (tau_d)
        # BGE Cosine Similarity 通常在 0-1 之間，這裡假設 distance 已轉為 similarity
        # ChromaDB 預設回傳 distance (cosine = 1 - distance)
        filtered_results = []
        for r in results:
            similarity = 1.0 - r.get('distance', 1.0)
            if similarity >= tau_d:
                filtered_results.append(r)
        
        # 2. 知識圖譜強化
        graph_results = []
        rel_texts = []
        
        if use_graph:
            logger.info("Using SA-RAG Graph-Enhanced retrieval...")
            from src.services.llm_service import llm_service
            
            # 從查詢中提取種子實體
            # extraction = llm_service.extract_entities(f"Identify entities in query: {query}")
            extraction = graph_rag_service.extract_entities(f"Identify entities in query: {query}")
            seed_entities = [e['name'] for e in extraction.get('entities', []) if e.get('name')]
            
            if seed_entities:
                # 執行擴散激活 (使用論文建議的 threshold tau_a)
                activated_chunk_ids = graph_rag_service.spreading_activation(seed_entities, threshold=tau_a)
                
                if activated_chunk_ids:
                    # 從 ChromaDB 獲取這些 chunk
                    if self.collection:
                        try:
                            # 由於全文檢索可能已經包含，這裡補充不足的
                            target_cids = [cid for cid in activated_chunk_ids if not any(r['metadata'].get('chunk_id') == cid for r in filtered_results)]
                            if target_cids:
                                res = self.collection.get(where={"chunk_id": {"$in": target_cids[:5]}}, include=["documents", "metadatas"])
                                if res and res['documents']:
                                    for i, doc in enumerate(res['documents']):
                                        graph_results.append({
                                            "content": doc,
                                            "metadata": res['metadatas'][i]
                                        })
                        except Exception as e:
                            logger.error(f"Failed to fetch graph chunks: {e}")
                
                # 額外獲取關聯關係說明 (tau_r)
                # 這裡簡化為找出目前圖譜中權重足夠的邊
                for u, v, d in graph_rag_service.graph.edges(data=True):
                    if d.get('weight', 0) >= tau_r and d.get('relation'):
                        rel_texts.append(f"關聯: {u} --({d['relation']})--> {v}")
            
        # 3. 組合最終上下文
        context_parts = []
        
        # 向量檢索段落
        for i, r in enumerate(filtered_results[:n_results], 1):
            sim = 1.0 - r.get('distance', 1.0)
            context_parts.append(f"[向量段落 {i}] (相似度: {sim:.3f})\n{r['content']}")
        
        # 圖譜強化段落
        for i, r in enumerate(graph_results, 1):
            context_parts.append(f"[圖譜強化段落 {i}]\n{r['content']}")
            
        # 關係條列
        if rel_texts:
            context_parts.append("[已知實體關聯]\n" + "\n".join(rel_texts[:5]))
        
        return "\n\n".join(context_parts)

    def create_index_from_file(self, file_path: str, metadata: Dict = None, llm_model_name: str = None):
        """
        Helper to read content AND index it.
        
        Args:
            file_path: 文件路徑
            metadata: 額外的元數據
            llm_model_name: 指定 LLM 模型名稱
        """
        try:
            from src.services import llm_service
            service = llm_service.LLMService()
            content = ""
            
            ext = os.path.splitext(file_path)[1].lower()
            
            # 準備元數據
            file_metadata = {
                "file_type": ext,
                "file_name": os.path.basename(file_path)
            }
            if metadata:
                file_metadata.update(metadata)
            
            # 提取文本
            logger.info(f"Extracting text from {file_path} (type: {ext})")
            
            if ext == '.pdf':
                content = service.extract_text_from_pdf(file_path)
            elif ext in ['.docx', '.doc']:
                content = service.extract_text_from_word(file_path)
            elif ext == '.txt':
                with open(file_path, 'r', encoding='utf-8') as f:
                    content = f.read()
            else:
                logger.error(f"Unsupported file type: {ext}")
                return False
            
            # 驗證內容
            if not content or len(content.strip()) < 10:
                logger.error(f"Extracted content is empty or too short (length: {len(content) if content else 0})")
                return False
            
            logger.info(f"Extracted {len(content)} characters from {file_path}")
            
            # 索引文件
            res = self.index_document(file_path, content, file_metadata, llm_model_name=llm_model_name)
            
            if res.get('success'):
                logger.info(f"Successfully indexed {res.get('chunks_count', 0)} chunks")
            else:
                logger.error(f"Indexing failed: {res.get('error', 'Unknown error')}")
            
            return res.get('success', False)
            
        except Exception as e:
            logger.error(f"Error in create_index_from_file: {e}", exc_info=True)
            return False

    def query(self, query_text: str, llm_provider: str, model_name: str, local_url: str, use_rerank: bool = True):
        """
        Complete RAG query flow.
        
        Args:
            query_text: 查詢文本
            llm_provider: LLM 提供者
            model_name: 模型名稱
            local_url: 本地 LLM URL
            use_rerank: 是否使用 re-ranking
        """
        context = self.get_context_for_query(query_text, n_results=3, use_rerank=use_rerank)
        
        if not context:
            return "無法在文件中找到相關資訊。"
            
        from src.services import llm_service
        ls = llm_service.LLMService()
        return ls.rag_answer(query_text, context, provider=llm_provider, model_name=model_name, local_url=local_url)

# Singleton
rag_service = RAGService()
