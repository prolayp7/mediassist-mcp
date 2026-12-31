import sqlite3
from pathlib import Path
from datetime import datetime, timezone

from app.config.settings import settings


class AuditLogger:
    """Stores MCP tool and authentication audit records in SQLite."""

    AUTH_ERROR_CATEGORIES = {
        "invalid_or_revoked_token",
        "expired_token",
        "introspection_unavailable",
        "introspection_error",
        "missing_bearer_token",
        "malformed_bearer_token",
        "insufficient_scope",
    }

    def __init__(self) -> None:
        database_url = settings.audit_database_url

        if not database_url.startswith("sqlite:///"):
            raise ValueError("Only SQLite audit databases are supported.")

        database_path = database_url.replace("sqlite:///", "", 1)

        self.database_path = Path(database_path).resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)

        self.initialize_database()

    def get_connection(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=5)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize_database(self) -> None:
        with self.get_connection() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS mcp_tool_audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT,
                    tool_name TEXT NOT NULL,
                    status TEXT NOT NULL
                        CHECK(status IN ('success', 'failure')),
                    error_category TEXT,
                    execution_time_ms INTEGER NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_mcp_audit_user_created
                ON mcp_tool_audit_logs(user_id, created_at)
                """
            )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_mcp_audit_tool_created
                ON mcp_tool_audit_logs(tool_name, created_at)
                """
            )

            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS mcp_auth_audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status TEXT NOT NULL
                        CHECK(status = 'failure'),
                    error_category TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_mcp_auth_audit_created
                ON mcp_auth_audit_logs(created_at)
                """
            )

    def log_tool_execution(
        self,
        user_id: str | None,
        tool_name: str,
        status: str,
        execution_time_ms: int,
        error_category: str | None = None,
    ) -> None:

        if status not in {"success", "failure"}:
            raise ValueError("Invalid audit status.")

        with self.get_connection() as connection:
            connection.execute(
                """
                INSERT INTO mcp_tool_audit_logs (
                    user_id,
                    tool_name,
                    status,
                    error_category,
                    execution_time_ms,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    tool_name,
                    status,
                    error_category,
                    max(0, execution_time_ms),
                    datetime.now(timezone.utc).isoformat(),
                ),
            )

    def log_authentication_failure(
        self,
        error_category: str,
    ) -> None:

        if error_category not in self.AUTH_ERROR_CATEGORIES:
            raise ValueError("Invalid authentication error category.")

        with self.get_connection() as connection:
            connection.execute(
                """
                INSERT INTO mcp_auth_audit_logs (
                    status,
                    error_category,
                    created_at
                )
                VALUES (?, ?, ?)
                """,
                (
                    "failure",
                    error_category,
                    datetime.now(timezone.utc).isoformat(),
                ),
            )