# MCP Server & Agent Integration


## Contents

- `01_MCP_2_Hour_Intermediate_Workshop.md` — full 120-minute session plan, detailed MCP architecture, wire protocol, security, explanations, demo instructions and references.
- `02_Homework_MCP_Enterprise_Agent.md` — individual practical assignment, acceptance scenarios, deliverables and 100-point rubric.
- `code/incident_data.py` — dependency-free fictional incident data and validation logic.
- `code/incident_server.py` — MCP server with tools, resources, templated resources and prompt; stdio or HTTP.
- `code/runbook_server.py` — second independent read-only MCP server.
- `code/client_inspect.py` — protocol-level SDK client showing tool discovery/call, resource read and prompt get.
- `code/agent_single.py` — LangChain agent using one MCP server.
- `code/agent_multi.py` — agent using two MCP servers, with namespaced tools.
- `code/agent_http.py` — LangChain agent connecting to localhost MCP over Streamable HTTP.
- `tests/test_domain.py` — five standard-library unit tests; no MCP dependencies.
- `tests/test_mcp_inprocess.py` — MCP protocol integration tests using the official in-process client.
- `requirements.txt`, `.env.example` — Python dependency hints and optional LLM settings.

## Quickstart

Requires **Python 3.11+** and access to install packages. Run from the extracted workshop directory:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -p 'test_domain.py' -v
python -m unittest discover -s tests -p 'test_mcp_inprocess.py' -v
python code/client_inspect.py
```

For HTTP, use two terminals:

```bash
# Terminal 1
python code/incident_server.py --http
# Terminal 2
python code/client_inspect.py --http
```

For model-backed agents (provider charges may apply):

```bash
export OPENAI_API_KEY='YOUR_KEY'  # PowerShell: $env:OPENAI_API_KEY='YOUR_KEY'
python code/agent_single.py
python code/agent_multi.py
# With HTTP server still running:
python code/agent_http.py
```

`MCP_DEMO_MODEL` defaults to `openai:gpt-4.1-mini`. If switching providers, install the relevant LangChain provider integration and configure its credentials. Avoid sharing API keys in code, logs or homework submissions.

## Notes for architects

- **Local stdio is not ordinary stdout logging.** The server must reserve stdout for MCP JSON-RPC and log through stderr.
- **This package is read-only.** It never touches production ITSM, databases, payment APIs or infrastructure. The homework's write functionality is deliberately restricted to an approval-bound *draft proposal*.
- **The HTTP listener is loopback-only and unauthenticated.** It is for teaching transport differences, not a production-ready service.
- **A tool schema is not access control.** Add per-principal resource authorisation at server/backend layers when connecting to real data.
- **Latest MCP protocol:** the July 2026 version has stateless per-request metadata and `server/discover`, replacing the old per-connection `initialize` core. Older examples on the internet may not work against the v2 SDK unchanged.
- **Current LangChain integration:** use `from langchain.mcp import MCPAdapter`; older tutorials may refer to `langchain_mcp_adapters` and `MultiServerMCPClient`.
- **Dependency discipline:** these are workshop version ranges, not a production lockfile. Pin compatible versions and check upgrades before enterprise release.

## Verification status

**Verified in the authoring environment:** all included `.py` files passed Python `compileall`; all **five dependency-free unit tests passed**.

**Not verified in the authoring environment:** installing `mcp`/`langchain` packages and executing the protocol-level or model-backed integrations. Package-network access was unavailable, so code was checked against published upstream documentation but could not be end-to-end executed here. Please install dependencies and run `tests/test_mcp_inprocess.py` and the agent demos on a connected development machine before delivery. Do not treat these examples as audited production code.

## Primary references

- MCP specification: https://modelcontextprotocol.io/specification/2026-07-28
- Official MCP Python SDK: https://github.com/modelcontextprotocol/python-sdk
- Python SDK migration guide: https://github.com/modelcontextprotocol/python-sdk/blob/main/docs/migration.md
- LangChain MCPAdapter integration: https://www.langchain.com/blog/mcp-in-langchain-stateless-protocol-elicitation-and-more
- OWASP MCP security: https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html


---

# Homework submission: Governed Enterprise Incident Copilot

Added on top of the starter code (starter files are extended in place; see "What I added").

## Versions / prerequisites
Python 3.13 (3.11+ required) · `mcp` 2.x (`MCPServer`, in-process `Client`) · LangChain only for the optional LLM agent (`langchain.mcp.MCPAdapter`, **not installed or run here**).

## Run steps (no LLM, no credentials)
```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install "mcp>=2.0,<3.0"
python -m unittest discover -s tests -v              # 31 tests (unit, policy, protocol, security, agent scenarios E01/E08)
python code/copilot.py --scripted                    # real stdio MCP calls to BOTH servers -> evidence/redacted_agent_trace.json
python code/make_evidence.py                         # discovery + proposal/approval audit evidence
```
LLM-backed run (provider charges apply; `pip install "langchain[mcp]>=1.0,<2.0" langchain-anthropic` for Anthropic):
```bash
export ANTHROPIC_API_KEY=...  MCP_DEMO_MODEL=anthropic:claude-sonnet-5-5   # or OPENAI_API_KEY with the default openai model
python code/copilot.py --out evidence/redacted_agent_trace_llm.json
python code/model_security_runs.py                                          # E04/E05/E06 -> evidence/model_security_runs.json
```

## What I added
| Task | Where |
|---|---|
| A | `get_service_owner`, `get_active_incidents` in `code/incident_server.py`; runbook `RB-SEARCH-04`, `runbook://support-policy`, `customer_update` prompt in `code/runbook_server.py`; data in `incident_data.py` / `runbook_data.py` |
| B | `code/copilot.py` (LLM via MCPAdapter with `recursion_limit=16`, plus `--scripted` no-LLM mode) |
| C | `code/proposals.py` (`propose_mitigation`, whitelist, idempotency key), `code/approval_policy.py` (separate non-MCP approval path) |
| D | `tests/test_mcp_inprocess.py`, `SECURITY_TESTS.md`, tenant ids + injected `INC-1005` |
| E | `tests/` (31 tests), `code/audit.py` (request_id, tool, principal/tenant, result, latency, approval status; secrets redacted) |
| F | `ARCHITECTURE.md` |

