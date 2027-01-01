from ipaddress import ip_address
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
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
    mcp_resource_server_url: str | None = None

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

    @field_validator("mediassist_api_base_url", "mediassist_jwt_issuer")
    @classmethod
    def validate_mediassist_url(cls, value: str) -> str:
        cls._validate_service_url(value, "MediAssist")
        return value

    @field_validator("mcp_resource_server_url")
    @classmethod
    def validate_mcp_resource_server_url(
        cls,
        value: str | None,
    ) -> str | None:
        if value is None:
            return None

        cls._validate_service_url(value, "MCP resource")

        return value

    @classmethod
    def _validate_service_url(cls, value: str, service: str) -> None:
        try:
            parsed = urlsplit(value)
            hostname = parsed.hostname
            _ = parsed.port
        except ValueError as exc:
            raise ValueError(
                f"{service} URLs must be valid HTTP(S) URLs."
            ) from exc

        if (
            parsed.scheme not in {"http", "https"}
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                f"{service} URLs must be valid HTTP(S) URLs."
            )

        is_loopback = hostname.lower() == "localhost"

        if not is_loopback:
            try:
                is_loopback = ip_address(hostname).is_loopback
            except ValueError:
                pass

        if parsed.scheme == "http" and not is_loopback:
            raise ValueError(f"Remote {service} URLs must use HTTPS.")

    @model_validator(mode="after")
    def validate_deployment_security(self) -> "Settings":
        is_loopback = self.app_host.lower() in {"localhost", "127.0.0.1", "::1"}

        if not is_loopback and self.app_env.lower() not in {
            "production",
            "prod",
        }:
            raise ValueError(
                "Non-loopback MCP binds require APP_ENV=production."
            )

        if self.app_env.lower() in {"production", "prod"}:
            if not self.mcp_resource_server_url:
                raise ValueError(
                    "MCP_RESOURCE_SERVER_URL must be set in production."
                )

            parsed = urlsplit(self.mcp_resource_server_url)
            if parsed.scheme != "https":
                raise ValueError(
                    "MCP_RESOURCE_SERVER_URL must use HTTPS in production."
                )
            if parsed.path.rstrip("/") != self.mcp_path.rstrip("/"):
                raise ValueError(
                    "MCP_RESOURCE_SERVER_URL must include the configured MCP path."
                )

        return self


settings = Settings()
