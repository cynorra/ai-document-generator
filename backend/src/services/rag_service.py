"""
RAG Service
Retrieval-Augmented Generation with FAISS or Chroma vector store
"""
from typing import List, Dict, Optional, Tuple, Type
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.documents import Document
from langchain_core.vectorstores import VectorStore
from loguru import logger
from config import settings
from services.llm_service import get_llm_service
import os
import pickle
import shutil
import asyncio

# Vector Store Imports
try:
    from langchain_community.vectorstores import FAISS
    FAISS_AVAILABLE = True
except ImportError:
    FAISS = None
    FAISS_AVAILABLE = False

try:
    from langchain_community.vectorstores import Chroma
    CHROMA_AVAILABLE = True
except ImportError:
    Chroma = None
    CHROMA_AVAILABLE = False


class RAGService:
    """
    Manages vector store and retrieval for RAG
    """
    
    def __init__(self):
        self.llm_service = get_llm_service()
        self.vector_store: Optional[VectorStore] = None
        self.documents: List[Document] = []
        
        # Determine vector DB type
        self.db_type = settings.vector_db.lower()
        if self.db_type == "faiss" and not FAISS_AVAILABLE:
            logger.warning("FAISS not available, falling back to Chroma")
            self.db_type = "chromadb"
        
        if self.db_type == "chromadb" and not CHROMA_AVAILABLE:
            logger.error("ChromaDB requested but not available!")
            # Fatal error potentially, but let's try to proceed
        
        logger.info(f"Using Vector DB: {self.db_type}")

        # Text splitter for chunking
        self.text_splitter = RecursiveCharacterTextSplitter(
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""]
        )
        
        self.store_path = settings.vector_store_path
        os.makedirs(self.store_path, exist_ok=True)
        
        # Initialize if persistent (Chroma loads automatically)
        if self.db_type == "chromadb" and CHROMA_AVAILABLE:
            try:
                self.vector_store = Chroma(
                    persist_directory=os.path.join(self.store_path, "chroma_db"),
                    embedding_function=self.llm_service.embeddings
                )
                logger.info("ChromaDB initialized")
            except Exception as e:
                logger.error(f"Failed to init ChromaDB: {e}")

    async def add_documents(
        self,
        texts: List[str],
        metadatas: Optional[List[Dict]] = None
    ) -> int:
        """Add documents to vector store"""
        if not texts:
            return 0
        
        logger.info(f"Adding {len(texts)} documents to vector store")
        
        # Create Document objects
        docs = []
        for i, text in enumerate(texts):
            metadata = metadatas[i] if metadatas and i < len(metadatas) else {}
            # Update metadata to ensure plain types for Chroma
            clean_meta = {k: str(v) if not isinstance(v, (str, int, float, bool)) else v for k, v in metadata.items()}
            docs.append(Document(page_content=text, metadata=clean_meta))
        
        # Chunk documents
        chunks = self.text_splitter.split_documents(docs)
        logger.info(f"Split into {len(chunks)} chunks")
        
        try:
            if self.db_type == "chromadb" and CHROMA_AVAILABLE:
                if self.vector_store is None:
                     self.vector_store = Chroma(
                        persist_directory=os.path.join(self.store_path, "chroma_db"),
                        embedding_function=self.llm_service.embeddings
                    )
                await self.vector_store.aadd_documents(chunks)
                
            elif self.db_type == "faiss" and FAISS_AVAILABLE:
                if self.vector_store is None:
                    # Create new FAISS store
                    self.vector_store = await FAISS.afrom_documents(
                        chunks,
                        self.llm_service.embeddings
                    )
                else:
                    await self.vector_store.aadd_documents(chunks)
            
            self.documents.extend(chunks)
            logger.success(f"Added {len(chunks)} chunks to vector store")
            return len(chunks)
            
        except Exception as e:
            logger.error(f"Failed to add documents to vector store: {e}")
            raise
    
    async def add_research_results(
        self,
        research_results: List[Dict]
    ) -> int:
        """Add Tavily research results to vector store"""
        texts = []
        metadatas = []
        
        for result in research_results:
            content = result.get("raw_content") or result.get("content", "")
            if not content:
                continue
            
            texts.append(content)
            metadatas.append({
                "title": result.get("title", ""),
                "url": result.get("url", ""),
                "score": float(result.get("score", 0.0)),
                "source_type": "tavily"
            })
        
        return await self.add_documents(texts, metadatas)
    
    async def retrieve(
        self,
        query: str,
        top_k: Optional[int] = None,
        filter_metadata: Optional[Dict] = None
    ) -> List[Document]:
        """Retrieve relevant documents"""
        if self.vector_store is None:
            return []
        
        k = top_k or settings.top_k_retrieval
        try:
            return await self.vector_store.asimilarity_search(
                query,
                k=k,
                filter=filter_metadata
            )
        except Exception as e:
            logger.error(f"Retrieval failed: {e}")
            return []
    
    async def retrieve_with_scores(
        self,
        query: str,
        top_k: Optional[int] = None
    ) -> List[Tuple[Document, float]]:
        """Retrieve documents with relevance scores"""
        if self.vector_store is None:
            return []
        
        k = top_k or settings.top_k_retrieval
        try:
            return await self.vector_store.asimilarity_search_with_score(query, k=k)
        except Exception as e:
            logger.error(f"Retrieval with scores failed: {e}")
            return []
    
    async def get_context_for_query(
        self,
        query: str,
        top_k: int = 5,
        include_sources: bool = True
    ) -> Dict[str, any]:
        """Get formatted context for LLM"""
        docs_and_scores = await self.retrieve_with_scores(query, top_k)
        
        if not docs_and_scores:
            logger.warning(f"No documents retrieved for query: {query}")
            return {"context": "", "sources": []}
        
        logger.info(f"Retrieved {len(docs_and_scores)} documents for context")
        
        context_parts = []
        sources = []
        
        for i, (doc, score) in enumerate(docs_and_scores, 1):
            title = doc.metadata.get("title", "Unknown Source")
            url = doc.metadata.get("url", "#")
            
            # Format: [1] Title: ... Content: ...
            context_parts.append(f"[{i}] Title: {title}\nURL: {url}\nContent: {doc.page_content}\n")
            
            if include_sources:
                 sources.append({
                    "number": i,
                    "title": title,
                    "url": url,
                    "relevance": float(score)
                })
        
        return {
            "context": "\n".join(context_parts),
            "sources": sources,
            "total_retrieved": len(docs_and_scores)
        }
    
    def save_vector_store(self, name: str = "default") -> bool:
        """Save vector store to disk"""
        if self.vector_store is None:
            return False
        
        try:
            if self.db_type == "chromadb":
                 # Chroma auto-saves, but we can verify persist
                 # In newer langchain, it might happen on destruct or update
                 return True
            
            elif self.db_type == "faiss":
                path = os.path.join(self.store_path, name)
                self.vector_store.save_local(path)
                
                # Save documents separately
                docs_path = os.path.join(self.store_path, f"{name}_docs.pkl")
                with open(docs_path, "wb") as f:
                    pickle.dump(self.documents, f)
                return True
                
        except Exception as e:
            logger.error(f"Failed to save vector store: {e}")
            return False
        return False
    
    def load_vector_store(self, name: str = "default") -> bool:
        """Load vector store from disk"""
        try:
            if self.db_type == "chromadb":
                 # Chroma loads in __init__
                 if self.vector_store is None and CHROMA_AVAILABLE:
                      self.vector_store = Chroma(
                        persist_directory=os.path.join(self.store_path, "chroma_db"),
                        embedding_function=self.llm_service.embeddings
                    )
                 return True
            
            elif self.db_type == "faiss" and FAISS_AVAILABLE:
                path = os.path.join(self.store_path, name)
                self.vector_store = FAISS.load_local(
                    path,
                    self.llm_service.embeddings,
                    allow_dangerous_deserialization=True
                )
                
                # Load documents
                docs_path = os.path.join(self.store_path, f"{name}_docs.pkl")
                if os.path.exists(docs_path):
                    with open(docs_path, "rb") as f:
                        self.documents = pickle.load(f)
                return True
                
        except Exception as e:
            logger.error(f"Failed to load vector store: {e}")
            return False
        return False
    
    def clear_vector_store(self):
        """Clear the vector store"""
        self.vector_store = None
        self.documents = []
        
        try:
            if self.db_type == "chromadb":
                # Delete files
                db_path = os.path.join(self.store_path, "chroma_db")
                if os.path.exists(db_path):
                    shutil.rmtree(db_path)
        except Exception as e:
            logger.error(f"Failed to clear store: {e}")

    def get_stats(self) -> Dict:
        """Get vector store statistics"""
        return {
            "type": self.db_type,
            "total_documents": len(self.documents),
            "is_initialized": self.vector_store is not None,
            "chunk_size": settings.chunk_size,
        }

# Singleton instance
_rag_service: Optional[RAGService] = None

def get_rag_service() -> RAGService:
    global _rag_service
    if _rag_service is None:
        _rag_service = RAGService()
    return _rag_service
