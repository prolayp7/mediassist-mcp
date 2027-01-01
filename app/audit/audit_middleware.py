import asyncio
import json
import logging
from typing import Any

from mcp.server.auth.middleware.auth_context import get_access_token

from app.audit.audit_logger import AuditLogger


logger = logging.getLogger(__name__)


class AuditMiddleware:
    """Audit MCP tool executions centrally with privacy-safe arguments."""

    def __init__(self) -> None:
        self.audit_logger = AuditLogger()

    async def __call__(
        self,
        ctx: Any,
        call_next: Any,
    ) -> Any:

        if ctx.method != "tools/call":
            return await call_next(ctx)

        params = ctx.params or {}
        tool_name = params.get("name")

        if not isinstance(tool_name, str):
            return await call_next(ctx)

        raw_arguments = params.get("arguments", {})

        arguments = self._sanitize_arguments(
            tool_name,
            raw_arguments,
        )

        access_token = get_access_token()

        user_id = (
            access_token.client_id
            if access_token is not None
            else None
        )

        loop = asyncio.get_running_loop()
        start_time = loop.time()

        status = "success"
        error_category = None
        result_summary = "Tool completed successfully."

        try:
            result = await call_next(ctx)

            if getattr(result, "is_error", False):
                status = "failure"
                error_category = "tool_execution_error"

                payload = self._extract_payload(result)

                if isinstance(payload, dict):
                    category = payload.get("error_category")

                    if category == "rate_limited":
                        error_category = "rate_limited"

                result_summary = "Tool execution failed."

            else:
                payload = self._extract_payload(result)

                if isinstance(payload, dict):
                    if payload.get("success") is False:
                        status = "failure"

                        error_category = self._classify_failure(
                            payload.get("message", "")
                        )

                        result_summary = "Tool execution failed."

            return result

        except Exception as exc:
            status = "failure"
            error_category = self._classify_exception(exc)
            result_summary = "Tool execution failed."
            raise

        finally:
            execution_time_ms = int(
                (loop.time() - start_time) * 1000
            )

            try:
                await asyncio.to_thread(
                    self.audit_logger.log_tool_execution,
                    user_id=user_id,
                    tool_name=tool_name,
                    status=status,
                    execution_time_ms=execution_time_ms,
                    error_category=error_category,
                    arguments=arguments,
                    result_summary=result_summary,
                )

            except Exception:
                logger.error(
                    "Failed to persist MCP tool audit record."
                )

    @staticmethod
    def _sanitize_arguments(
        tool_name: str,
        arguments: Any,
    ) -> dict:

        """Return only explicitly approved non-sensitive arguments."""

        if not isinstance(arguments, dict):
            return {}

        if tool_name == "search_doctors":

            sanitized = {}

            page = arguments.get("page")
            per_page = arguments.get("per_page")
            sort = arguments.get("sort")
            order = arguments.get("order")

            if (
                isinstance(page, int)
                and not isinstance(page, bool)
                and 1 <= page <= 10000
            ):
                sanitized["page"] = page

            if (
                isinstance(per_page, int)
                and not isinstance(per_page, bool)
                and 1 <= per_page <= 100
            ):
                sanitized["per_page"] = per_page

            if (
                isinstance(sort, str)
                and sort in {"name", "rating", "experience"}
            ):
                sanitized["sort"] = sort

            if order in {"asc", "desc"}:
                sanitized["order"] = order

            return sanitized

        if tool_name == "book_appointment":

            consultation_mode = arguments.get(
                "consultation_mode"
            )

            if consultation_mode in {"in_person", "video"}:
                return {
                    "consultation_mode": consultation_mode
                }

        return {}

    @staticmethod
    def _extract_payload(result: Any) -> dict | None:

        structured_content = getattr(
            result,
            "structured_content",
            None,
        )

        if isinstance(structured_content, dict):
            return structured_content

        for item in getattr(result, "content", []):

            text = getattr(item, "text", None)

            if not isinstance(text, str):
                continue

            try:
                payload = json.loads(text)

                if isinstance(payload, dict):
                    return payload

            except (ValueError, TypeError):
                continue

        return None

    @staticmethod
    def _classify_failure(message: Any) -> str:

        message = (
            message.lower()
            if isinstance(message, str)
            else ""
        )

        if "not authorized" in message:
            return "permission_denied"

        if "authentication" in message:
            return "authentication_failed"

        if "not found" in message:
            return "resource_not_found"

        if "invalid" in message:
            return "validation_failed"

        return "tool_execution_error"

    @staticmethod
    def _classify_exception(exc: Exception) -> str:

        if isinstance(exc, PermissionError):
            return "authentication_failed"

        if isinstance(exc, ValueError):
            return "validation_failed"

        status_code = getattr(exc, "status_code", None)

        if status_code == 401:
            return "authentication_failed"

        if status_code == 403:
            return "permission_denied"

        if status_code == 404:
            return "resource_not_found"

        if status_code == 429:
            return "rate_limited"

        if isinstance(status_code, int) and status_code >= 500:
            return "upstream_server_error"

        if status_code is not None:
            return "api_request_failed"

        return "internal_error"