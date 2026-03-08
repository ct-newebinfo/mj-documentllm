"""
RAG MCP Server
Exposes RAG capabilities via Model Context Protocol.
"""

from mcp.server.fastmcp import FastMCP
from src.services.rag_service import rag_service
from src.utils import logging
import json
import os

# Initialize FastMCP Server
mcp = FastMCP("RAG Intelligence Server")
logger = logging.logger

@mcp.tool()
def list_documents() -> str:
    """
    List all indexed documents in the knowledge base.
    Returns: A JSON string containing document details (collection_name, file_name, etc.).
    """
    try:
        docs = rag_service.list_indexed_documents()
        return json.dumps(docs, ensure_ascii=False, indent=2)
    except Exception as e:
        return f"Error listing documents: {str(e)}"

@mcp.tool()
def query_knowledge_base(query: str, collection_name: str = None, use_graph: bool = True) -> str:
    """
    Query the RAG knowledge base. 
    Supports advanced Graph RAG if a specific document (collection_name) is targeted.
    
    Args:
        query: The question or search topic.
        collection_name: Specific collection/document to focus on. 
                         If provided, enables deep Graph RAG analysis.
                         If None, performs a broader vector search across all documents.
        use_graph: Whether to use Knowledge Graph for retrieval (only applies when collection_name is set).
    """
    try:
        # 1. Broad Search (All Docs)
        if not collection_name:
            docs = rag_service.list_indexed_documents()
            if not docs:
                return "No documents found in knowledge base."
            
            all_collections = [d['collection_name'] for d in docs]
            results = rag_service.search_across_collections(
                collection_names=all_collections,
                query=query,
                n_results=5,
                use_rerank=True
            )
            
            if not results:
                return "No matching information found."

            formatted = [f"Source: {r.get('source_file', 'Unknown')}\nContent: {r.get('content', '')}" for r in results]
            return "\n---\n".join(formatted)

        # 2. Deep Graph RAG Search (Single Doc)
        else:
            # Switch context
            if not rag_service.switch_to_document(collection_name):
                return f"Error: Could not switch to document collection '{collection_name}'."
            
            # Use advanced context retrieval with Graph
            context = rag_service.get_context_for_query(
                query=query,
                n_results=5,
                use_rerank=True,
                use_graph=use_graph
            )
            
            return context if context else "No context found."

    except Exception as e:
        return f"Error querying knowledge base: {str(e)}"

@mcp.tool()
def read_document(collection_name: str) -> str:
    """
    Read the content of a specific document.
    
    Args:
        collection_name: The collection name (ID) of the document.
    """
    try:
        if not rag_service.switch_to_document(collection_name):
            return f"Error: Document '{collection_name}' not found."
            
        # Fetch all chunks
        # We access the internal collection wrapper from rag_service
        res = rag_service.collection.get() # gets all IDs and docs
        
        if not res or not res['documents']:
            return "Document is empty."
            
        # Sort by ID to ensure order (chunk_0, chunk_1...)
        ids = res['ids']
        docs = res['documents']
        
        # Sort key logic: split 'chunk_X' -> int(X)
        combined = sorted(zip(ids, docs), key=lambda x: int(x[0].split('_')[-1]) if '_' in x[0] else 0)
        full_text = "\n\n".join([doc for _, doc in combined])
        
        return full_text[:30000] + ("\n... (truncated)" if len(full_text) > 30000 else "")

    except Exception as e:
        return f"Error reading document: {str(e)}"

@mcp.tool()
def delete_document(collection_name: str) -> str:
    """
    Delete a document from the knowledge base.
    
    Args:
        collection_name: The collection name (ID) of the document to delete.
    """
    try:
        if rag_service.delete_document_index(collection_name):
            return f"Successfully deleted document '{collection_name}'."
        else:
            return f"Failed to delete document '{collection_name}'."
    except Exception as e:
        return f"Error deleting document: {str(e)}"

@mcp.tool()
def index_document(file_path: str) -> str:
    """
    Index a local document file into the RAG system.
    
    Args:
        file_path: Absolute path to the file to index (PDF, TXT, DOCX).
    """
    try:
        if not os.path.exists(file_path):
             return f"Error: File not found at {file_path}"
             
        success = rag_service.create_index_from_file(file_path, metadata={"indexed_via": "mcp"})
        if success:
            return f"Successfully indexed file: {file_path}"
        else:
            return f"Failed to index file: {file_path}. Check server logs for details."
    except Exception as e:
        return f"Error indexing file: {str(e)}"

if __name__ == "__main__":
    # Run via stdio by default
    mcp.run(transport='stdio')
