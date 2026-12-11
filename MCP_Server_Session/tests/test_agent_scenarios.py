"""Agent integration scenarios WITHOUT an LLM (deterministic scripted copilot, real stdio MCP calls).

E01: both servers are used. E08: runbook server unavailable -> controlled partial answer.
These spawn server subprocesses, so they take a few seconds.
"""
import asyncio
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "code"))

import copilot  # noqa: E402


class TestScriptedAgent(unittest.TestCase):
    def test_e01_uses_both_servers_and_cites_ids(self):
        out = json.loads(asyncio.run(copilot.run_scripted("tenant-a")))
        tools = [t["tool"] for t in out["trace"] if "tool" in t]
        self.assertTrue(any(t.startswith("incidents.") for t in tools))
        self.assertTrue(any(t.startswith("runbooks.") for t in tools))
        self.assertFalse(out["partial"])
        self.assertIn("INC-1001", out["final"])
        self.assertIn("RB-PAY-01", out["final"])
        self.assertIn("executed=False", out["final"])

    def test_e08_runbook_server_down_gives_partial_answer(self):
        missing = str(Path(__file__).parent / "does_not_exist_runbook_server.py")
        out = json.loads(asyncio.run(copilot.run_scripted("tenant-a", runbook_script=missing)))
        self.assertTrue(out["partial"])
        self.assertIn("PARTIAL ANSWER", out["final"])
        self.assertIn("UNAVAILABLE", out["final"])
        self.assertNotIn("RB-PAY-01", out["final"])  # no invented/unsourced runbook
        self.assertFalse(any(t.get("tool") == "incidents.propose_mitigation" for t in out["trace"]))
        self.assertTrue(any(t.get("server") == "runbooks" and "error" in t for t in out["trace"]))


class TestLlmAgentOutageHandling(unittest.TestCase):
    """E08 for the LLM agent: the model-independent part (probe + prompt notice) is tested here."""

    def test_probe_drops_dead_server_and_keeps_healthy_one(self):
        servers = copilot._servers("tenant-a")
        servers["runbooks"] = {**servers["runbooks"], "args": [str(Path(__file__).parent / "missing.py")]}
        healthy, down = asyncio.run(copilot.probe_servers(servers))
        self.assertEqual(down, ["runbooks"])
        self.assertEqual(list(healthy), ["incidents"])

    def test_notice_forbids_inventing_runbooks(self):
        self.assertEqual(copilot.outage_notice([]), "")
        notice = copilot.outage_notice(["runbooks"])
        self.assertIn("UNAVAILABLE", notice)
        self.assertIn("do NOT invent", notice)


if __name__ == "__main__":
    unittest.main()
