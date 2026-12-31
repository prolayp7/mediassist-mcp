from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):

    app_name: str = "MediAssist MCP Server"
    app_env: str = "development"

    app_host: str = "127.0.0.1"
    app_port: int = 8001

    mediassist_api_base_url: str = "http://localhost:8080/api/v1"

    mcp_request_timeout: float = 15.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()