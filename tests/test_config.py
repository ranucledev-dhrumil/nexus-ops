"""Tests for core configuration and LiteLLM proxy configuration."""

from pathlib import Path

import yaml

from core.config import Settings, get_settings

REPO_ROOT = Path(__file__).resolve().parent.parent


def test_settings_defaults(monkeypatch) -> None:
    """Settings loads defaults cleanly without requiring .env or live API keys."""
    for var in (
        "DATABASE_URL",
        "LITELLM_BASE_URL",
        "LITELLM_API_KEY",
        "LLM_PROVIDER_API_KEY",
        "FAST_MODEL",
        "REASONING_MODEL",
        "EMBEDDING_MODEL",
        "LANGFUSE_PUBLIC_KEY",
        "LANGFUSE_SECRET_KEY",
        "LANGFUSE_HOST",
    ):
        monkeypatch.delenv(var, raising=False)

    settings = Settings(_env_file=None)

    assert settings.database_url == "postgresql+psycopg://nexusops:nexusops@localhost:5432/nexusops"
    assert settings.litellm_base_url == "http://localhost:4000"
    assert settings.litellm_api_key == "sk-nexusops-local"
    assert settings.llm_provider_api_key is None
    assert settings.fast_model == "nexus-fast"
    assert settings.reasoning_model == "nexus-reasoning"
    assert settings.embedding_model == "nexus-embed"
    assert settings.langfuse_public_key is None
    assert settings.langfuse_secret_key is None
    assert settings.langfuse_host == "http://localhost:3000"


def test_settings_env_overrides(monkeypatch) -> None:
    """Environment variable overrides take precedence over defaults."""
    monkeypatch.setenv("DATABASE_URL", "postgresql+psycopg://custom:pass@db:5432/customdb")
    monkeypatch.setenv("FAST_MODEL", "custom-fast")
    get_settings.cache_clear()

    try:
        settings = get_settings()
        assert settings.database_url == "postgresql+psycopg://custom:pass@db:5432/customdb"
        assert settings.fast_model == "custom-fast"
    finally:
        get_settings.cache_clear()


def test_litellm_config_valid_yaml() -> None:
    """infra/litellm_config.yaml parses cleanly and defines required models and fallbacks."""
    config_path = REPO_ROOT / "infra" / "litellm_config.yaml"
    data = yaml.safe_load(config_path.read_text(encoding="utf-8"))

    model_names = {entry["model_name"] for entry in data["model_list"]}
    assert {"nexus-fast", "nexus-reasoning", "nexus-embed"} <= model_names

    for entry in data["model_list"]:
        assert entry["litellm_params"]["api_key"] == "os.environ/LLM_PROVIDER_API_KEY"

    router = data["router_settings"]
    assert router["fallbacks"] == [{"nexus-reasoning": ["nexus-fast"]}]
    assert router["num_retries"] == 2
    assert router["timeout"] == 30
    assert data["general_settings"]["master_key"] == "os.environ/LITELLM_MASTER_KEY"
