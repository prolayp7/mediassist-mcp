import importlib.util
import json
import sqlite3
import sys
import unittest
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.audit.audit_reporting_service import AuditReportingService


TEST_SERVICE_KEY = "test-only-service-key-with-more-than-32-characters"


def load_reporting_module():
    route_path = (
        Path(__file__).resolve().parents[1]
        / "app"
        / "audit"
        / "routes"
        / "reporting.py"
    )
    spec = importlib.util.spec_from_file_location(
        "_audit_reporting_routes_under_test",
        route_path,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load reporting routes for tests.")

    settings_module = ModuleType("app.config.settings")
    settings_module.settings = SimpleNamespace(
        mcp_audit_report_secret=TEST_SERVICE_KEY
    )
    module = importlib.util.module_from_spec(spec)

    with patch.dict(
        sys.modules,
        {"app.config.settings": settings_module},
    ):
        spec.loader.exec_module(module)

    return module


class AuditReportingServiceBoundaryTests(unittest.TestCase):
    def setUp(self):
        self.connection = sqlite3.connect(":memory:")
        self.connection.row_factory = sqlite3.Row
        self.connection.executescript(
            """
            CREATE TABLE mcp_tool_audit_logs (
                id INTEGER PRIMARY KEY,
                user_id TEXT,
                tool_name TEXT,
                status TEXT,
                error_category TEXT,
                execution_time_ms INTEGER,
                arguments_json TEXT,
                result_summary TEXT,
                created_at TEXT
            );
            CREATE TABLE mcp_auth_audit_logs (
                id INTEGER PRIMARY KEY,
                status TEXT,
                error_category TEXT,
                created_at TEXT
            );
            """
        )
        self.connection.executemany(
            """
            INSERT INTO mcp_tool_audit_logs (
                id, user_id, tool_name, status, error_category,
                execution_time_ms, arguments_json, result_summary, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [
                (
                    1,
                    "test-user-a",
                    "search_doctors",
                    "success",
                    None,
                    10,
                    json.dumps({
                        "page": 2,
                        "per_page": 20,
                        "sort": "rating",
                        "order": "desc",
                        "email": "synthetic@example.invalid",
                    }),
                    "Tool completed successfully.",
                    "2026-03-01T10:00:00",
                ),
                (
                    2,
                    "test-user-b",
                    "book_appointment",
                    "failure",
                    "Internal Error",
                    20,
                    json.dumps({
                        "consultation_mode": "video",
                        "reason_for_visit": "synthetic private text",
                    }),
                    "Tool execution failed.",
                    "2026-03-02T10:00:00",
                ),
                (
                    3,
                    "test-user-c",
                    "patient_profile",
                    "success",
                    None,
                    30,
                    json.dumps({
                        "patient_name": "synthetic person",
                        "api_key": "synthetic-key",
                    }),
                    "synthetic private summary",
                    "2026-03-03T10:00:00",
                ),
                (
                    4,
                    "test-user-d",
                    "search_doctors",
                    "success",
                    None,
                    40,
                    '{"password":',
                    "Tool completed successfully.",
                    "2026-03-04T10:00:00",
                ),
            ],
        )
        self.connection.executemany(
            """
            INSERT INTO mcp_auth_audit_logs (
                id, status, error_category, created_at
            ) VALUES (?, ?, ?, ?)
            """,
            [
                (1, "failure", "expired_token", "2026-03-01T10:00:00"),
                (2, "failure", "invalid_token", "2026-03-02T10:00:00"),
                (3, "failure", "expired_token", "2026-03-03T10:00:00"),
            ],
        )
        self.service = AuditReportingService.__new__(AuditReportingService)
        connection_patch = patch.object(
            self.service,
            "get_connection",
            return_value=self.connection,
        )
        connection_patch.start()
        self.addCleanup(connection_patch.stop)
        self.addCleanup(self.connection.close)

    def test_returned_tool_records_are_sanitized_before_leaving_service(self):
        result = self.service.list_tool_logs(per_page=100)
        records = {record["id"]: record for record in result["items"]}

        self.assertEqual(
            json.loads(records[1]["arguments_json"]),
            {
                "page": 2,
                "per_page": 20,
                "sort": "rating",
                "order": "desc",
            },
        )
        self.assertEqual(
            json.loads(records[2]["arguments_json"]),
            {"consultation_mode": "video"},
        )
        self.assertEqual(records[3]["arguments_json"], "{}")
        self.assertEqual(
            records[3]["result_summary"],
            "Summary withheld for privacy.",
        )
        self.assertEqual(records[4]["arguments_json"], "[REDACTED]")
        self.assertEqual(result["pagination"]["total"], 4)

    def test_pagination_is_bounded_and_unfiltered_scope_is_explicit(self):
        first_page = self.service.list_tool_logs(page=0, per_page=1000)
        self.assertEqual(first_page["pagination"]["page"], 1)
        self.assertEqual(first_page["pagination"]["per_page"], 100)
        self.assertEqual(first_page["pagination"]["total"], 4)
        self.assertEqual(first_page["pagination"]["total_pages"], 1)

        second_page = self.service.list_tool_logs(page=2, per_page=2)
        self.assertEqual(
            [record["id"] for record in second_page["items"]],
            [2, 1],
        )
        self.assertEqual(second_page["pagination"]["total_pages"], 2)

    def test_filters_limit_records_and_treat_values_as_data(self):
        result = self.service.list_tool_logs(
            status="failure",
            tool_name="book_appointment",
            user_id="test-user-b",
            date_from="2026-03-02",
            date_to="2026-03-02",
        )
        self.assertEqual(
            [record["id"] for record in result["items"]],
            [2],
        )

        injection_like_filter = self.service.list_tool_logs(
            tool_name="' OR 1=1 --",
        )
        self.assertEqual(injection_like_filter["items"], [])
        self.assertEqual(injection_like_filter["pagination"]["total"], 0)

    def test_auth_logs_apply_filters_and_pagination(self):
        result = self.service.list_auth_logs(
            page=2,
            per_page=1,
            error_category="expired_token",
        )
        self.assertEqual(
            [record["id"] for record in result["items"]],
            [1],
        )
        self.assertEqual(result["pagination"]["total"], 2)
        self.assertEqual(result["pagination"]["total_pages"], 2)


class AuditReportingRouteBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.reporting = load_reporting_module()

    def create_client(self, service):
        app = FastAPI()
        app.include_router(self.reporting.router)
        app.dependency_overrides[
            self.reporting.get_audit_reporting_service
        ] = lambda: service
        return TestClient(app)

    def test_both_routes_require_the_service_key(self):
        service = SimpleNamespace(
            list_tool_logs=Mock(),
            list_auth_logs=Mock(),
        )
        client = self.create_client(service)

        for path in (
            "/internal/audit/tool-logs",
            "/internal/audit/auth-logs",
        ):
            with self.subTest(path=path):
                response = client.get(path)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(
                    response.json()["detail"],
                    "Invalid service credentials.",
                )

        service.list_tool_logs.assert_not_called()
        service.list_auth_logs.assert_not_called()

    def test_unexpected_service_errors_return_generic_responses(self):
        service = SimpleNamespace(
            list_tool_logs=Mock(
                side_effect=RuntimeError("synthetic private path")
            ),
            list_auth_logs=Mock(
                side_effect=RuntimeError("synthetic private token")
            ),
        )
        client = self.create_client(service)
        headers = {"X-MCP-Audit-Key": TEST_SERVICE_KEY}

        with patch.object(self.reporting.logger, "exception"):
            for path in (
                "/internal/audit/tool-logs",
                "/internal/audit/auth-logs",
            ):
                with self.subTest(path=path):
                    response = client.get(path, headers=headers)
                    self.assertEqual(response.status_code, 500)
                    self.assertEqual(
                        response.json(),
                        {"detail": "Unable to retrieve audit logs."},
                    )
                    self.assertNotIn("synthetic private", response.text)

    def test_unconfigured_service_key_returns_generic_unavailable(self):
        service = SimpleNamespace(list_tool_logs=Mock())
        client = self.create_client(service)

        with patch.object(
            self.reporting.settings,
            "mcp_audit_report_secret",
            "",
        ):
            response = client.get(
                "/internal/audit/tool-logs",
                headers={"X-MCP-Audit-Key": TEST_SERVICE_KEY},
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(
            response.json()["detail"],
            "Audit reporting service is unavailable.",
        )

    def test_route_validation_rejects_out_of_range_page_size(self):
        service = SimpleNamespace(list_tool_logs=Mock())
        client = self.create_client(service)

        response = client.get(
            "/internal/audit/tool-logs?per_page=101",
            headers={"X-MCP-Audit-Key": TEST_SERVICE_KEY},
        )

        self.assertEqual(response.status_code, 422)
        service.list_tool_logs.assert_not_called()


if __name__ == "__main__":
    unittest.main()
