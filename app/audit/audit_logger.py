import os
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

    def create_backup(self) -> Path:
        """Create a consistent SQLite backup before audit cleanup."""

        backup_dir = self.database_path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)
        os.chmod(backup_dir, 0o700)

        timestamp = datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )

        backup_path = backup_dir / (
            f"mcp_audit_{timestamp}.db"
        )

        source = self.get_connection()
        destination = sqlite3.connect(backup_path)

        try:
            source.backup(destination)

            integrity_result = destination.execute(
                "PRAGMA integrity_check"
            ).fetchone()

            if integrity_result[0] != "ok":
                raise RuntimeError(
                    "SQLite backup integrity verification failed."
                )

        except Exception:
            destination.close()
            source.close()

            if backup_path.exists():
                backup_path.unlink()

            raise

        else:
            destination.close()
            source.close()

        os.chmod(backup_path, 0o600)

        return backup_path

    def cleanup_old_records(self, retention_days: int = 90) -> dict[str, int]:
        """Delete audit records older than the retention period."""

        if retention_days < 1:
            raise ValueError("Retention period must be at least one day.")

        cutoff = datetime.now(timezone.utc).timestamp()
        cutoff -= retention_days * 24 * 60 * 60

        cutoff_datetime = datetime.fromtimestamp(
            cutoff,
            timezone.utc,
        ).isoformat()

        backup_path = self.create_backup()
        self.cleanup_old_backups(retention_days=30)

        with self.get_connection() as connection:
            tool_cursor = connection.execute(
                """
                DELETE FROM mcp_tool_audit_logs
                WHERE created_at < ?
                """,
                (cutoff_datetime,),
            )

            auth_cursor = connection.execute(
                """
                DELETE FROM mcp_auth_audit_logs
                WHERE created_at < ?
                """,
                (cutoff_datetime,),
            )

        return {
            "tool_records_deleted": tool_cursor.rowcount,
            "auth_records_deleted": auth_cursor.rowcount,
        }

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

            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS
                idx_mcp_auth_audit_category_created
                ON mcp_auth_audit_logs(error_category, created_at)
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


    def cleanup_old_backups(self, retention_days: int = 30) -> int:
        """Remove expired backups while preserving the newest backup."""

        if retention_days < 1:
            raise ValueError("Backup retention must be at least one day.")

        backup_dir = self.database_path.parent / "backups"

        if not backup_dir.exists():
            return 0

        backups = [
            path
            for path in backup_dir.glob("mcp_audit_*.db")
            if path.is_file()
        ]

        if len(backups) <= 1:
            return 0

        newest_backup = max(
            backups,
            key=lambda path: path.stat().st_mtime,
        )

        cutoff = (
            datetime.now(timezone.utc).timestamp()
            - retention_days * 24 * 60 * 60
        )

        deleted_count = 0

        for backup_path in backups:

            if backup_path == newest_backup:
                continue

            if backup_path.stat().st_mtime < cutoff:
                backup_path.unlink()
                deleted_count += 1

        return deleted_count