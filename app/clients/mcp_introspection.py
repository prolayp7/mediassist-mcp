import logging
from typing import Any

import httpx

from app.config.settings import settings


logger = logging.getLogger(__name__)


class MCPTokenIntrospectionClient:
    """
    Client responsible for validating MCP access tokens
    through the MediAssist CodeIgniter API.
    """

    def __init__(self) -> None:

        if not settings.mcp_introspection_secret:
            raise RuntimeError(
                "MCP introspection secret is not configured."
            )

        self.endpoint = (
            f"{settings.mediassist_api_base_url.rstrip('/')}"
            "/auth/mcp-introspect"
        )

        self.timeout = settings.mcp_request_timeout

        self.headers = {
            "X-MCP-Service-Key": settings.mcp_introspection_secret,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    async def introspect_token(
        self,
        token: str,
    ) -> dict[str, Any] | None:
        """
        Ask MediAssist API to validate an MCP access token.

        Returns:
            Token claims when active.
            None when token is invalid or inactive.

        Raises:
            RuntimeError when the introspection service
            is unavailable or returns an unexpected response.
        """

        if not isinstance(token, str) or not token.strip():
            return None

        if len(token) > 8192:
            return None

        try:

            async with httpx.AsyncClient(
                timeout=self.timeout,
                follow_redirects=False,
            ) as client:

                response = await client.post(
                    self.endpoint,
                    headers=self.headers,
                    json={
                        "token": token.strip(),
                    },
                )

            # Service authentication failed.
            if response.status_code == 401:
                logger.error(
                    "MCP introspection service authentication failed."
                )

                raise RuntimeError(
                    "MCP introspection service authentication failed."
                )

            # Service configuration or availability problem.
            if response.status_code >= 500:
                logger.error(
                    "MediAssist introspection service returned HTTP %s.",
                    response.status_code,
                )

                raise RuntimeError(
                    "MCP introspection service is unavailable."
                )

            if response.status_code == 429:
                raise RuntimeError(
                    "MCP introspection rate limit exceeded."
                )

            if response.status_code != 200:
                logger.warning(
                    "Unexpected introspection HTTP status: %s",
                    response.status_code,
                )

                raise RuntimeError(
                    "Unexpected MCP introspection response."
                )

            try:
                result = response.json()
            except ValueError as exc:
                raise RuntimeError(
                    "Invalid JSON from MCP introspection service."
                ) from exc

            if not isinstance(result, dict):
                raise RuntimeError(
                    "Invalid MCP introspection response format."
                )

            # Invalid or revoked token.
            if result.get("active") is False:
                return None

            # Validate successful response structure.
            if result.get("active") is not True:
                raise RuntimeError(
                    "MCP introspection response is missing active status."
                )

            subject = result.get("sub")
            scope = result.get("scope")
            expires_at = result.get("exp")

            if (
                not isinstance(subject, str)
                or not subject.isdigit()
                or int(subject) <= 0
            ):
                raise RuntimeError(
                    "Invalid subject in introspection response."
                )

            if (
                not isinstance(scope, str)
                or "mcp:tools" not in scope.split()
            ):
                raise RuntimeError(
                    "Invalid scope in introspection response."
                )

            if (
                isinstance(expires_at, bool)
                or not isinstance(expires_at, int)
                or expires_at <= 0
            ):
                raise RuntimeError(
                    "Invalid expiration in introspection response."
                )

            return {
                "active": True,
                "sub": subject,
                "scope": scope,
                "exp": expires_at,
            }

        except httpx.TimeoutException as exc:

            logger.error(
                "MCP token introspection request timed out."
            )

            raise RuntimeError(
                "MCP introspection service timed out."
            ) from exc

        except httpx.RequestError as exc:

            logger.error(
                "Unable to reach MediAssist introspection service."
            )

            raise RuntimeError(
                "Unable to reach MCP introspection service."
            ) from exc