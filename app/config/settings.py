from pydantic import Field, field_validator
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

    mcp_audit_report_secret: str = Field(default="", repr=False)

    # MCP rate limiting
    mcp_rate_limit: int = Field(
        default=60,
        gt=0,
        le=10000,
    )

    mcp_rate_limit_window: int = Field(
        default=60,
        gt=0,
        le=86400,
    )

        # MCP tool-specific rate limits (requests per window)
    mcp_default_tool_rate_limit: int = Field(
        default=60,
        gt=0,
        le=10000,
    )

    mcp_doctor_search_rate_limit: int = Field(
        default=30,
        gt=0,
        le=10000,
    )

    mcp_availability_rate_limit: int = Field(
        default=30,
        gt=0,
        le=10000,
    )

    mcp_booking_rate_limit: int = Field(
        default=5,
        gt=0,
        le=10000,
    )

    mcp_status_rate_limit: int = Field(
        default=10,
        gt=0,
        le=10000,
    )

    mcp_redis_url: str = Field(
        default="redis://127.0.0.1:6379/0",
        min_length=1,
        repr=False,
    )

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

    @field_validator("mcp_redis_url")
    @classmethod
    def validate_redis_url(cls, value: str) -> str:
        value = value.strip()

        if not value.startswith(("redis://", "rediss://")):
            raise ValueError(
                "MCP Redis URL must use redis:// or rediss://."
            )

        return value


settings = Settings()