# Evolving the demo to support user authentication

This document is a **design reference**. It describes what would
change if you wanted to take the current Zava Expense Pipeline — which
runs autonomously under a single service-principal identity — and
evolve it into a **conversational** agent where a real end user is on
the other side of the conversation and Dataverse actions need to run
**as that user**.

Nothing in this document is implemented in the repo today. The current
runtime stays SPN-only by design (see the
[repo-root README](../README.md) for the call path). Treat the
sections below as a checklist for a future variant.

## Why you might want this

The autonomous SPN model is the right answer when:

- The trigger is system-to-system (Logic App → agent).
- All actions are attributable to one well-known service account.
- The agent runs in the background with no human in the loop.

You'd want user-delegated auth when:

- A real user is chatting with the agent (Teams chat, M365 Copilot
  extensibility, a web frontend with MSAL.js).
- Dataverse row-level security needs to apply to *that user*, not to
  the SPN.
- The audit trail must record *the actual person* who approved or
  edited an expense.

Most realistic deployments end up **hybrid**: user-delegated for
actions the user initiates ("approve this expense"), SPN for system
actions ("run the nightly reconciliation").

## What changes — at a glance

| Area | SPN-only (today) | User-delegated (proposed) |
|---|---|---|
| Identity at the front door | Anonymous HTTP from Logic App | Authenticated user (Teams SSO / MSAL.js / M365 Copilot) |
| Token sent to the agent | None — Logic App is trusted | OAuth access token for the agent's API scope |
| App registration | One SPN with a client secret | Two app registrations (frontend client + backend agent API) wired for OBO |
| Token reaching Dataverse | `client_credentials` grant with SPN secret | `on_behalf_of` grant exchanging the user token for a Dataverse-scoped token |
| Dataverse principal | Application User (SPN) | The actual user, who must already be a Dataverse user with a security role |
| `allowedmcpclients` row | Required for the SPN | Not required for delegated calls |
| Run audit attribution | Service account | Real user |

## 1 — App registrations

You need **two** Entra app registrations (or one app with two scopes
if you prefer; two is cleaner).

### `Zava Agent API` (backend)

- **Application ID URI**: `api://<agent-app-id>`
- **Exposed scope**: `api://<agent-app-id>/Expenses.ReadWrite`
- **API permissions** (delegated): Dataverse `user_impersonation`
  (`https://<your-dv-host>/user_impersonation`).
- **Authentication** → enable a confidential client. Store the secret
  in Key Vault.
- This app is the audience of the user's access token *and* the actor
  in the OBO exchange.

### `Zava Agent Client` (frontend)

- **Type**: Single-page application (SPA) for MSAL.js, or public
  client for Teams SSO. Mobile/desktop also works.
- **Redirect URIs**: as appropriate for the host (Teams SSO, web
  app, etc.).
- **API permissions** (delegated): `api://<agent-app-id>/Expenses.ReadWrite`.
- **Authentication**: matches the host.

When a user signs in to the frontend, the frontend acquires a token
**for the backend's scope** (`api://<agent-app-id>/Expenses.ReadWrite`)
and sends it as `Authorization: Bearer …` on every `POST /invocations`.

## 2 — Backend: validate the inbound token

`main.py` needs middleware that:

1. Extracts the `Authorization: Bearer <token>` header.
2. Validates it against Entra (signature, audience = backend app,
   issuer = your tenant, `aud`/`iss`/`exp`/`nbf`).
3. Stores the validated `user_token` and `user_oid` on the
   request/session context for later OBO use.

Libraries that fit:

- **`PyJWT` + `cryptography`** for raw validation against the JWKS
  endpoint (`https://login.microsoftonline.com/<tenant>/discovery/keys`).
- **`msal`** for the OBO exchange in step 3.

A Starlette middleware wrapped around `InvocationAgentServerHost`
would be the natural place.

## 3 — Exchange the user token for a Dataverse token (OBO)

`MSAL` handles this with one call:

```python
from msal import ConfidentialClientApplication

cca = ConfidentialClientApplication(
    client_id=BACKEND_APP_ID,
    client_credential=BACKEND_SECRET,                 # or a cert
    authority=f"https://login.microsoftonline.com/{TENANT_ID}",
)

result = cca.acquire_token_on_behalf_of(
    user_assertion=user_token,                        # the bearer the frontend sent
    scopes=[f"{DATAVERSE_URL}/user_impersonation"],
)
dataverse_token = result["access_token"]
```

`dataverse_token` is now an access token whose `oid` is the real
user. Pass it to `DataverseClient` instead of letting the client
acquire its own SPN token.

`lib.dataverse_client.DataverseClient` doesn't support this today.
You'd add a constructor like:

```python
DataverseClient.from_bearer(url=DATAVERSE_URL, bearer=dataverse_token)
```

…that skips `_acquire_token()` and uses the provided bearer directly
(refreshing via a callback rather than via client credentials).

## 4 — The hard problem: per-session credentials in the MCP path

This is where user-delegated auth gets genuinely tricky for this
particular architecture.

