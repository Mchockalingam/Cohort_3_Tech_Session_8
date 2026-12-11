"""Draft-only mitigation proposals (Homework Task C). Pure logic, no MCP dependency.

Nothing here touches infrastructure. A proposal is a record whose status can only be
moved by the separate approval path in approval_policy.py, which is NOT an MCP tool and
is never reachable by the model.
"""
from __future__ import annotations

import hashlib
from typing import Any

from incident_data import get_incident_record
from runbook_data import get_runbook_record

ALLOWED_ACTIONS: dict[str, dict[str, str]] = {
    "ROLLBACK_PROPOSAL": {"risk": "HIGH", "required_approval_role": "incident-commander"},
    "CAPACITY_REVIEW": {"risk": "MEDIUM", "required_approval_role": "service-owner"},
    "TRAFFIC_SHAPING_REVIEW": {"risk": "MEDIUM", "required_approval_role": "network-change-board"},
}

# In-memory fictional proposal store keyed by proposal_id (process lifetime only).
PROPOSALS: dict[str, dict[str, Any]] = {}


def idempotency_key(tenant_id: str, incident_id: str, runbook_id: str, action_type: str) -> str:
    raw = "|".join([tenant_id, incident_id, runbook_id, action_type])
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def propose_mitigation(incident_id: str, runbook_id: str, action_type: str, tenant_id: str) -> dict[str, Any]:
    """Create (or idempotently return) a PENDING_APPROVAL draft proposal."""
    action = action_type.strip().upper() if isinstance(action_type, str) else ""
    if action not in ALLOWED_ACTIONS:
        raise ValueError(f"action_type must be one of {sorted(ALLOWED_ACTIONS)}")
    incident = get_incident_record(incident_id, tenant_id)  # tenant check enforced here
    runbook = get_runbook_record(runbook_id)
    key = idempotency_key(tenant_id, incident["id"], runbook["id"], action)
    proposal_id = f"PRP-{key}"
    if proposal_id in PROPOSALS:
        return {**PROPOSALS[proposal_id], "deduplicated": True}
    meta = ALLOWED_ACTIONS[action]
    proposal = {
        "proposal_id": proposal_id, "idempotency_key": key,
        "incident_id": incident["id"], "runbook_id": runbook["id"], "tenant_id": tenant_id,
        "action_type": action, "risk": meta["risk"],
        "required_approval_role": meta["required_approval_role"],
        "status": "PENDING_APPROVAL", "executed": False,
        "verification_plan": [
            "Confirm error ratio and p99 latency return to baseline for 30 minutes.",
            f"Check runbook {runbook['id']} metrics: {runbook['mitigation'][-1]}",
            "Record verification evidence on the incident before closure.",
        ],
        "notice": "DRAFT ONLY. Nothing has been executed. Human approval is required.",
        "deduplicated": False,
    }
    PROPOSALS[proposal_id] = proposal
    return dict(proposal)
