import json
import unittest

from app.audit.audit_reporting_service import AuditReportingService


class AuditReportingRedactionTests(unittest.TestCase):
    def test_redacts_sensitive_fields_recursively_in_objects_and_arrays(self):
        arguments = {
            "page": 2,
            "filters": [
                {
                    "patient_name": "test-only",
                    "metadata": {
                        "access_token": "test-token",
                        "sort": "name",
                    },
                    "fullName": "test-only",
                },
            ],
        }
        sanitized = AuditReportingService._redact_sensitive_value(arguments)

        self.assertEqual(sanitized["page"], 2)
        self.assertEqual(sanitized["filters"][0]["patient_name"], "[REDACTED]")
        self.assertEqual(
            sanitized["filters"][0]["metadata"]["access_token"],
            "[REDACTED]",
        )
        self.assertEqual(sanitized["filters"][0]["metadata"]["sort"], "name")
        self.assertEqual(sanitized["filters"][0]["fullName"], "[REDACTED]")

    def test_redacts_sensitive_values_in_unstructured_argument_text(self):
        sanitized = AuditReportingService._redact_sensitive_value({
            "summary": "Contact test@example.invalid",
            "details": "Bearer test-token",
            "credentials": (
                "password=synthetic-password, "
                "api_key: synthetic-key"
            ),
            "phone": "Call +1 (202) 555-0198",
        })

        self.assertEqual(sanitized["summary"], "Contact [REDACTED]")
        self.assertEqual(sanitized["details"], "[REDACTED]")
        self.assertNotIn("synthetic-password", sanitized["credentials"])
        self.assertNotIn("synthetic-key", sanitized["credentials"])
        self.assertNotIn("+1 (202) 555-0198", sanitized["phone"])

    def test_preserves_allowlisted_arguments_and_drops_other_fields(self):
        arguments = json.dumps({
            "consultation_mode": "video",
            "reason_for_visit": "not persisted",
            "availability_slot_id": 12,
        })

        sanitized = json.loads(
            AuditReportingService._sanitize_arguments_json(
                "book_appointment",
                arguments,
            )
        )

        self.assertEqual(sanitized, {"consultation_mode": "video"})

    def test_malformed_arguments_are_withheld(self):
        self.assertEqual(
            AuditReportingService._sanitize_arguments_json(
                "search_doctors",
                '{"access_token":"test-token"'
            ),
            "[REDACTED]",
        )

    def test_unknown_tools_cannot_return_unapproved_arguments(self):
        self.assertEqual(
            AuditReportingService._sanitize_arguments_json(
                "patient_profile",
                '{"patient_name":"test-only"}',
            ),
            "{}",
        )

    def test_only_known_generic_result_summaries_are_returned(self):
        self.assertEqual(
            AuditReportingService._sanitize_result_summary(
                "Tool execution failed."
            ),
            "Tool execution failed.",
        )
        self.assertEqual(
            AuditReportingService._sanitize_result_summary(
                "Tool completed successfully."
            ),
            "Tool completed successfully.",
        )
        self.assertEqual(
            AuditReportingService._sanitize_result_summary(
                "Unexpected private data"
            ),
            "Summary withheld for privacy.",
        )
        self.assertIsNone(
            AuditReportingService._sanitize_result_summary(None)
        )


if __name__ == "__main__":
    unittest.main()
