import asyncio
import logging
import time

from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.audit.audit_logger import AuditLogger
from app.clients.mcp_introspection import MCPTokenIntrospectionClient


logger = logging.getLogger(__name__)


class MediAssistTokenVerifier(TokenVerifier):
    """
    Verify MCP access tokens through the MediAssist API
    and centrally audit authentication failures.
    """

    def __init__(self) -> None:
        self.introspection_client = MCPTokenIntrospectionClient()
        self.audit_logger = AuditLogger()

    async def _log_authentication_failure(
        self,
        error_category: str,
    ) -> None:
        try:
            await asyncio.to_thread(
                self.audit_logger.log_authentication_failure,
                error_category,
            )
        except Exception:
            logger.error(
                "Failed to persist MCP authentication audit record."
            )

    async def verify_token(
        self,
        token: str,
    ) -> AccessToken | None:

        try:
            result = await self.introspection_client.introspect_token(token)

        except RuntimeError:
            await self._log_authentication_failure(
                "introspection_unavailable"
            )
            raise

        if result is None:
            await self._log_authentication_failure(
                "invalid_or_revoked_token"
            )
            return None

        if result["exp"] <= int(time.time()):
            await self._log_authentication_failure(
                "expired_token"
            )
            return None

        subject = result["sub"]
        scopes = result["scope"].split()

        return AccessToken(
            token=token,
            client_id=subject,
            scopes=scopes,
            expires_at=result["exp"],
            claims={
                "sub": subject,
                "scope": result["scope"],
                "exp": result["exp"],
            },
        )