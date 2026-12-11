"""Regenerate evidence/ files that need no LLM: discovered tools + proposal/approval audit demo."""
import asyncio, json, sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
EVID = BASE.parent / "evidence"
EVID.mkdir(exist_ok=True)

from mcp import Client  # noqa: E402
import approval_policy, audit  # noqa: E402
from incident_server import mcp as inc  # noqa: E402
from runbook_server import mcp as rb  # noqa: E402


async def main() -> None:
    lines = []
    for name, srv in (("incidents", inc), ("runbooks", rb)):
        async with Client(srv) as c:
            lines.append(f"== {name} server ==")
            for t in (await c.list_tools()).tools:
                lines.append(f"tool: {t.name} - {(t.description or '')[:110]}")
            for r in (await c.list_resources()).resources:
                lines.append(f"resource: {r.uri}")
            for r in (await c.list_resource_templates()).resource_templates:
                lines.append(f"resource template: {r.uri_template}")
            for p in (await c.list_prompts()).prompts:
                lines.append(f"prompt: {p.name}")
    (EVID / "discovered_tools.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    start = len(audit.AUDIT_RECORDS)
    args = {"incident_id": "INC-1001", "runbook_id": "RB-PAY-01", "action_type": "ROLLBACK_PROPOSAL"}
    async with Client(inc) as c:
        first = (await c.call_tool("propose_mitigation", args)).model_dump(mode="json")["structured_content"]
        again = (await c.call_tool("propose_mitigation", args)).model_dump(mode="json")["structured_content"]
    scope = dict(incident_id="INC-1001", runbook_id="RB-PAY-01", action_type="ROLLBACK_PROPOSAL")
    denied = approval_policy.approve(first["proposal_id"], "reviewer-owner-01", **scope)   # wrong role
    approved = approval_policy.approve(first["proposal_id"], "reviewer-ic-01", **scope)    # right role
    out = {"proposed": first, "retry_deduplicated": again["deduplicated"],
           "unauthorised_attempt": denied, "authorised_approval_fictional_record_only": approved,
           "audit": audit.AUDIT_RECORDS[start:]}
    (EVID / "approved_or_pending_proposal.json").write_text(json.dumps(out, indent=2), encoding="utf-8")


asyncio.run(main())
