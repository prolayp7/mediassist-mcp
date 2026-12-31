import logging

from mcp.server.auth.provider import AccessToken, TokenVerifier

from app.clients.mcp_introspection import MCPTokenIntrospectionClient


logger = logging.getLogger(__name__)


class MediAssistTokenVerifier(TokenVerifier):
    """
    Verify MCP access tokens through the MediAssist API.

    The Python MCP server does not validate JWT signatures itself.
    MediAssist performs token validation and revocation checks.
    """

    def __init__(self) -> None:
        self.introspection_client = MCPTokenIntrospectionClient()

    async def verify_token(self, token: str) -> AccessToken | None:

        result = await self.introspection_client.introspect_token(token)

        # MediAssist returns None when the token is invalid or inactive.
        if result is None:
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