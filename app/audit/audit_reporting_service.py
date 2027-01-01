import sqlite3
from datetime import date, timedelta
from pathlib import Path
from typing import Any


class AuditReportingService:
    """Provides read-only access to MCP audit records."""

    MAX_PER_PAGE = 100

    TOOL_STATUSES = {"success", "failure"}

    def __init__(self) -> None:
        from app.config.settings import settings

        audit_url = settings.audit_database_url

        if not audit_url.startswith("sqlite:///"):
            raise ValueError(
                "Only SQLite audit databases are supported."
            )

        path = audit_url.replace("sqlite:///", "", 1)
        self.database_path = Path(path).resolve()

        if not self.database_path.is_file():
            raise FileNotFoundError(
                "MCP audit database not found."
            )

    def get_connection(self) -> sqlite3.Connection:
        """Open SQLite in strictly read-only mode."""

        uri = f"{self.database_path.as_uri()}?mode=ro"

        connection = sqlite3.connect(
            uri,
            uri=True,
            timeout=5,
        )

        connection.row_factory = sqlite3.Row

        return connection

    @staticmethod
    def validate_date(
        value: str | None,
        field: str,
    ) -> str | None:
        """Validate and normalize YYYY-MM-DD date values."""

        if value is None:
            return None

        try:
            return date.fromisoformat(value).isoformat()
        except (TypeError, ValueError):
            raise ValueError(
                f"{field} must use YYYY-MM-DD format."
            )

    @staticmethod
    def add_date_filters(
        conditions: list[str],
        parameters: list[Any],
        date_from: str | None,
        date_to: str | None,
    ) -> None:
        """Add inclusive date-range filters using an exclusive end boundary."""

        if date_from:
            conditions.append("created_at >= ?")
            parameters.append(f"{date_from}T00:00:00")

        if date_to:
            next_day = (
                date.fromisoformat(date_to) + timedelta(days=1)
            ).isoformat()

            conditions.append("created_at < ?")
            parameters.append(f"{next_day}T00:00:00")

    def list_tool_logs(
        self,
        page: int = 1,
        per_page: int = 20,
        status: str | None = None,
        tool_name: str | None = None,
        user_id: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve paginated MCP tool execution audit logs."""

        page = max(1, page)
        per_page = min(max(1, per_page), self.MAX_PER_PAGE)

        if status is not None and status not in self.TOOL_STATUSES:
            raise ValueError("Invalid audit status.")

        date_from = self.validate_date(date_from, "date_from")
        date_to = self.validate_date(date_to, "date_to")

        if date_from and date_to and date_from > date_to:
            raise ValueError(
                "date_from cannot be later than date_to."
            )

        conditions: list[str] = []
        parameters: list[Any] = []

        if status:
            conditions.append("status = ?")
            parameters.append(status)

        if tool_name:
            conditions.append("tool_name = ?")
            parameters.append(tool_name[:100])

        if user_id:
            conditions.append("user_id = ?")
            parameters.append(user_id[:100])

        self.add_date_filters(
            conditions,
            parameters,
            date_from,
            date_to,
        )

        where_clause = (
            "WHERE " + " AND ".join(conditions)
            if conditions
            else ""
        )

        offset = (page - 1) * per_page

        with self.get_connection() as connection:
            total = connection.execute(
                f"""
                SELECT COUNT(*)
                FROM mcp_tool_audit_logs
                {where_clause}
                """,
                parameters,
            ).fetchone()[0]

            rows = connection.execute(
                f"""
                SELECT
                    id,
                    user_id,
                    tool_name,
                    status,
                    error_category,
                    execution_time_ms,
                    arguments_json,
                    result_summary,
                    created_at
                FROM mcp_tool_audit_logs
                {where_clause}
                ORDER BY created_at DESC, id DESC
                LIMIT ? OFFSET ?
                """,
                [*parameters, per_page, offset],
            ).fetchall()

        return {
            "items": [dict(row) for row in rows],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "total_pages": (
                    total + per_page - 1
                ) // per_page,
            },
        }

    def list_auth_logs(
        self,
        page: int = 1,
        per_page: int = 20,
        error_category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> dict[str, Any]:
        """Retrieve paginated MCP authentication failure logs."""

        page = max(1, page)
        per_page = min(max(1, per_page), self.MAX_PER_PAGE)

        date_from = self.validate_date(date_from, "date_from")
        date_to = self.validate_date(date_to, "date_to")

        if date_from and date_to and date_from > date_to:
            raise ValueError(
                "date_from cannot be later than date_to."
            )

        conditions: list[str] = []
        parameters: list[Any] = []

        if error_category:
            conditions.append("error_category = ?")
            parameters.append(error_category[:100])

        self.add_date_filters(
            conditions,
            parameters,
            date_from,
            date_to,
        )

        where_clause = (
            "WHERE " + " AND ".join(conditions)
            if conditions
            else ""
        )

        offset = (page - 1) * per_page

        with self.get_connection() as connection:
            total = connection.execute(
                f"""
                SELECT COUNT(*)
                FROM mcp_auth_audit_logs
                {where_clause}
                """,
                parameters,
            ).fetchone()[0]

            rows = connection.execute(
                f"""
                SELECT
                    id,
                    status,
                    error_category,
                    created_at
                FROM mcp_auth_audit_logs
                {where_clause}
                ORDER BY created_at DESC, id DESC
                LIMIT ? OFFSET ?
                """,
                [*parameters, per_page, offset],
            ).fetchall()

        return {
            "items": [dict(row) for row in rows],
            "pagination": {
                "page": page,
                "per_page": per_page,
                "total": total,
                "total_pages": (
                    total + per_page - 1
                ) // per_page,
            },
        }