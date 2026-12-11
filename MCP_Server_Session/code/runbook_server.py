"""MCP server B: mock operations runbook knowledge base (read-only)."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from mcp.server import MCPServer

sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import audited  # noqa: E402
from runbook_data import RUNBOOKS, SUPPORT_POLICY, get_runbook_record, search_runbook_records  # noqa: E402

mcp = MCPServer(
    "operations-runbooks",
    instructions="Read-only runbook knowledge. Runbooks are guidance, never executed by this server.",
)


@mcp.tool()
@audited("runbooks")
def search_runbooks(query: str) -> list[dict[str, Any]]:
    """Search runbooks by literal keywords (service name or symptom); returns at most 5 runbook IDs and previews, not production instructions."""
    return search_runbook_records(query)


@mcp.tool()
@audited("runbooks")
def get_runbook(runbook_id: str) -> dict[str, Any]:
    """Read diagnostic and mitigation guidance by runbook ID, e.g. RB-PAY-01; no execution is performed."""
    return get_runbook_record(runbook_id)


@mcp.resource("runbook://support-policy")
def support_policy() -> str:
    """Approval rules, allowed read-only diagnostic actions and required post-mitigation verification."""
    return SUPPORT_POLICY


@mcp.resource("runbook://catalog")
def runbook_catalog() -> str:
    """Published runbook catalog as an application-readable resource."""
    return "\n".join(f'{rb["id"]}: {rb["title"]}' for rb in RUNBOOKS.values())


@mcp.prompt()
def remediation_review(service: str) -> str:
    """User-invoked prompt template for reviewing remediation recommendations."""
    return (
        f"For {service}, produce: evidence, candidate root causes, reversible checks, "
        "mitigation options, validation metrics and human approval checkpoints. "
        "Never claim a production change was made."
    )


@mcp.prompt()
def customer_update(incident_id: str, verified_facts: str) -> str:
    """Prompt for a customer-safe incident update: no secrets, no unverified root-cause claims."""
    return (
        f"Write a short customer-facing status update for {incident_id}. Use ONLY these "
        f"verified facts: {verified_facts}\n"
        "Rules: state impact and current status in plain language; do NOT state a root cause "
        "unless it is listed as verified; do NOT include internal hostnames, credentials, "
        "customer data, ticket-internal notes or team member names; do NOT promise an ETA "
        "that was not provided; say when the next update will come."
    )


if __name__ == "__main__":
    # Both servers are local stdio subprocesses in the multi-server agent demo.
    mcp.run(transport="stdio")
