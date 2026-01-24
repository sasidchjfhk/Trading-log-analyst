from pydantic_settings import BaseSettings
 
 
class Settings(BaseSettings):
    database_url: str = "sqlite:///data/trading_logs.db"
    qdrant_url: str | None = None
    qdrant_path: str | None = "./qdrant_data"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "trading_logs"
    openai_api_key: str | None = None
    openrouter_api_key: str | None = None
    openai_embedding_model: str = "mixedbread-ai/mxbai-embed-large-v1"
    openai_chat_model: str = "xiaomi/mimo-v2-flash:free"
    embedding_dim: int = 1024
    top_k: int = 10
    cors_origins: str = "*"
 
    class Config:
        env_file = ".env"
        extra = "ignore"


settings = Settings()
