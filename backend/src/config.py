"""
Configuration Management
Type-safe configuration using Pydantic Settings
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Literal
from functools import lru_cache
from pathlib import Path

# Get project root directory
BASE_DIR = Path(__file__).resolve().parent.parent

class Settings(BaseSettings):
    """Application Settings"""
    
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"  # Ignore extra fields in .env
    )
    
    # LLM Configuration
    groq_api_key: str
    openai_api_key: str
    primary_model: str = "llama-3.3-70b-versatile"
    fast_model: str = "llama-3.1-8b-instant"
    embedding_model: str = "text-embedding-3-small"
    
    # Research Tools
    tavily_api_key: str
    
    # Vector Database
    vector_db: Literal["faiss", "chromadb", "pinecone"] = "faiss"
    pinecone_api_key: str | None = None
    pinecone_environment: str | None = None
    
    # Application Settings
    environment: Literal["development", "production"] = "development"
    debug: bool = True
    log_level: str = "INFO"
    
    # Database Configuration
    database_url: str = "sqlite:///./data/sessions.db"  # Fallback
    
    # Supabase Configuration
    supabase_url: str | None = None
    supabase_key: str | None = None

    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    
    # CORS Settings
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"
    
    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",")]
    
    # Redis
    redis_url: str = "redis://localhost:6379/0"
    
    # Document Settings
    max_document_pages: int = 100
    min_document_pages: int = 25
    default_pages: int = 30
    
    # RAG Settings
    chunk_size: int = 1000
    chunk_overlap: int = 200
    top_k_retrieval: int = 10
    
    # Monitoring
    mlflow_tracking_uri: str = "http://localhost:5000"
    enable_metrics: bool = True
    
    # Rate Limiting
    groq_rpm: int = 30
    tavily_rpm: int = 10
    
    # Paths
    vector_store_path: str = "./data/vector_store"
    export_path: str = "./data/exports"
    logs_path: str = "./logs"


@lru_cache()
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()


# Convenience access
settings = get_settings()
print(f"Config loaded. ENV: {settings.environment}, Groq Key Length: {len(settings.groq_api_key) if settings.groq_api_key else 0}")
