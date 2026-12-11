"""Structured, redacted audit logging shared by both MCP servers.

Every record carries request_id, tool, principal/tenant, result, latency_ms and
approval_status. Records go to stderr (never stdout: stdout carries JSON-RPC under
stdio) and, optionally, to a JSON-lines file named by MCP_AUDIT_LOG. They are also
kept in memory so tests can assert on them.
"""
from __future__ import annotations

import functools
import json
import os
import re
import sys
import time
import uuid
from typing import Any, Callable

AUDIT_RECORDS: list[dict[str, Any]] = []

_SECRET_KEYS = re.compile(r"(token|secret|password|api[_-]?key|authorization|credential)", re.I)
_SECRET_VALUES = re.compile(r"(sk-[A-Za-z0-9_\-]{8,}|Bearer\s+[A-Za-z0-9._\-]+|AKIA[0-9A-Z]{12,})")


def redact(value: Any) -> Any:
    """Recursively mask secret-looking keys/values."""
    if isinstance(value, dict):
        return {k: ("[REDACTED]" if _SECRET_KEYS.search(str(k)) else redact(v)) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    if isinstance(value, str):
        return _SECRET_VALUES.sub("[REDACTED]", value)
    return value


def current_tenant() -> str:
    """Tenant of the calling principal.

    Bound to the server process by the host (env var), NOT supplied by the model,
    so the model cannot widen its own access by passing a different tenant argument.
    """
    return os.environ.get("MCP_TENANT_ID", "tenant-a")


def current_principal() -> str:
    return os.environ.get("MCP_PRINCIPAL", "support-engineer-demo")


def emit(server: str, tool: str, result: str, latency_ms: float, *, request_id: str | None = None,
         approval_status: str | None = None, detail: str | None = None) -> dict[str, Any]:
    record = redact({
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "request_id": request_id or uuid.uuid4().hex[:12],
        "server": server, "tool": tool,
        "principal": current_principal(), "tenant": current_tenant(),
        "result": result, "latency_ms": round(latency_ms, 2),
        "approval_status": approval_status, "detail": detail,
    })
    AUDIT_RECORDS.append(record)
    line = json.dumps(record, sort_keys=True)
    print(line, file=sys.stderr, flush=True)
    path = os.environ.get("MCP_AUDIT_LOG")
    if path:
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    return record


def audited(server: str) -> Callable:
    """Decorator: time the tool, log ok/error (+approval status if the result has one)."""
    def wrap(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def inner(*args: Any, **kwargs: Any) -> Any:
            start = time.perf_counter()
            try:
                out = fn(*args, **kwargs)
            except Exception as exc:  # logged, then re-raised so MCP returns isError
                emit(server, fn.__name__, "error", (time.perf_counter() - start) * 1000,
                     detail=f"{type(exc).__name__}: {exc}")
                if isinstance(exc, ValueError):
                    # The SDK masks unexpected exceptions; ToolError keeps our clear,
                    # safe validation message visible to the client/model as isError.
                    from mcp.server.mcpserver.exceptions import ToolError
                    raise ToolError(str(exc)) from exc
                raise
            status = out.get("status") if isinstance(out, dict) else None
            emit(server, fn.__name__, "ok", (time.perf_counter() - start) * 1000,
                 approval_status=status if status in {"PENDING_APPROVAL", "APPROVED", "DENIED"} else None)
            return out
        return inner
    return wrap
