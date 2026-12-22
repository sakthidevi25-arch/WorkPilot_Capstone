from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
DEFAULT_DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    """Application configuration sourced from environment variables / .env."""

    app_name: str = "WorkPilot AI"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"

    # Chat provider selection. Model names come from the environment so no
    # provider-specific model is baked into the application code.
    llm_provider: str = "gemini"
    llm_fallback_enabled: bool = True

    groq_api_key: SecretStr | None = None
    groq_model: str = ""
    groq_simple_model: str = ""
    groq_base_url: str = "https://api.groq.com/openai/v1"

    openrouter_api_key: SecretStr | None = None
    openrouter_model: str = ""
    openrouter_simple_model: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    gemini_api_key: SecretStr | None = None
    gemini_model: str = ""
    gemini_simple_model: str = ""
    # Legacy Gemini model fields kept so existing .env files keep working.
    llm_model: str = ""
    llm_fallback_models: str = ""

    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    llm_mode: Literal["auto", "live", "mock"] = "auto"
    llm_temperature: float = 0.2
    llm_max_output_tokens: int = 4096
    llm_timeout_seconds: int = 30
    llm_max_retries: int = 2
    llm_cache_enabled: bool = True
    llm_cache_ttl_seconds: int = 900
    llm_cache_max_entries: int = 256

    # LangSmith tracing is opt-in. Keys are never returned by health endpoints.
    langchain_tracing_v2: bool = False
    langchain_api_key: SecretStr | None = None
    langchain_project: str = "workpilot-ai"
    langchain_endpoint: str = "https://api.smith.langchain.com"

    database_url: str = f"sqlite:///{(DEFAULT_DATA_DIR / 'workpilot.db').as_posix()}"
    chroma_dir: Path = DEFAULT_DATA_DIR / "chroma"
    documents_dir: Path = DEFAULT_DATA_DIR / "documents"
    chat_attachments_dir: Path = DEFAULT_DATA_DIR / "chat_attachments"
    chat_attachment_retention_hours: int = 24
    converter_dir: Path = DEFAULT_DATA_DIR / "conversions"
    converter_retention_hours: int = 24
    converter_max_output_mb: int = 50

    incidents_dir: Path = ROOT_DIR / "data" / "incidents"
    incident_seed_filename: str = "WorkPilot_Dummy_Production_Incidents.xlsx"

    sql_assistant_dir: Path = BACKEND_DIR / "database" / "sql_assistant"
    sql_assistant_max_rows: int = 500
    sql_assistant_timeout_seconds: int = 5
    sql_assistant_history_limit: int = 100

    coding_agent_dir: Path = BACKEND_DIR / "database" / "coding_agent"
    coding_agent_history_limit: int = 100

    servicenow_mode: Literal["mock", "live"] = "mock"
    servicenow_instance_url: str = ""
    servicenow_auth_mode: Literal["oauth", "basic"] = "oauth"
    servicenow_client_id: SecretStr | None = None
    servicenow_client_secret: SecretStr | None = None
    servicenow_username: SecretStr | None = None
    servicenow_password: SecretStr | None = None
    servicenow_timeout_seconds: int = 30

    # Keep local origins available for development and include the deployed
    # frontend as a safe fallback if a Render environment variable is stale.
    # CORS_ORIGINS in Render remains the authoritative override.
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "https://workpilot-frontend-93uy.onrender.com"
    )
    max_upload_mb: int = 20

    auth_header_name: str = "X-WorkPilot-User"
    default_admin_email: str = "admin@workpilot.local"
    default_member_email: str = "engineer@workpilot.local"
    default_project_slug: str = "workpilot-capstone"
    app_secret_key: SecretStr = SecretStr("workpilot-local-dev-secret-change-me")

    github_api_url: str = "https://api.github.com"
    github_timeout_seconds: int = 30
    github_max_file_mb: int = 5
    github_max_files: int = 500
    github_token: SecretStr | None = None
    github_owner: str | None = None
    github_repo: str | None = None
    github_branch: str = "main"
    github_root_path: str = ""

    model_config = SettingsConfigDict(
        env_file=(ROOT_DIR / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key.get_secret_value().strip())

    @property
    def has_openrouter_key(self) -> bool:
        return bool(
            self.openrouter_api_key and self.openrouter_api_key.get_secret_value().strip()
        )

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.get_secret_value().strip())

    @property
    def gemini_model_candidates(self) -> list[str]:
        models: list[str] = []
        for name in [
            self.gemini_model or self.llm_model,
            *self.llm_fallback_models.split(","),
        ]:
            name = name.strip()
            if name and name not in models:
                models.append(name)
        return models

    @property
    def llm_model_candidates(self) -> list[str]:
        """Legacy alias for the Gemini model list."""
        return self.gemini_model_candidates

    def provider_configured(self, name: str) -> bool:
        provider = (name or "").strip().lower()
        if provider == "groq":
            return bool(self.has_groq_key and self.groq_model.strip())
        if provider == "openrouter":
            return bool(self.has_openrouter_key and self.openrouter_model.strip())
        if provider == "gemini":
            return bool(self.has_gemini_key and self.gemini_model_candidates)
        return False

    @property
    def llm_provider_order(self) -> list[str]:
        """Primary provider first, followed by the remaining providers."""
        requested = (
            "gemini"
            if self.app_env.strip().lower() == "production"
            else (self.llm_provider or "gemini").strip().lower()
        )
        priority = ["groq", "openrouter", "gemini"]
        if requested in priority:
            order = [requested, *[name for name in priority if name != requested]]
        else:
            order = priority
        if not self.llm_fallback_enabled:
            order = order[:1]
        return order

    @property
    def configured_llm_providers(self) -> list[str]:
        return [name for name in self.llm_provider_order if self.provider_configured(name)]

    @property
    def has_any_llm_key(self) -> bool:
        return bool(self.configured_llm_providers)

    @property
    def has_langchain_key(self) -> bool:
        return bool(
            self.langchain_api_key
            and self.langchain_api_key.get_secret_value().strip()
        )

    @property
    def langsmith_enabled(self) -> bool:
        return self.langchain_tracing_v2 and self.has_langchain_key

    @property
    def is_mock(self) -> bool:
        """True when the app runs in clearly-labelled demo mode."""
        if self.llm_mode == "mock":
            return True
        if self.app_env.strip().lower() == "production":
            return False
        if self.llm_mode == "live":
            return False
        return not self.has_any_llm_key

    @property
    def effective_llm_mode(self) -> str:
        if self.llm_mode == "mock":
            return "mock"
        if self.llm_mode == "live" or self.app_env.strip().lower() == "production":
            return "live" if self.has_any_llm_key else "missing-key"
        return "live" if self.has_any_llm_key else "mock"

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def converter_max_output_bytes(self) -> int:
        return self.converter_max_output_mb * 1024 * 1024

    @property
    def github_max_file_bytes(self) -> int:
        return self.github_max_file_mb * 1024 * 1024

    @property
    def github_env_repo(self) -> str | None:
        owner = (self.github_owner or "").strip().strip("/")
        repo = (self.github_repo or "").strip().strip("/")
        if not owner or not repo:
            return None
        return f"{owner}/{repo}"

    @property
    def has_github_env_connection(self) -> bool:
        return bool(
            self.github_token
            and self.github_token.get_secret_value().strip()
            and self.github_env_repo
        )

    @property
    def incident_seed_path(self) -> Path:
        return Path(self.incidents_dir) / self.incident_seed_filename

    @property
    def has_servicenow_instance(self) -> bool:
        return bool((self.servicenow_instance_url or "").strip())

    @property
    def has_servicenow_user_credentials(self) -> bool:
        return bool(
            self.servicenow_username
            and self.servicenow_username.get_secret_value().strip()
            and self.servicenow_password
            and self.servicenow_password.get_secret_value().strip()
        )

    @property
    def has_servicenow_oauth_credentials(self) -> bool:
        return bool(
            self.has_servicenow_user_credentials
            and self.servicenow_client_id
            and self.servicenow_client_id.get_secret_value().strip()
            and self.servicenow_client_secret
            and self.servicenow_client_secret.get_secret_value().strip()
        )

    @property
    def servicenow_configured(self) -> bool:
        if not self.has_servicenow_instance:
            return False
        if self.servicenow_auth_mode == "oauth":
            return self.has_servicenow_oauth_credentials
        return self.has_servicenow_user_credentials

    @property
    def chat_attachment_retention_delta(self):
        from datetime import timedelta

        return timedelta(hours=self.chat_attachment_retention_hours)

    @property
    def embedding_backend(self) -> str:
        """Select semantic embeddings unless the app is explicitly in demo mode."""
        if self.is_mock:
            return "hash"
        return "gemini" if self.has_gemini_key else "unconfigured"

    @property
    def effective_embedding_dimensions(self) -> int:
        return 384 if self.embedding_backend == "hash" else self.embedding_dimensions

    @property
    def collection_name(self) -> str:
        """Chroma collection name is scoped to the embedding backend + dimension."""
        return f"project_docs_{self.embedding_backend}_{self.effective_embedding_dimensions}"

    @property
    def database_is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative SQLite paths against the backend directory."""
        if not self.database_is_sqlite:
            return self.database_url
        raw = self.database_url.replace("sqlite:///", "", 1)
        db_path = Path(raw)
        if not db_path.is_absolute():
            db_path = (BACKEND_DIR / raw).resolve()
        return f"sqlite:///{db_path.as_posix()}"

    def ensure_directories(self) -> None:
        DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        if self.database_is_sqlite:
            raw = self.resolved_database_url.replace("sqlite:///", "", 1)
            Path(raw).parent.mkdir(parents=True, exist_ok=True)
        Path(self.chroma_dir).mkdir(parents=True, exist_ok=True)
        Path(self.documents_dir).mkdir(parents=True, exist_ok=True)
        Path(self.chat_attachments_dir).mkdir(parents=True, exist_ok=True)
        Path(self.converter_dir).mkdir(parents=True, exist_ok=True)
        (Path(self.converter_dir) / "files").mkdir(parents=True, exist_ok=True)
        (Path(self.converter_dir) / "tmp").mkdir(parents=True, exist_ok=True)
        Path(self.incidents_dir).mkdir(parents=True, exist_ok=True)
        Path(self.sql_assistant_dir).mkdir(parents=True, exist_ok=True)
        (Path(self.sql_assistant_dir) / "scripts").mkdir(parents=True, exist_ok=True)
        (Path(self.sql_assistant_dir) / "backups").mkdir(parents=True, exist_ok=True)
        Path(self.coding_agent_dir).mkdir(parents=True, exist_ok=True)
        (Path(self.coding_agent_dir) / "workspaces").mkdir(parents=True, exist_ok=True)
        (Path(self.coding_agent_dir) / "pending").mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
