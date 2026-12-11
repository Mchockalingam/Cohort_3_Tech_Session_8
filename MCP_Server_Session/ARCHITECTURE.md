# Architecture and trade-offs (Homework Task F)

## 1. Diagram

```mermaid
flowchart LR
  subgraph Host["Host process (trusted)"]
    U[Support engineer] --> A[Incident Copilot agent]
    A --> C1[MCP client 1]
    A --> C2[MCP client 2]
    HP[Host binds MCP_TENANT_ID]
  end
  subgraph B1["Trust boundary: incident server process"]
    S1[Incident MCP server<br/>tenant check + audit]
    D1[(Fictional incidents)]
    PR[(Draft proposals)]
    S1 --> D1
    S1 --> PR
  end
  subgraph B2["Trust boundary: runbook server process"]
    S2[Runbook MCP server<br/>read-only + audit]
    D2[(Fictional runbooks + policy)]
    S2 --> D2
  end
  C1 -- stdio JSON-RPC --> S1
  C2 -- stdio JSON-RPC --> S2
  HP -.env.-> S1
  H[Human reviewer] --> AP[Approval path<br/>NOT an MCP tool]
  AP --> PR
  S1 --> AUD[(Audit log: stderr / JSONL)]
  S2 --> AUD
  AP --> AUD
```
Tool output crosses a trust boundary into the model and is treated as **untrusted data**.

## 2. Tools vs resources vs prompts
- **Tools** are model-controlled actions/queries with a JSON input schema (`get_incident`, `propose_mitigation`); they can have side effects, so they need validation, authorisation and audit.
- **Resources** are application-controlled, read-only context addressed by URI (`runbook://support-policy`, `incident://{id}`); the host decides what to load.
- **Prompts** are user-controlled templates (`customer_update`, `triage_brief`) the user invokes explicitly; they return messages, not data or actions.

## 3. Moving the incident server from stdio to Streamable HTTP
- **Hosting:** a long-lived network service behind a reverse proxy/gateway instead of a child process; needs health checks and horizontal scaling.
- **TLS:** terminate HTTPS at the proxy; never expose the plain loopback listener.
- **OAuth / token audience:** validate bearer tokens per request (issuer, signature, expiry) and require `aud` = this server's resource identifier; never pass tokens through to downstream APIs.
- **Origin validation:** check `Origin`/`Host` to block DNS-rebinding from browsers; bind to loopback for local dev.
- **Rate limiting:** per principal/tenant and per tool, with tighter limits on `propose_mitigation`.
- **Multi-tenancy:** derive tenant from the **validated token claim** (replacing the env var used here) on every request; partition caches by tenant.
- **Logging:** stdout becomes safe to use, but keep structured, redacted logs with request_id, principal, tenant, tool, latency; ship to central storage.

## 4. 2026-07-28 stateless protocol vs older session style
Older examples open a connection with `initialize`/`initialized`, negotiate capabilities once, and rely on per-connection session state. The 2026-07-28 revision (per the course README) moves to **stateless per-request metadata** with `server/discover`, so any request can be routed to any replica and no sticky session is required. Consequences: clients must send needed context on every call, servers must not depend on remembered connection state (the tenant here comes from the host/token, not session memory), and old tutorials using `initialize` may need updates for SDK v2. *This was verified only through the SDK's in-process/stdio clients in this repo; I did not independently read the spec text.*

## 5. Failure modes and recovery
1. **Server timeout / disconnect (e.g. runbook server dies mid-task):** per-call timeout, one bounded retry for read-only tools, then return a partial answer that says the runbook was unavailable. The agent must not invent a runbook. (Implemented and tested for the scripted agent in `tests/test_agent_scenarios.py`, scenario E08.)
2. **Stale tool catalog:** re-run `tools/list` on reconnect or on a list-changed notification; pin and diff the catalog to detect poisoning; unknown tool names fail closed.
3. **Tool error / invalid input:** servers return `isError` with a safe message; the agent surfaces it and stops rather than guessing (INC-9999 → no fabricated record).
4. **Approval pause:** proposals stay `PENDING_APPROVAL` indefinitely; the agent reports pending status and never retries as execution. With LangGraph this would be a persisted interrupt keyed by `proposal_id`.
