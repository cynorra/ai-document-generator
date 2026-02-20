"""
LLM Service
Tüm LLM çağrılarını merkezi olarak yönetir. Retry, fallback ve streaming sağlar.
"""
from typing import Optional, List, Dict, AsyncGenerator
from langchain_groq import ChatGroq
from langchain_openai import ChatOpenAI, OpenAIEmbeddings
from langchain_core.messages import HumanMessage, SystemMessage, AIMessage
from langchain_core.prompts import ChatPromptTemplate
import asyncio
from loguru import logger
from config import settings


from langchain_huggingface import HuggingFaceEmbeddings

class LLMService:
    """
    LLM Servisi
    Tüm LLM çağrılarını merkezi olarak yönetir. Retry, fallback ve streaming sağlar.
    """
    
    def __init__(self):
        # Ana: Groq (Fast & Free)
        self.primary_llm = ChatGroq(
            groq_api_key=settings.groq_api_key,
            model_name=settings.primary_model,
            temperature=0.7,
            max_tokens=4096,
        )
        
        # kucuk gorevler icin hizli model
        self.fast_llm = ChatGroq(
            groq_api_key=settings.groq_api_key,
            model_name=settings.fast_model,
            temperature=0.5,
            max_tokens=2048,
        )
        
        # Yedek: OpenAI (Sadece anahtar varsa, OPENAI dahil ettiysem)
        self.fallback_llm = None
        if settings.openai_api_key and "your_key" not in settings.openai_api_key and "your_openai" not in settings.openai_api_key:
            try:
                self.fallback_llm = ChatOpenAI(
                    openai_api_key=settings.openai_api_key,
                    model="gpt-4o-mini",
                    temperature=0.7,
                )
            except Exception as e:
                logger.warning(f"Failed to initialize OpenAI fallback: {e}")

        # Embeddings - MetinleriVektorlere Cevirmek icin
        # OPEN AI varsa embedding için yoksa hugging face ile yapiyorum
        if settings.openai_api_key and "your_key" not in settings.openai_api_key and "your_openai" not in settings.openai_api_key:
            try:
                self.embeddings = OpenAIEmbeddings(
                    openai_api_key=settings.openai_api_key,
                    model=settings.embedding_model
                )
                logger.info("Using OpenAI Embeddings")
            except Exception:
                logger.warning("OpenAI Embeddings failed, falling back to HuggingFace")
                self.embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        else:
            logger.info("OpenAI key not found, using HuggingFace Embeddings")
            self.embeddings = HuggingFaceEmbeddings(model_name="all-MiniLM-L6-v2")
        
        self.retry_attempts = 3
        self.retry_delay = 2
    
    async def chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        use_fast_model: bool = False,
        temperature: float = 0.7,
        max_tokens: int = 4096
    ) -> str:
        """
        Chat with LLM with retry and fallback
        
        Args:
            messages: List of message dicts with 'role' and 'content'
            system_prompt: Optional system prompt
            use_fast_model: Use fast model for quick tasks
            temperature: Sampling temperature
            max_tokens: Max tokens to generate
            
        Returns:
            LLM response text
        """
        # model secimi
        llm = self.fast_llm if use_fast_model else self.primary_llm
        llm.temperature = temperature
        llm.max_tokens = max_tokens
        
        # Build message chain
        msg_chain = []
        if system_prompt:
            msg_chain.append(SystemMessage(content=system_prompt))
        
        for msg in messages:
            if msg["role"] == "user":
                msg_chain.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                msg_chain.append(AIMessage(content=msg["content"]))
        
        # Try with retry
        for attempt in range(self.retry_attempts):
            try:
                logger.info(f"LLM call attempt {attempt + 1}/{self.retry_attempts}")
                response = await llm.ainvoke(msg_chain)
                logger.success("LLM call successful")
                return response.content
                
            except Exception as e:
                logger.warning(f"LLM call failed (attempt {attempt + 1}): {e}")
                
                if attempt < self.retry_attempts - 1:
                    await asyncio.sleep(self.retry_delay)
                else:
                    # Final attempt with fallback
                    if self.fallback_llm:
                        logger.info("Using fallback LLM (OpenAI)")
                        try:
                            response = await self.fallback_llm.ainvoke(msg_chain)
                            return response.content
                        except Exception as fallback_error:
                            logger.error(f"Fallback LLM also failed: {fallback_error}")
                            raise
                    else:
                        logger.error("No fallback LLM available")
                        raise
    
    async def chat_stream(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        use_fast_model: bool = False
    ) -> AsyncGenerator[str, None]:
        """
        Stream chat response
        
        Yields:
            Chunks of text as they're generated
        """
        llm = self.fast_llm if use_fast_model else self.primary_llm
        
        # Mesaj zinciri
        msg_chain = []
        if system_prompt:
            msg_chain.append(SystemMessage(content=system_prompt))
        
        for msg in messages:
            if msg["role"] == "user":
                msg_chain.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "assistant":
                msg_chain.append(AIMessage(content=msg["content"]))
        
        try:
            async for chunk in llm.astream(msg_chain):
                if hasattr(chunk, 'content'): # chunk icinde content var mi diye bakiyorum
                    yield chunk.content # chunk icindeki contenti yolluyorum, Websocket uzerinden gercek zamanli akis sagliyor
        except Exception as e:
            logger.error(f"Streaming failed: {e}")
            yield f"[Error: {str(e)}]"
    
    async def generate_with_template(
        self,
        template: str,
        variables: Dict[str, str],
        use_fast_model: bool = False
    ) -> str:
        """
        Generate using a prompt template
        
        Args:
            template: Prompt template with {variables}
            variables: Dict of variable values
            use_fast_model: Use fast model
            
        Returns:
            Generated text
        """
        prompt = ChatPromptTemplate.from_template(template)
        llm = self.fast_llm if use_fast_model else self.primary_llm
        
        chain = prompt | llm
        
        try:
            response = await chain.ainvoke(variables)
            return response.content
        except Exception as e:
            logger.error(f"Template generation failed: {e}")
            raise
    
    async def embed_text(self, text: str) -> List[float]:
        """
        Generate embeddings for text
        
        Args:
            text: Text to embed
            
        Returns:
            Embedding vector
        """
        try:
            embedding = await self.embeddings.aembed_query(text)
            return embedding
        except Exception as e:
            logger.error(f"Embedding failed: {e}")
            raise
    
    async def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for multiple documents
        
        Args:
            texts: List of texts to embed
            
        Returns:
            List of embedding vectors
        """
        try:
            embeddings = await self.embeddings.aembed_documents(texts)
            return embeddings
        except Exception as e:
            logger.error(f"Batch embedding failed: {e}")
            raise
    
    def count_tokens(self, text: str) -> int:
        """
        Estimate token count (simple approximation)
        
        Args:
            text: Text to count
            
        Returns:
            Approximate token count
        """
        # 1 token ≈ 4 characters
        return len(text) // 4

_llm_service: Optional[LLMService] = None

def get_llm_service() -> LLMService:
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service
