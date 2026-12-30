from pathlib import Path

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Farmer Assistant API"
    app_env: str = "development"
    app_debug: bool = True
    api_v1_prefix: str = "/api/v1"
    frontend_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    database_url: str = (
        "postgresql+asyncpg://farmer:farmer_dev_only@localhost:5432/farmer_assistant"
    )
    database_pool_size: int = 5
    database_max_overflow: int = 10
    jwt_secret_key: SecretStr = SecretStr("dev-only-secret-change-before-deploy-please")
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    refresh_cookie_name: str = "farmer_refresh"
    memory_storage_dir: Path = Path("data/memory")
    openai_api_key: SecretStr | None = None
    openai_chat_model: str = "gpt-6.3-astra"
    openai_live_model: str = "gpt-live-1.2"
    memory_review_model: str = "gpt-6.3-astra"
    tavily_api_key: SecretStr | None = None
    tavily_search_country: str | None = None
    web_search_timeout_seconds: float = 25.0
    document_storage_dir: Path = Path("data/uploads")
    embedding_model: str = "text-embedding-3-small"
    max_document_upload_bytes: int = 15_000_000
    document_worker_poll_seconds: float = 2.0
    vision_api_url: str = "http://127.0.0.1:8101"
    vision_service_token: SecretStr = SecretStr("local-dev-vision-token-change-before-deploy")
    vision_service_timeout_seconds: float = 180.0
    max_leaf_image_bytes: int = 10_000_000

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.app_env.lower() == "production":
            secret = self.jwt_secret_key.get_secret_value()
            if secret.startswith("dev-only-") or len(secret) < 32:
                raise ValueError("Set a unique JWT_SECRET_KEY of at least 32 characters in production")
            vision_secret = self.vision_service_token.get_secret_value()
            if vision_secret.startswith("local-dev-") or len(vision_secret) < 32:
                raise ValueError("Set a unique VISION_SERVICE_TOKEN of at least 32 characters in production")
        return self

    @property
    def allowed_frontend_origins(self) -> list[str]:
        return [origin.strip().rstrip("/") for origin in self.frontend_origins.split(",") if origin.strip()]


settings = Settings()
