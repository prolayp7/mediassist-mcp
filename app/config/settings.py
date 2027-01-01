from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    # Application
    app_name: str = "MediAssist MCP Server"
    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8001

    # MediAssist API
    mediassist_api_base_url: str = "http://localhost:8080/api/v1"
    mediassist_jwt_issuer: str = "http://localhost:8080"
    mcp_request_timeout: float = 15.0

    # MCP authentication
    mcp_auth_enabled: bool = True

    mcp_introspection_secret: str = Field(
        default="",
        repr=False,
    )

    # MCP rate limiting
    mcp_rate_limit: int = 60
    mcp_rate_limit_window: int = 60
    mcp_redis_url: str = "redis://127.0.0.1:6379/0"

    # MCP transport
    mcp_transport: str = "streamable-http"
    mcp_path: str = "/mcp"

    # Audit
    audit_database_url: str = "sqlite:///./logs/mcp_audit.db"

    # Logging
    log_level: str = "INFO"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


settings = Settings()