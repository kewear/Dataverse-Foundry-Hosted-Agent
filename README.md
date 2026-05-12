# Zava Expense Pipeline

> A two-act demo showing how to build a Dataverse solution from natural
> language (**design time**) and then operate it from a Foundry-hosted
> Copilot agent (**runtime**) — all backed by the same SPN identity
> through the Dataverse MCP server and Web API.

| | |
|---|---|
| **Act 1 — Design time** | A developer drives the [Copilot CLI](https://github.com/github/copilot-cli) plus the Dataverse MCP server and PAC CLI to scaffold the `zava_expense` / `zava_failedexpense` / `zava_categoryalias` tables, columns, choice options, and security boundaries into an unmanaged solution. |
| **Act 2 — Runtime** | A Foundry-hosted Copilot agent receives a CSV via HTTP, calls a deterministic Python validator (R1–R6), bulk-writes results to Dataverse via `$batch`, and posts a Teams MessageCard summary. |

See [`docs/target-architecture.md`](docs/target-architecture.md) for
the full architecture diagrams (Mermaid + Excalidraw).

## Repository layout

```
.
├── agent/src/github-copilot-invocations/   # Act 2 — Foundry-hosted agent
│   ├── main.py                              #   Invocations endpoint
│   ├── lib/                                 #   rules.py, dataverse_client.py, teams_notifier.py
│   ├── skills/                              #   zava-expense-pipeline, expense-rules, zava-publisher
│   └── mcp-config.template.json             #   Dataverse MCP config (rendered at startup)
├── solution/                               # Exported Dataverse solution (PAC unpack output)
├── skills/                                 # Act 1 — Copilot CLI skills for the developer
│   ├── ExpenseReportBusinessRule.MD
│   └── ZavaPublisherConvention.MD
├── src/dataverse_client.py                 # Canonical Web API client
├── scripts/                                # Helper utilities (one-time setup + connection check)
├── tests/                                  # pytest suite — R1–R6, batch parsing, markdown helpers
├── docs/                                   # Architecture diagrams + auxiliary docs
└── artifacts/                              # Demo CSVs and the Act 1 demo script
```

## Authentication model

This demo uses **one identity end-to-end at runtime**: a single Entra
service principal (SPN) registered as an Application User in
Dataverse. The Copilot CLI subprocess, the Dataverse MCP server, and
the direct Web API calls from Python all authenticate the same way.

```
Logic App  ──POST /invocations──►  main.py
                                      │
                                      └─► CopilotClient (SubprocessConfig: GITHUB_TOKEN)
                                            │
                                            └─► Copilot CLI subprocess
                                                  │
                                                  ├─► reads ~/.copilot/mcp-config.json
                                                  │     (rendered from mcp-config.template.json
                                                  │      with $DATAVERSE_URL at module load)
                                                  │
                                                  └─► opens MCP stream to {DATAVERSE_URL}/api/mcp
                                                        │
                                                        ├─ server returns 401 + WWW-Authenticate
                                                        ├─ CLI does OAuth resource-metadata handshake
                                                        ├─ client_credentials grant with env-injected
                                                        │  AZURE_TENANT_ID / AZURE_CLIENT_ID /
                                                        │  AZURE_CLIENT_SECRET against Entra
                                                        └─ bearer attached to MCP requests
                                                              │
                                                              ▼
                                            Dataverse MCP server validates the bearer
                                            AND checks an `allowedmcpclients` row for the SPN

                Python also calls DataverseClient.from_env()
                      │
                      └─► requests its own bearer (same grant, same SPN)
                            and POSTs to {DATAVERSE_URL}/api/data/v9.2/$batch
```

### Why one SPN end-to-end?

1. **The agent runs autonomously.** No human is present at invocation
   time, so there is nothing to consent to a user flow against.
2. **Foundry and Dataverse can live in different tenants.** Managed
   Identity would be elegant, but a Foundry-tenant MI cannot directly
   authenticate against a Dataverse environment in another tenant.
   A registered multi-tenant SPN works in both.
3. **One audit trail.** Every Dataverse write — through MCP or the Web
   API — is attributed to the same Application User.

### What about user-delegated auth?

If you were to evolve this into a **conversational** agent where a
real user is on the other end of the conversation, the auth model
would change in several specific ways. That design is described in
[`docs/user-authentication.md`](docs/user-authentication.md).

## Prerequisites

To stand the demo up against your own Dataverse environment:

1. **An Entra app registration** (`AZURE_CLIENT_ID`) with a client
   secret (`AZURE_CLIENT_SECRET`) and tenant (`AZURE_TENANT_ID`).
2. **An Application User in Dataverse** mapped to that SPN, with a
   security role granting create/read/update on the `zava_expense*`
   tables. (You can use `scripts/allow_agent_on_mcp.py` to add the
   `allowedmcpclients` row for the SPN.)
3. **The Dataverse Skills plugin** for Copilot CLI, used during Act 1
   only. Sign in interactively the first time:
   ```bash
   python scripts/mcp_auth.py
   ```
   This stores a device-code token cache used by the design-time MCP
   tools. The runtime agent does *not* use this cache.
4. **A GitHub fine-grained PAT** (`GITHUB_TOKEN`) with
   *Account → Copilot Requests → Read-only*, used by the Foundry
   agent's `CopilotClient` subprocess.
5. **(Optional)** A Teams Incoming Webhook URL (`TEAMS_WEBHOOK_URL`)
   for run summaries.

Copy `.env.example` to `.env` and fill in real values. **Never commit
your `.env`.** Both `.env` files in this repo are listed in
`.gitignore`.

## Act 1 — Building the solution

Walk through [`artifacts/act1-demo-script.md`](artifacts/act1-demo-script.md)
for the full developer scenario, but in short:

```bash
# From the repo root, with .env filled in
python scripts/check_connection.py
copilot                              # start the Copilot CLI
# In the CLI, ask the model to scaffold zava_expense / zava_failedexpense /
# zava_categoryalias using the Dataverse MCP + skills in skills/.
```

The skills in `skills/` enforce two governance rules:

- `ZavaPublisherConvention.MD` — all custom tables must use the
  configured Zava publisher prefix and live in the
  `ZavaExpensePipeline` solution.
- `ExpenseReportBusinessRule.MD` — captures the R1–R6 rules for the
  design conversation.

Once the schema looks right, export and unpack:

```bash
pac solution export --name ZavaExpensePipeline
pac solution unpack --zipfile ZavaExpensePipeline.zip --folder solution/
```

The `solution/` folder in this repo is the result of that unpack.

## Act 2 — Running the hosted agent

The agent code, its skills, the helper libraries, and detailed setup
instructions live under
[`agent/src/github-copilot-invocations/`](agent/src/github-copilot-invocations/README.md).

A `$ azd up` from that directory provisions Foundry, builds the
container image, and deploys. A `$ azd ai agent invoke '{"input": "…"}'`
runs the pipeline against your environment.

## Running the test suite

```bash
python -m pip install pandas requests pytest
python -m pytest tests/ -v
```

There are 52 tests covering:

- All six rules (R1–R6), including multi-rule combinations and
  alias-vs-canonical enrichment counting.
- The `$batch` response parser — proves the "missing Content-ID =
  silent success" bug stays fixed.
- The Teams markdown helpers (pipe escaping, table layout).

## Keeping `src/dataverse_client.py` and the agent copy in sync

The Foundry agent's Docker build context can't reach files outside
`agent/src/github-copilot-invocations/`, so `lib/dataverse_client.py`
is a byte-for-byte copy of `src/dataverse_client.py`. After editing
the canonical version:

```bash
python scripts/sync_lib.py            # copies src/ → agent/lib/
python scripts/sync_lib.py --check    # CI-friendly drift check
```

## Production hardening

For going beyond a demo, see:

- [`docs/user-authentication.md`](docs/user-authentication.md) — what
  it would take to add user-delegated auth (OBO) for a conversational
  variant.
- Move the SPN secret to **certificate-based credentials** or Key
  Vault references (the runtime model stays identical).
- Add **CI** that runs `pytest`, `python scripts/sync_lib.py --check`,
  and `python -m py_compile` over the agent code.
- Wire `APPLICATIONINSIGHTS_CONNECTION_STRING` for tracing in dev
  (it's auto-injected in the hosted Foundry container).

## License

This project is offered as a sample for educational purposes. Add an
appropriate `LICENSE` file (typically MIT) before publishing.

## Disclaimer

All samples in this repository are designed to assist in accelerating
development of agents, solutions, and workflows for various scenarios.
Review all provided resources and carefully test output behavior for
your use case. AI responses may be inaccurate and AI actions should be
monitored with human oversight.
