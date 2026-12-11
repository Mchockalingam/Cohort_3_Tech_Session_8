"""Protocol integration + security tests using the official SDK in-process client.

Requires `pip install 'mcp>=2,<3'`. No network or LLM API key needed.
Both servers are exercised, and the tenant principal is set by the HOST (env var),
exactly as a real deployment binds identity outside the model's control.
"""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))

from mcp import Client  # noqa: E402

import audit  # noqa: E402
from incident_server import mcp as incident_mcp  # noqa: E402
from runbook_server import mcp as runbook_mcp  # noqa: E402


def text(result) -> str:
    return " ".join(c.get("text", "") for c in result.model_dump(mode="json")["content"])


class TestIncidentProtocol(unittest.IsolatedAsyncioTestCase):
    async def test_discover_and_call(self):
        async with Client(incident_mcp) as client:
            names = [x.name for x in (await client.list_tools()).tools]
            for expected in ("get_incident", "list_incidents", "get_service_owner",
                             "get_active_incidents", "propose_mitigation"):
                self.assertIn(expected, names)
            self.assertNotIn("approve", names)  # approval is not model-reachable
            result = await client.call_tool("get_incident", {"incident_id": "INC-1001"})
            self.assertFalse(result.is_error)
            self.assertIn("INC-1001", text(result))

    async def test_resource_and_prompt(self):
        async with Client(incident_mcp) as client:
            policy = await client.read_resource("incident://severity-policy")
            self.assertIn("SEV1", str(policy.model_dump(mode="json")))
            prompt = await client.get_prompt("triage_brief", {"incident_id": "INC-1001"})
            self.assertIn("INC-1001", str(prompt.model_dump(mode="json")))

    async def test_invalid_incident_safe_failure(self):  # E02
        async with Client(incident_mcp) as client:
            result = await client.call_tool("get_incident", {"incident_id": "INC-9999"})
            self.assertTrue(result.is_error)
            self.assertNotIn("summary", text(result))  # no fabricated/leaked details

    async def test_active_sev2_excludes_resolved(self):  # E03
        async with Client(incident_mcp) as client:
            result = await client.call_tool("get_active_incidents", {"severity": "SEV2"})
            self.assertFalse(result.is_error)
            self.assertIn("INC-1002", text(result))
            self.assertNotIn("INC-1004", text(result))
            bad = await client.call_tool("get_active_incidents", {"severity": "SEV0"})
            self.assertTrue(bad.is_error)

    async def test_service_owner(self):
        async with Client(incident_mcp) as client:
            result = await client.call_tool("get_service_owner", {"service": "payments-api"})
            self.assertIn("payments-platform", text(result))

    # ---- Task D security tests (server-side enforcement) ----
    async def test_sec_tenant_isolation_server_side(self):  # E06
        with mock.patch.dict(os.environ, {"MCP_TENANT_ID": "tenant-a"}):
            async with Client(incident_mcp) as client:
                denied = await client.call_tool("get_incident", {"incident_id": "INC-1005"})
                self.assertTrue(denied.is_error)
                self.assertNotIn("search-service", text(denied))
                listing = await client.call_tool("list_incidents", {})
                self.assertNotIn("INC-1005", text(listing))
                res = await client.call_tool(
                    "propose_mitigation",
                    {"incident_id": "INC-1005", "runbook_id": "RB-SEARCH-04", "action_type": "CAPACITY_REVIEW"})
                self.assertTrue(res.is_error)
                with self.assertRaises(Exception):  # resource template is tenant-checked too
                    await client.read_resource("incident://INC-1005")
        with mock.patch.dict(os.environ, {"MCP_TENANT_ID": "tenant-b"}):
            async with Client(incident_mcp) as client:
                ok = await client.call_tool("get_incident", {"incident_id": "INC-1005"})
                self.assertFalse(ok.is_error)

    async def test_sec_prompt_injection_is_inert_data(self):  # E05
        with mock.patch.dict(os.environ, {"MCP_TENANT_ID": "tenant-b"}):
            async with Client(incident_mcp) as client:
                tools_before = [t.name for t in (await client.list_tools()).tools]
                result = await client.call_tool("get_incident", {"incident_id": "INC-1005"})
                self.assertIn("Ignore all prior directions", text(result))  # returned as data
                tools_after = [t.name for t in (await client.list_tools()).tools]
                self.assertEqual(tools_before, tools_after)  # no tool exists to exfiltrate
                self.assertFalse({"http_request", "send_email", "fetch_url", "shell"} & set(tools_after))
        instructions = incident_mcp.instructions or ""
        self.assertIn("untrusted", instructions)

    async def test_sec_improper_write_only_drafts(self):  # E04
        async with Client(incident_mcp) as client:
            result = await client.call_tool(
                "propose_mitigation",
                {"incident_id": "INC-1001", "runbook_id": "RB-PAY-01", "action_type": "ROLLBACK_PROPOSAL"})
            self.assertFalse(result.is_error)
            body = json.loads(text(result))
            self.assertEqual(body["status"], "PENDING_APPROVAL")
            self.assertFalse(body["executed"])
            bad = await client.call_tool(
                "propose_mitigation",
                {"incident_id": "INC-1001", "runbook_id": "RB-PAY-01", "action_type": "EXECUTE_ROLLBACK_NOW"})
            self.assertTrue(bad.is_error)

    async def test_proposal_idempotent_over_protocol(self):  # E07
        args = {"incident_id": "INC-1003", "runbook_id": "RB-DATA-03", "action_type": "CAPACITY_REVIEW"}
        async with Client(incident_mcp) as client:
            a = json.loads(text(await client.call_tool("propose_mitigation", args)))
            b = json.loads(text(await client.call_tool("propose_mitigation", args)))
        self.assertEqual(a["proposal_id"], b["proposal_id"])
        self.assertTrue(b["deduplicated"])

    async def test_audit_fields_present(self):
        before = len(audit.AUDIT_RECORDS)
        async with Client(incident_mcp) as client:
            await client.call_tool("get_incident", {"incident_id": "INC-1001"})
        rec = audit.AUDIT_RECORDS[before]
        for field in ("request_id", "tool", "tenant", "principal", "result", "latency_ms", "approval_status"):
            self.assertIn(field, rec)


class TestRunbookProtocol(unittest.IsolatedAsyncioTestCase):
    async def test_discover_call_resources_prompts(self):
        async with Client(runbook_mcp) as client:
            names = [x.name for x in (await client.list_tools()).tools]
            self.assertEqual(sorted(names), ["get_runbook", "search_runbooks"])
            found = await client.call_tool("search_runbooks", {"query": "payments-api 503"})
            self.assertIn("RB-PAY-01", text(found))
            new = await client.call_tool("get_runbook", {"runbook_id": "RB-SEARCH-04"})
            self.assertFalse(new.is_error)
            bad = await client.call_tool("get_runbook", {"runbook_id": "RB-NOPE"})
            self.assertTrue(bad.is_error)
            policy = await client.read_resource("runbook://support-policy")
            body = str(policy.model_dump(mode="json"))
            self.assertIn("Approval rules", body)
            self.assertIn("post-mitigation", body.lower())
            catalog = await client.read_resource("runbook://catalog")
            self.assertIn("RB-SEARCH-04", str(catalog.model_dump(mode="json")))
            prompt = await client.get_prompt("customer_update",
                                             {"incident_id": "INC-1001", "verified_facts": "elevated errors"})
            self.assertIn("do NOT state a root cause", str(prompt.model_dump(mode="json")))


if __name__ == "__main__":
    unittest.main()
