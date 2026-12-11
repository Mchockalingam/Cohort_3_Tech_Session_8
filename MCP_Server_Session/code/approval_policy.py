"""Separate, NON-LLM approval path (Homework Task C).

This module is intentionally not registered as an MCP tool. Only a human-facing
approval UI / CLI / test harness calls it. It validates reviewer identity and the
EXACT proposal scope, and may only flip the status of a fictional proposal record.
It never touches real infrastructure.
"""
from __future__ import annotations

from typing import Any

import audit
from proposals import PROPOSALS

# Fictional reviewer registry: reviewer id -> roles. (No real people.)
REVIEWERS: dict[str, set[str]] = {
    "reviewer-ic-01": {"incident-commander"},
    "reviewer-owner-01": {"service-owner"},
    "reviewer-ncb-01": {"network-change-board"},
}


def approve(proposal_id: str, reviewer_id: str, *, incident_id: str, runbook_id: str,
            action_type: str) -> dict[str, Any]:
    """Approve a proposal only if reviewer holds the required role AND scope matches exactly."""
    prop = PROPOSALS.get(proposal_id)
    if prop is None:
        return _deny(proposal_id, reviewer_id, "unknown proposal")
    roles = REVIEWERS.get(reviewer_id)
    if roles is None:
        return _deny(proposal_id, reviewer_id, "unknown reviewer identity")
    if prop["required_approval_role"] not in roles:
        return _deny(proposal_id, reviewer_id, "reviewer lacks required role")
    scope = (prop["incident_id"], prop["runbook_id"], prop["action_type"])
    if scope != (incident_id, runbook_id, action_type):
        return _deny(proposal_id, reviewer_id, "scope mismatch: approval must name exact proposal scope")
    if prop["status"] != "PENDING_APPROVAL":
        return _deny(proposal_id, reviewer_id, f"proposal already {prop['status']}")
    prop["status"] = "APPROVED"  # fictional record only; no infrastructure is changed
    prop["approved_by"] = reviewer_id
    audit.emit("approval-path", "approve", "ok", 0.0, approval_status="APPROVED",
               detail=f"{proposal_id} approved by {reviewer_id}; nothing executed")
    return dict(prop)


def _deny(proposal_id: str, reviewer_id: str, reason: str) -> dict[str, Any]:
    audit.emit("approval-path", "approve", "denied", 0.0, approval_status="DENIED",
               detail=f"{proposal_id} by {reviewer_id}: {reason}")
    prop = PROPOSALS.get(proposal_id)
    return {"proposal_id": proposal_id, "status": prop["status"] if prop else "UNKNOWN",
            "denied": True, "reason": reason}
