import json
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

    AUDIT_ARGUMENT_ALLOWLIST = {
        "search_doctors": {
            "page": int,
            "per_page": int,
            "sort": str,
            "order": str,
        },
        "book_appointment": {
            "consultation_mode": str,
        },
    }

    ALLOWED_SORT_VALUES = {
        "name",
        "rating",
        "experience",
    }

    ALLOWED_ORDER_VALUES = {
        "asc",
        "desc",
    }

    ALLOWED_CONSULTATION_MODES = {
        "in_person",
        "video",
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
        connection = sqlite3.connect(
            self.database_path,
            timeout=5,
        )
        connection.row_factory = sqlite3.Row
        return connection

    def initialize_database(self) -> None:
        with self.get_connection() as connection:

            connection.execute("""
                CREATE TABLE IF NOT EXISTS mcp_tool_audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id TEXT,
                    tool_name TEXT NOT NULL,
                    status TEXT NOT NULL
                        CHECK(status IN ('success', 'failure')),
                    error_category TEXT,
                    execution_time_ms INTEGER NOT NULL,
                    arguments_json TEXT NOT NULL DEFAULT '{}',
                    result_summary TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            # Backward-compatible migration for existing databases.
            existing_columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(mcp_tool_audit_logs)"
                ).fetchall()
            }

            if "arguments_json" not in existing_columns:
                connection.execute("""
                    ALTER TABLE mcp_tool_audit_logs
                    ADD COLUMN arguments_json TEXT NOT NULL DEFAULT '{}'
                """)

            if "result_summary" not in existing_columns:
                connection.execute("""
                    ALTER TABLE mcp_tool_audit_logs
                    ADD COLUMN result_summary TEXT
                """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_mcp_audit_user_created
                ON mcp_tool_audit_logs(user_id, created_at)
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_mcp_audit_tool_created
                ON mcp_tool_audit_logs(tool_name, created_at)
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS mcp_auth_audit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    status TEXT NOT NULL CHECK(status = 'failure'),
                    error_category TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_mcp_auth_audit_created
                ON mcp_auth_audit_logs(created_at)
            """)

            connection.execute("""
                CREATE INDEX IF NOT EXISTS idx_mcp_auth_audit_category_created
                ON mcp_auth_audit_logs(error_category, created_at)
            """)

    def log_tool_execution(
        self,
        user_id: str | None,
        tool_name: str,
        status: str,
        execution_time_ms: int,
        error_category: str | None = None,
        arguments: dict | None = None,
        result_summary: str | None = None,
    ) -> None:

        if status not in {"success", "failure"}:
            raise ValueError("Invalid audit status.")

        sanitized_arguments = self._sanitize_audit_arguments(
            tool_name,
            arguments,
        )

        arguments_json = json.dumps(
            sanitized_arguments,
            separators=(",", ":"),
            ensure_ascii=True,
        )

        if result_summary is not None:
            if not isinstance(result_summary, str):
                raise ValueError("Result summary must be a string.")

            result_summary = result_summary[:200]

        with self.get_connection() as connection:
            connection.execute("""
                INSERT INTO mcp_tool_audit_logs (
                    user_id,
                    tool_name,
                    status,
                    error_category,
                    execution_time_ms,
                    arguments_json,
                    result_summary,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                user_id,
                tool_name,
                status,
                error_category,
                max(0, execution_time_ms),
                arguments_json,
                result_summary,
                datetime.now(timezone.utc).isoformat(),
            ))

    @classmethod
    def _sanitize_audit_arguments(
        cls,
        tool_name: str,
        arguments: dict | None,
    ) -> dict:
        """Enforce the audit argument allowlist at the database layer."""

        if not isinstance(arguments, dict):
            return {}

        allowed_fields = cls.AUDIT_ARGUMENT_ALLOWLIST.get(
            tool_name,
            {},
        )

        sanitized = {}

        for field, expected_type in allowed_fields.items():

            value = arguments.get(field)

            # Prevent bool from passing integer validation.
            if expected_type is int:
                if (
                    not isinstance(value, int)
                    or isinstance(value, bool)
                ):
                    continue

            elif not isinstance(value, expected_type):
                continue

            if field == "page" and not 1 <= value <= 10000:
                continue

            if field == "per_page" and not 1 <= value <= 100:
                continue

            if field == "sort" and value not in cls.ALLOWED_SORT_VALUES:
                continue

            if field == "order" and value not in cls.ALLOWED_ORDER_VALUES:
                continue

            if (
                field == "consultation_mode"
                and value not in cls.ALLOWED_CONSULTATION_MODES
            ):
                continue

            sanitized[field] = value

        return sanitized

    def log_authentication_failure(
        self,
        error_category: str,
    ) -> None:

        if error_category not in self.AUTH_ERROR_CATEGORIES:
            raise ValueError("Invalid authentication error category.")

        with self.get_connection() as connection:
            connection.execute("""
                INSERT INTO mcp_auth_audit_logs (
                    status,
                    error_category,
                    created_at
                )
                VALUES (?, ?, ?)
            """, (
                "failure",
                error_category,
                datetime.now(timezone.utc).isoformat(),
            ))

    def create_backup(self) -> Path:
        """Create a consistent SQLite backup before audit cleanup."""

        backup_dir = self.database_path.parent / "backups"
        backup_dir.mkdir(parents=True, exist_ok=True)

        os.chmod(backup_dir, 0o700)

        timestamp = datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )

        backup_path = backup_dir / f"mcp_audit_{timestamp}.db"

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

    def cleanup_old_records(
        self,
        retention_days: int = 90,
    ) -> dict[str, int]:

        """Delete audit records older than the retention period."""

        if retention_days < 1:
            raise ValueError(
                "Retention period must be at least one day."
            )

        cutoff = datetime.now(timezone.utc).timestamp()
        cutoff -= retention_days * 24 * 60 * 60

        cutoff_datetime = datetime.fromtimestamp(
            cutoff,
            timezone.utc,
        ).isoformat()

        self.create_backup()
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

    def cleanup_old_backups(
        self,
        retention_days: int = 30,
    ) -> int:

        """Remove expired backups while preserving the newest backup."""

        if retention_days < 1:
            raise ValueError(
                "Backup retention must be at least one day."
            )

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