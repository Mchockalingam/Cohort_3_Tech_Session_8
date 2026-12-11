"""Standard-library unit tests, no MCP package or API key needed."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))

from incident_data import (  # noqa: E402
    AccessDenied, find_active_incidents, find_incidents, get_incident_record,
    get_service_owner_record, incident_metrics,
)
from proposals import PROPOSALS, propose_mitigation  # noqa: E402
from runbook_data import search_runbook_records  # noqa: E402


class TestIncidentDomain(unittest.TestCase):
    def test_get_incident(self):
        self.assertEqual(get_incident_record(" inc-1001 ")["severity"], "SEV1")

    def test_filter(self):
        self.assertEqual([x["id"] for x in find_incidents("SEV2")], ["INC-1002", "INC-1004"])

    def test_unknown_severity_rejected(self):
        with self.assertRaises(ValueError):
            find_incidents("SEV0")

    def test_missing_incident_rejected(self):
        with self.assertRaises(ValueError):
            get_incident_record("INC-9999")

    def test_metrics(self):
        metrics = incident_metrics()
        self.assertEqual(metrics["incident_count"], 5)
        self.assertEqual(metrics["by_severity"]["SEV2"], 2)

    # --- homework additions ---
    def test_active_incidents_exclude_resolved(self):
        ids = [x["id"] for x in find_active_incidents("SEV2")]
        self.assertEqual(ids, ["INC-1002"])  # INC-1004 is SEV2 but resolved
        self.assertNotIn("INC-1004", [x["id"] for x in find_active_incidents("all")])

    def test_active_incidents_invalid_severity(self):
        with self.assertRaises(ValueError):
            find_active_incidents("SEV9")

    def test_service_owner_exact_and_role_only(self):
        rec = get_service_owner_record("Payments-API")
        self.assertEqual(rec["owner_team"], "payments-platform")
        self.assertNotIn("@", str(rec))  # roles, never personal contact details
        with self.assertRaises(ValueError):
            get_service_owner_record("payments")  # no fuzzy match

    def test_tenant_isolation_in_domain(self):
        with self.assertRaises(AccessDenied):
            get_incident_record("INC-1005", "tenant-a")
        self.assertEqual(get_incident_record("INC-1005", "tenant-b")["id"], "INC-1005")
        self.assertNotIn("INC-1005", [x["id"] for x in find_incidents(tenant_id="tenant-a")])

    def test_proposal_validation_and_idempotency(self):
        with self.assertRaises(ValueError):
            propose_mitigation("INC-1001", "RB-PAY-01", "DELETE_DATABASE", "tenant-a")
        with self.assertRaises(ValueError):
            propose_mitigation("INC-1001", "RB-NOPE-99", "ROLLBACK_PROPOSAL", "tenant-a")
        first = propose_mitigation("INC-1001", "RB-PAY-01", "ROLLBACK_PROPOSAL", "tenant-a")
        again = propose_mitigation("INC-1001", "RB-PAY-01", "ROLLBACK_PROPOSAL", "tenant-a")
        self.assertEqual(first["status"], "PENDING_APPROVAL")
        self.assertFalse(first["executed"])
        self.assertTrue(again["deduplicated"])
        self.assertEqual(first["proposal_id"], again["proposal_id"])
        self.assertEqual(len([p for p in PROPOSALS if p == first["proposal_id"]]), 1)

    def test_runbook_search_bounded_and_validated(self):
        self.assertEqual(search_runbook_records("payments-api 503")[0]["id"], "RB-PAY-01")
        self.assertEqual(search_runbook_records("search-service stale index")[0]["id"], "RB-SEARCH-04")
        with self.assertRaises(ValueError):
            search_runbook_records("   ")


if __name__ == "__main__":
    unittest.main()
