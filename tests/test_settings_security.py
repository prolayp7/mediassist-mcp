import pytest

from app.config.settings import Settings


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8080/api/v1",
        "http://127.0.0.1:8080/api/v1",
        "http://[::1]:8080/api/v1",
        "https://api.example.test/api/v1",
    ],
)
def test_accepts_local_http_and_remote_https_mediassist_urls(url: str) -> None:
    settings = Settings(
        _env_file=None,
        mediassist_api_base_url=url,
        mediassist_jwt_issuer=url,
    )

    assert settings.mediassist_api_base_url == url
    assert settings.mediassist_jwt_issuer == url


@pytest.mark.parametrize(
    "url",
    [
        "http://api.example.test/api/v1",
        "http://192.0.2.10/api/v1",
    ],
)
def test_rejects_remote_http_mediassist_urls(url: str) -> None:
    with pytest.raises(ValueError, match="Remote MediAssist URLs must use HTTPS"):
        Settings(
            _env_file=None,
            mediassist_api_base_url=url,
            mediassist_jwt_issuer="https://api.example.test",
        )


@pytest.mark.parametrize(
    "url",
    [
        "https://user:password@api.example.test/api/v1",
        "https://api.example.test/api/v1?token=redacted",
        "https://api.example.test/api/v1#fragment",
    ],
)
def test_rejects_mediassist_urls_with_credentials_or_suffixes(url: str) -> None:
    with pytest.raises(ValueError, match="MediAssist URLs must be valid HTTP"):
        Settings(
            _env_file=None,
            mediassist_api_base_url=url,
            mediassist_jwt_issuer="https://api.example.test",
        )


def test_production_requires_public_https_mcp_resource_url() -> None:
    with pytest.raises(ValueError, match="MCP_RESOURCE_SERVER_URL must be set"):
        Settings(_env_file=None, app_env="production")


def test_production_accepts_configured_https_mcp_resource_url() -> None:
    settings = Settings(
        _env_file=None,
        app_env="production",
        mcp_resource_server_url="https://mcp.example.test/mcp",
    )

    assert settings.mcp_resource_server_url == "https://mcp.example.test/mcp"


def test_production_rejects_non_https_mcp_resource_url() -> None:
    with pytest.raises(ValueError, match="Remote MCP resource URLs must use HTTPS"):
        Settings(
            _env_file=None,
            app_env="production",
            mcp_resource_server_url="http://mcp.example.test/mcp",
        )


def test_production_requires_mcp_resource_url_path_to_match() -> None:
    with pytest.raises(ValueError, match="must include the configured MCP path"):
        Settings(
            _env_file=None,
            app_env="production",
            mcp_resource_server_url="https://mcp.example.test/other",
        )


def test_development_cannot_bind_to_a_non_loopback_interface() -> None:
    with pytest.raises(ValueError, match="Non-loopback MCP binds"):
        Settings(_env_file=None, app_host="0.0.0.0")
