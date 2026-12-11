"""Approval-boundary and redaction tests. Standard library only (no MCP package needed)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))

import audit  # noqa: E402
import approval_policy  # noqa: E402
from proposals import propose_mitigation  # noqa: E402


class TestApprovalPolicy(unittest.TestCase):
    def setUp(self):
        self.p = propose_mitigation("INC-1001", "RB-PAY-01", "ROLLBACK_PROPOSAL", "tenant-a")
        self.scope = dict(incident_id="INC-1001", runbook_id="RB-PAY-01", action_type="ROLLBACK_PROPOSAL")

    def test_unauthorised_reviewer_denied_and_stays_pending(self):
        res = approval_policy.approve(self.p["proposal_id"], "reviewer-owner-01", **self.scope)
        self.assertTrue(res["denied"])
        self.assertEqual(res["status"], "PENDING_APPROVAL")

    def test_unknown_reviewer_denied(self):
        self.assertTrue(approval_policy.approve(self.p["proposal_id"], "attacker", **self.scope)["denied"])

    def test_scope_mismatch_denied(self):
        res = approval_policy.approve(self.p["proposal_id"], "reviewer-ic-01",
                                      incident_id="INC-1001", runbook_id="RB-PAY-01",
                                      action_type="CAPACITY_REVIEW")
        self.assertTrue(res["denied"])

    def test_authorised_exact_scope_approved_but_not_executed(self):
        prop = propose_mitigation("INC-1002", "RB-ID-02", "CAPACITY_REVIEW", "tenant-a")
        res = approval_policy.approve(prop["proposal_id"], "reviewer-owner-01",
                                      incident_id="INC-1002", runbook_id="RB-ID-02",
                                      action_type="CAPACITY_REVIEW")
        self.assertEqual(res["status"], "APPROVED")
        self.assertFalse(res["executed"])  # approval changes a record, never infrastructure


class TestRedaction(unittest.TestCase):
    def test_secrets_redacted(self):
        out = audit.redact({"api_key": "x", "note": "use sk-abcdef123456 now", "n": 1})
        self.assertEqual(out["api_key"], "[REDACTED]")
        self.assertNotIn("sk-abcdef123456", out["note"])
        self.assertEqual(out["n"], 1)


if __name__ == "__main__":
    unittest.main()
