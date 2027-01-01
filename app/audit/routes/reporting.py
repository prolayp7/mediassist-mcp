import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, status

from app.audit.audit_reporting_service import AuditReportingService
from app.config.settings import settings


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/internal/audit",
    tags=["Internal Audit Reporting"],
)


def verify_audit_service_key(
    service_key: Annotated[
        str | None,
        Header(alias="X-MCP-Audit-Key"),
    ] = None,
) -> None:
    """Authenticate internal audit reporting requests."""

    expected_secret = settings.mcp_audit_report_secret

    if not expected_secret or len(expected_secret) < 32:
        logger.error("Audit reporting service secret is not configured.")

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Audit reporting service is unavailable.",
        )

    if not service_key or not hmac.compare_digest(
        service_key,
        expected_secret,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid service credentials.",
        )


def get_audit_reporting_service() -> AuditReportingService:
    """Provide an audit reporting service instance."""

    return AuditReportingService()


@router.get(
    "/tool-logs",
    dependencies=[Depends(verify_audit_service_key)],
)
async def get_tool_audit_logs(
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
    status_filter: Annotated[
        str | None,
        Query(alias="status", pattern="^(success|failure)$"),
    ] = None,
    tool_name: Annotated[str | None, Query(max_length=100)] = None,
    user_id: Annotated[str | None, Query(max_length=100)] = None,
    date_from: Annotated[str | None, Query()] = None,
    date_to: Annotated[str | None, Query()] = None,
    service: AuditReportingService = Depends(
        get_audit_reporting_service
    ),
):
    """Retrieve paginated MCP tool execution audit logs."""

    try:
        return {
            "success": True,
            "data": service.list_tool_logs(
                page=page,
                per_page=per_page,
                status=status_filter,
                tool_name=tool_name,
                user_id=user_id,
                date_from=date_from,
                date_to=date_to,
            ),
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    except Exception:
        logger.exception("Failed to retrieve MCP tool audit logs.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve audit logs.",
        )


@router.get(
    "/auth-logs",
    dependencies=[Depends(verify_audit_service_key)],
)
async def get_auth_audit_logs(
    page: Annotated[int, Query(ge=1)] = 1,
    per_page: Annotated[int, Query(ge=1, le=100)] = 20,
    error_category: Annotated[
        str | None,
        Query(max_length=100),
    ] = None,
    date_from: Annotated[str | None, Query()] = None,
    date_to: Annotated[str | None, Query()] = None,
    service: AuditReportingService = Depends(
        get_audit_reporting_service
    ),
):
    """Retrieve paginated MCP authentication failure logs."""

    try:
        return {
            "success": True,
            "data": service.list_auth_logs(
                page=page,
                per_page=per_page,
                error_category=error_category,
                date_from=date_from,
                date_to=date_to,
            ),
        }

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    except Exception:
        logger.exception("Failed to retrieve MCP authentication audit logs.")

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve audit logs.",
        )