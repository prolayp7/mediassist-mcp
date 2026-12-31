import asyncio
import logging
from typing import Any, Awaitable, Callable

from app.audit.audit_logger import AuditLogger


logger = logging.getLogger(__name__)


class AuthenticationAuditMiddleware:
    """Audit HTTP-level MCP authentication failures."""

    def __init__(self, app: Any) -> None:
        self.app = app
        self.audit_logger = AuditLogger()

    @staticmethod
    def _get_auth_error_category(
        headers: list[tuple[bytes, bytes]],
    ) -> str | None:

        authorization = next(
            (
                value.decode("latin-1")
                for key, value in headers
                if key.lower() == b"authorization"
            ),
            None,
        )

        if authorization is None:
            return "missing_bearer_token"

        parts = authorization.strip().split()

        if (
            len(parts) != 2
            or parts[0].lower() != "bearer"
            or not parts[1]
        ):
            return "malformed_bearer_token"

        # A well-formed Bearer token is handled by the token verifier.
        return None

    async def _log_failure(self, category: str) -> None:
        try:
            await asyncio.to_thread(
                self.audit_logger.log_authentication_failure,
                category,
            )
        except Exception:
            logger.error(
                "Failed to persist HTTP authentication audit record."
            )

    async def __call__(
        self,
        scope: dict[str, Any],
        receive: Callable[..., Awaitable[Any]],
        send: Callable[..., Awaitable[None]],
    ) -> None:

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        logger.info(
            "MCP authentication header present: %s",
            any(
                key.lower() == b"authorization"
                for key, _ in scope.get("headers", [])
            ),
        )

        auth_error_category = self._get_auth_error_category(
            scope.get("headers", [])
        )

        response_status = None

        async def audit_send(message: dict[str, Any]) -> None:
            nonlocal response_status

            if message["type"] == "http.response.start":
                response_status = message["status"]

            await send(message)

        await self.app(scope, receive, audit_send)

        if response_status == 401 and auth_error_category:
            await self._log_failure(auth_error_category)

        elif response_status == 403:
            await self._log_failure("insufficient_scope")