# Zava Expense Agent — Foundry-hosted Copilot SDK

> **IMPORTANT** All samples and other resources in this repository are
> designed to assist in accelerating development of agents, solutions,
> and workflows. Review all provided resources and carefully test
> output behavior for your use case. AI responses may be inaccurate
> and AI actions should be monitored with human oversight.

This is the **Act 2 runtime** for the Zava Expense Pipeline demo (see
[the repo-root README](../../../README.md) for the full architecture).
It is a Foundry-hosted agent that consumes
[GitHub Copilot SDK](https://pypi.org/project/github-copilot-sdk/)
sessions via the
[`azure-ai-agentserver-invocations`](https://pypi.org/project/azure-ai-agentserver-invocations/)
protocol, calls the Dataverse MCP server, and writes expense data
through the Web API.

## How it works

1. Logic App (or any caller) `POST /invocations` with
   `{"input": "<expense-pipeline prompt + inline CSV>"}`.
2. `main.py:_render_mcp_config()` substitutes `${DATAVERSE_URL}` into
   `mcp-config.template.json` at module load and writes the rendered
   file to `~/.copilot/mcp-config.json` (so no hardcoded org URL is
   baked into the container image).
3. A **fresh** Copilot session is created for every invocation (no
   cross-request caching) using the `GITHUB_TOKEN` PAT and the skills
   in `skills/`.
4. Each `SessionEvent` from the Copilot SDK is streamed back as an SSE
   `data:` event using `event.to_dict()`.
5. The session terminates when the SDK emits `SESSION_IDLE`. A final
   `event: done` signal marks the end of the response stream.
6. Inside the session, the Copilot CLI subprocess loads the MCP config,
   negotiates an OAuth bearer for the Dataverse MCP server using the
   SPN credentials in the environment, and the agent runs the
   `zava-expense-pipeline` skill which calls `lib.rules.validate_rows`
   and writes results via `lib.dataverse_client.DataverseClient`.

## Environment variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GITHUB_TOKEN` | Yes | Fine-grained PAT with **Copilot Requests → Read-only** permission. Used to authenticate the Copilot SDK subprocess. |
| `DATAVERSE_URL` | Yes (for Dataverse) | Your Dataverse environment URL, e.g. `https://orgxxxxxxxx.crm.dynamics.com`. Substituted into the MCP config at startup. |
| `AZURE_TENANT_ID` | Yes (for Dataverse) | The Entra tenant hosting both your SPN and the Dataverse environment. |
| `AZURE_CLIENT_ID` | Yes (for Dataverse) | SPN application (client) ID. Must be registered as an Application User in Dataverse with a security role that grants `create/read/update` on `zava_expense*` tables. |
| `AZURE_CLIENT_SECRET` | Yes (for Dataverse) | Client secret for the SPN. |
| `TEAMS_WEBHOOK_URL` | No | Incoming Webhook URL. Run summaries are posted here if set; otherwise the notifier logs a warning and skips. |
| `APPLICATIONINSIGHTS_CONNECTION_STRING` | No | Auto-injected in the Foundry container. Set locally to send traces during dev. |

See `.env.example` for the template.

## Running locally

### Prerequisites

- Python 3.10+
- A GitHub fine-grained PAT (`github_pat_` prefix) with
  **Account permissions → Copilot Requests → Read-only**. Create one
  at [github.com/settings/personal-access-tokens/new](https://github.com/settings/personal-access-tokens/new).
- A Dataverse SPN with an Application User mapping (see the
  repo-root README for the one-time setup steps).

> **Note:** Classic GitHub tokens (`ghp_`) are not supported. Use a
> fine-grained PAT, OAuth token (`gho_`), or GitHub App user token
> (`ghu_`).

### Using `azd` (recommended)

```bash
azd ai agent run
```

The agent starts on `http://localhost:8088/`.

### Without `azd`

```bash
pip install -r requirements.txt
cp .env.example .env  # then fill in GITHUB_TOKEN, DATAVERSE_URL, AZURE_*
python main.py
```

The agent starts on `http://localhost:8088/`.

## Invoke

### Local

**Bash:**
```bash
azd ai agent invoke --local '{"input": "What can you help me with?"}'
```

**PowerShell:**
```powershell
azd ai agent invoke --local '{\"input\": \"What can you help me with?\"}'
```

### Remote (after `azd up`)

**Bash:**
```bash
azd ai agent invoke '{"input": "What can you help me with?"}'
```

**PowerShell:**
```powershell
azd ai agent invoke '{\"input\": \"What can you help me with?\"}'
```

### Test with curl

```bash
curl -N -X POST http://localhost:8088/invocations \
  -H "Content-Type: application/json" \
  -d '{"input": "Process this CSV: ..."}'
```

### SSE event format

Each Copilot SDK event is streamed via `event.to_dict()`:

```
data: {"type": "assistant.message_delta", "data": {"delta_content": "Validating"}}\n\n
data: {"type": "assistant.message_delta", "data": {"delta_content": " 20 rows..."}}\n\n
...
event: done
data: {"invocation_id": "...", "session_id": "..."}
```

> Each invocation gets a **fresh** session — there is no cross-request
> conversation memory. State that should persist between invocations
> lives in Dataverse.

## Deploying to Microsoft Foundry

```bash
# Provision Azure resources
azd provision

# Build, push, and deploy the agent
azd deploy
```

After deploying, invoke remotely:

```bash
azd ai agent invoke '{"input": "Process this expense CSV: ..."}'
```

Stream logs:

```bash
azd ai agent monitor
```

For the full deployment guide, see
[Azure AI Foundry hosted agents](https://aka.ms/azdaiagent/docs).

## Skills

Any subdirectory under `skills/` containing a `SKILL.md` file is
auto-loaded by the Copilot SDK.

This agent ships with three skills:

- **`zava-expense-pipeline`** — orchestrates the CSV → Dataverse run.
  Generates a single Python script that calls `lib.rules.validate_rows`
  and uses `lib.dataverse_client.DataverseClient` to write results.
- **`expense-rules`** — human-readable spec for R1–R6.
  `lib/rules.py` is the executable source of truth; the skill exists
  so the agent does not paraphrase or re-implement rules.
- **`zava-publisher`** — guards against creating new Dataverse tables
  outside the standard publisher prefix at design time.

## Helper libraries (`lib/`)

| Module | What it does |
|---|---|
| `lib/rules.py` | R1–R6 deterministic implementation. Public API: `validate_rows(df, category_map) -> ValidationResult`. |
| `lib/dataverse_client.py` | Thin Dataverse Web API client (`from_env`, `whoami`, `post_batch`). Token caching, batch parsing, fail-loud error semantics. Synced from `src/dataverse_client.py` in the repo root via `scripts/sync_lib.py`. |
| `lib/teams_notifier.py` | Posts MessageCard summaries to the Teams Incoming Webhook (best-effort; never blocks the run). |

## Troubleshooting

### Two `.env` files, one source of truth

There are two `.env` locations involved when running this agent:

| Path | Read by | When |
|---|---|---|
| `agent/src/github-copilot-invocations/.env` | `main.py` (and your local Python interpreter) | Local dev runs (`python main.py`, `azd ai agent run`) |
| `agent/.azure/<env-name>/.env` | `azd` itself | Baked into the container at **deploy** time and shipped as runtime env vars |

If you rotate a secret and update only one of these, deploys silently
ship the **stale** value while local dev sees the **new** value (or
vice versa). This causes hard-to-diagnose "works locally, 401 in
Foundry" errors.

**Always rotate via `azd env set`**, which is the single canonical
entry point that keeps both copies in lock-step:

```bash
azd env set GITHUB_TOKEN        "<new-pat>"
azd env set AZURE_CLIENT_SECRET "<new-spn-secret>"
azd env set TEAMS_WEBHOOK_URL   "<new-webhook>"
azd deploy
```

To verify they are in sync without printing the values, compare
SHA-256 prefixes:

```powershell
function H($p,$k){foreach($l in gc $p){if($l -match "^${k}=`"?([^`"]+)`"?$"){$h=[Security.Cryptography.SHA256]::Create().ComputeHash([Text.Encoding]::UTF8.GetBytes($matches[1]));return -join($h|%{$_.ToString('x2')})}}}
foreach($k in 'GITHUB_TOKEN','AZURE_CLIENT_SECRET','TEAMS_WEBHOOK_URL'){
  $r=H 'agent/src/github-copilot-invocations/.env' $k
  $a=H 'agent/.azure/agent-dev/.env'                $k
  "{0,-22} runtime={1}  azd={2}  match={3}" -f $k,$r.Substring(0,10),$a.Substring(0,10),($r -eq $a)
}
```

### Images built on Apple Silicon or other ARM64 machines do not work on our service

We **recommend deploying with `azd deploy`**, which uses ACR remote
build and always produces images with the correct architecture.

If you choose to **build locally** and your machine is **not
`linux/amd64`** (e.g. Apple Silicon Mac), the image will not be
compatible with the service.

```bash
docker build --platform=linux/amd64 -t image .
```

This forces the image to be built for the required `amd64`
architecture.