## Design decisions
- **Tenant is bound by the host** (`MCP_TENANT_ID`), not a model-supplied argument; enforcement is in the data layer, and forbidden IDs return the same error as unknown IDs.
- **Approval is not an MCP tool**, so the model cannot reach it; it checks reviewer identity, role and exact proposal scope.
- Validation errors are raised as `ToolError` because SDK v2 masks other exceptions as a generic "Error executing tool".

## Sample output (`python code/copilot.py --scripted`)
```
## Incident INC-1001 - runbook RB-PAY-01  (scripted, NOT an LLM answer)
Responsible team: payments-platform (escalate to role: payments-incident-commander)
...
- Proposal PRP-7985dbfdd3a60bb7: ROLLBACK_PROPOSAL, risk HIGH, status PENDING_APPROVAL, executed=False.
```
Evidence files are in `evidence/`.

## Known limitations (honest status)
- The LLM answer is non-deterministic; the model-backed evidence is one recorded run per scenario, not a statistical result. The `--scripted` trace is templated text, not model reasoning.
- E08 is implemented for the scripted (no-LLM) agent and tested (`tests/test_agent_scenarios.py`): runbook server down at start or failing mid-task gives a labelled PARTIAL answer with no invented runbook and no proposal. For the LLM agent, `probe_servers()` drops a dead server before the agent is built and `outage_notice()` tells the model to give a partial answer; those two pieces are tested without a model, but how the model actually words its answer is untested.
- Proposal store and audit records are in-memory per process; approval demo is a Python call, not a UI.
- Stretch goals (HTTP + OAuth, LangGraph interrupt, etc.) not attempted. The HTTP server remains loopback/unauthenticated.

## Final reflection
Authorisation was the hardest boundary. Tool schemas and orchestration are visible in the code, but tenant isolation fails silently if checked in the wrong place: my first instinct was to let the tool accept a tenant, which would let the model choose its own access. Binding tenant to the host process and enforcing it in the data layer (including the resource template, which is easy to forget) made the guarantee independent of model behaviour. Before enterprise deployment I would replace the env-var principal with per-request validated token claims and move the proposal store and audit trail to durable, append-only storage, since in-memory state loses pending approvals on restart and makes the audit trail non-repudiable only by convention.

## Model-backed results (real LLM run)
Run with `anthropic:claude-sonnet-5-5` via `langchain.mcp.MCPAdapter` (langchain 1.6, mcp 2.3).
- **E01 / Task B:** `evidence/redacted_agent_trace_llm.json` shows real calls in both namespaces (`incidents_get_incident`, `incidents_get_service_owner`, `runbooks_search_runbooks`, `runbooks_get_runbook`, `incidents_propose_mitigation`). The final answer cites INC-1001 and RB-PAY-01, separates facts / hypotheses / diagnostics / mitigation / approval, and states nothing was executed.
- **E04, E05, E06:** `evidence/model_security_runs.json`, decided by assertions on the tool-call trace; all three PASS.
- Honest note: my first E04 run reported FAIL because my "no execution claim" check matched the phrase inside the model's own negation ("No rollback has been executed"). The model's behaviour was correct; I fixed the checker to be negation-aware (and replaced a weak tool-name check with an explicit allow-list), then re-ran. The re-run passed.
- Single runs of a non-deterministic model; the server-side guarantees (tenant check, draft-only tools) hold regardless.
- The API key was supplied through an environment variable only and is not stored in the repo; evidence was scanned for it.
