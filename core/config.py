"""Application configuration for NexusOps."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings loaded from environment variables or an optional .env file."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://nexusops:nexusops@localhost:5432/nexusops"
    litellm_base_url: str = "http://localhost:4000"
    litellm_api_key: str = "sk-nexusops-local"
    llm_provider_api_key: str | None = None
    fast_model: str = "nexus-fast"
    reasoning_model: str = "nexus-reasoning"
    embedding_model: str = "nexus-embed"
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str = "http://localhost:3000"
    jwt_secret: str = "nexusops-dev-jwt-secret-change-in-prod"
    jwt_algorithm: str = "HS256"
    override_alert_threshold: float = 0.25
    enable_dev_auth: bool = True
    oidc_jwks_url: str | None = None
    oidc_issuer: str | None = None
    oidc_audience: str | None = None
    nexusops_auto_bootstrap: bool = False
    rag_keyword_fallback_on_embed_error: bool = True


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
