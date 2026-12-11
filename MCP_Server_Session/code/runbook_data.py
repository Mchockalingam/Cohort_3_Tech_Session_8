"""Fictional runbooks + support policy: pure data, no MCP dependency."""
from __future__ import annotations

from typing import Any

MAX_SEARCH_RESULTS = 5

RUNBOOKS: dict[str, dict[str, Any]] = {
    "RB-PAY-01": {
        "id": "RB-PAY-01", "title": "Payment API elevated 5xx and connection saturation",
        "tags": ["payments-api", "HTTP 503", "database", "connection saturation"],
        "diagnostics": [
            "Compare error ratio and latency by deployment version and region.",
            "Inspect database pool saturation, open connections and query timeouts.",
            "Correlate symptoms to recent change ID and dependency telemetry.",
        ],
        "mitigation": [
            "Stage a rollback proposal for the incident commander to approve.",
            "After approval, roll back safely or reduce traffic to unhealthy shard.",
            "Monitor error ratio, p99 latency and database pool metrics post-change.",
        ],
        "risk": "Rollback or traffic changes are production actions requiring approval.",
    },
    "RB-ID-02": {
        "id": "RB-ID-02", "title": "Identity token refresh timeouts",
        "tags": ["identity-service", "token", "cache", "timeout"],
        "diagnostics": [
            "Compare token refresh timeout rates by platform and region.",
            "Check cache hit rate, eviction volume and upstream latency.",
            "Validate whether retry bursts amplify load.",
        ],
        "mitigation": [
            "Propose safe cache parameter changes for human review.",
            "Validate rate limiting and client retry backoff in staging.",
        ],
        "risk": "Identity changes can lock out users; require change approval and rollback plan.",
    },
    "RB-DATA-03": {
        "id": "RB-DATA-03", "title": "Data pipeline worker queue backlog",
        "tags": ["data-pipeline", "queue", "worker", "ingestion"],
        "diagnostics": [
            "Inspect oldest message age, queue depth and worker concurrency.",
            "Compare retry and dead-letter rates by batch identifier.",
        ],
        "mitigation": ["Propose replay after idempotency assessment and operator approval."],
        "risk": "Uncontrolled replays can duplicate events; require idempotency verification.",
    },
    # --- Homework Task A: new runbook for a new fictional service / failure mode ---
    "RB-SEARCH-04": {
        "id": "RB-SEARCH-04", "title": "Search service stale index and replication lag",
        "tags": ["search-service", "stale index", "replication lag", "index", "search"],
        "diagnostics": [
            "Compare primary-vs-replica index version and replication lag by region.",
            "Check indexer queue depth and last successful index commit time.",
            "Confirm whether the lag began after change CHG-211 or an index rebuild.",
        ],
        "mitigation": [
            "Propose a capacity review for indexer workers; do not resize without approval.",
            "Propose a controlled re-sync of lagging replicas after verifying index integrity.",
            "Monitor replication lag, index freshness and query error rate post-change.",
        ],
        "risk": "Forced re-index can spike load and degrade search for all tenants; require approval.",
    },
}

SUPPORT_POLICY = """\
SUPPORT POLICY (fictional training policy)

Approval rules
- No production change may be executed by the assistant. It may only create DRAFT proposals.
- ROLLBACK_PROPOSAL requires approval by the incident-commander role.
- CAPACITY_REVIEW requires approval by the service-owner role.
- TRAFFIC_SHAPING_REVIEW requires approval by the network-change-board role.
- Approval must come from a separate, authenticated human path and cover the exact
  proposal_id, incident_id, runbook_id and action_type.

Allowed diagnostic actions (read-only)
- Read dashboards and metrics, compare versions/regions, inspect pool and queue depth,
  read logs with sensitive fields masked, correlate with change records.

Required post-mitigation verification
- Confirm error ratio and p99 latency return to baseline for at least 30 minutes.
- Confirm the service-specific saturation/lag metric from the runbook is healthy.
- Record verification evidence on the incident before closing it.
"""


def get_runbook_record(runbook_id: str) -> dict[str, Any]:
    if not isinstance(runbook_id, str) or not runbook_id.strip():
        raise ValueError("runbook_id must be a non-empty string such as RB-PAY-01.")
    key = runbook_id.strip().upper()
    if key not in RUNBOOKS:
        raise ValueError(f"Unknown runbook ID: {key}. Available: {sorted(RUNBOOKS)}")
    return dict(RUNBOOKS[key])


def search_runbook_records(query: str) -> list[dict[str, Any]]:
    if not isinstance(query, str):
        raise ValueError("query must be a string.")
    if len(query) > 200:
        raise ValueError("query is too long (max 200 characters).")
    query_tokens = {t for t in query.lower().replace("-", " ").split() if len(t) >= 2}
    if not query_tokens:
        raise ValueError("Enter at least one keyword or service name.")
    matches: list[tuple[int, dict[str, Any]]] = []
    for rb in RUNBOOKS.values():
        haystack = " ".join([rb["title"], *rb["tags"]]).lower().replace("-", " ")
        score = sum(token in haystack for token in query_tokens)
        if score:
            matches.append((score, {"id": rb["id"], "title": rb["title"], "score": score, "risk": rb["risk"]}))
    ranked = [rb for _, rb in sorted(matches, key=lambda item: (-item[0], item[1]["id"]))]
    return ranked[:MAX_SEARCH_RESULTS]