The Foundry agent runs a Copilot CLI subprocess. That subprocess
loads `~/.copilot/mcp-config.json` and authenticates to the Dataverse
MCP server using **the environment variables in its own process**
(`AZURE_TENANT_ID`/`AZURE_CLIENT_ID`/`AZURE_CLIENT_SECRET`). There is
no per-request hook today for "use this bearer instead."

To make the MCP call also run as the user, you would need to either:

**Option A — Bypass the MCP for delegated reads.** Have the agent
call Dataverse's Web API directly (with the OBO-acquired bearer) for
anything that needs to run as the user. Use MCP only for system-level
operations under the SPN. This is the path that requires the **least**
infrastructure work and is the realistic recommendation.

**Option B — Restart the CLI subprocess per request with user env
vars.** Cold-start the Copilot SDK subprocess with environment
variables containing a delegated bearer. This is slow (the SDK has
real startup cost) and most flavors of the Copilot SDK don't expose a
clean hook for "use this token for that MCP server" — you would be
relying on whatever credential-discovery chain the underlying MCP
HTTP client uses, which today is `client_credentials` with
`AZURE_CLIENT_*`. **Status: open question.** Verify against the
specific Copilot SDK and MCP server versions you're on before
committing to this option.

**Option C — Build a thin "MCP-as-user" gateway.** Stand up a small
service in front of the Dataverse MCP server that accepts the user's
bearer, performs OBO, forwards to the real MCP server, and pipes the
response back. The Copilot CLI is then pointed at the gateway URL.
Most flexible, most moving parts.

For an early conversational prototype, **Option A is usually
sufficient** — keep MCP on the SPN, do the user-attributable writes
directly through `DataverseClient` with the OBO bearer.

## 5 — Dataverse side

User-delegated auth simplifies the Dataverse setup in two ways:

- **No `allowedmcpclients` row is needed for delegated calls.** That
  table gates which *SPNs* can call the MCP server. When the call is
  on behalf of a user, the user's own permissions apply.
- **No Application User mapping for end users.** Every user who
  authenticates already has a Dataverse identity through their Entra
  account (provided your environment is set up so all Entra users in
  your tenant are licensed for Dataverse). They just need an
  appropriate security role.

You **do** still keep the Application User for the SPN if you're going
with the hybrid model (system actions stay on the SPN).

## 6 — Hybrid SPN + OBO pattern

In practice you end up with two `DataverseClient` instances per
session:

```python
# System-level operations (cron jobs, MCP calls, reconciliation):
sys_client = DataverseClient.from_env()                     # SPN

# User-attributable writes (approve, edit, post):
user_client = DataverseClient.from_bearer(
    url=DATAVERSE_URL,
    bearer=cca.acquire_token_on_behalf_of(
        user_assertion=user_token,
        scopes=[f"{DATAVERSE_URL}/user_impersonation"],
    )["access_token"],
)
```

The skill template would route writes to whichever client is
appropriate, and the row-level audit fields in Dataverse
(`modifiedby`, `createdby`) reflect the right principal in each case.

## 7 — Front-end choices

Pick one based on where your users live:

- **Teams personal/group chat** — Teams SSO + a backend that handles
  the bot framework activity protocol. The bot exposes its scope
  through the Teams manifest, and Teams brokers the user token.
- **M365 Copilot extensibility** — declarative agent with a
  `connector` action pointing at your backend. The platform handles
  the token.
- **Custom web app** — MSAL.js in the browser, acquire a token for
  the backend scope, send it as a bearer.
- **CLI / desktop tool** — MSAL device-code or interactive flow.

## 8 — What stays the same

- `lib/rules.py`, the `$batch` writer, the Teams notifier — all
  identity-agnostic. They'd be reused as-is.
- The Dataverse solution schema (`zava_expense*` tables). No changes.
- The Act 1 design-time workflow. SPN-based MCP is still the right
  choice for developer tooling.
- The Foundry hosting model. The agent container itself doesn't care
  whose token reaches Dataverse, only that some token does.

## Implementation order if you actually do this

1. Add the two app registrations and configure delegated permissions.
2. Build the front-end of your choice and prove you can mint a token
   for the backend scope.
3. Add JWT validation middleware to `main.py`. Make sure the rest of
   the agent still works (`/invocations` returns 401 without a valid
   bearer).
4. Add `DataverseClient.from_bearer(...)` and an OBO helper.
5. Switch one write path to use the user-delegated client. Verify
   `modifiedby` in Dataverse shows the real user.
6. Decide on the MCP-side strategy (A / B / C above). Start with A.
7. Add per-user audit logging to confirm the right principal is
   attributed for each operation.

## References

- [Microsoft identity platform — OAuth 2.0 OBO flow](https://learn.microsoft.com/azure/active-directory/develop/v2-oauth2-on-behalf-of-flow)
- [Dataverse and Microsoft Entra (App Users)](https://learn.microsoft.com/power-platform/admin/manage-application-users)
- [MSAL for Python — `acquire_token_on_behalf_of`](https://learn.microsoft.com/python/api/msal/msal.applicationbase.confidentialclientapplication?view=msal-py-latest#msal-applicationbase-confidentialclientapplication-acquire-token-on-behalf-of)
- [Teams SSO for bots](https://learn.microsoft.com/microsoftteams/platform/bots/how-to/authentication/auth-aad-sso-bots)
