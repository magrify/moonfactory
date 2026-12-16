# Moonfactory for agents: remote MCP and CLI

Moonfactory runs a remote MCP server at `https://moonfactory.app/mcp`
(Streamable HTTP, stateless, JSON-RPC). It is not a second product:
the same customer API key resolves the same account, every quote and
job runs through the website's own cores, and everything spends the
one topped-up balance. No agent wallet, no agent credits, no free
compute. A free lane spends the account's own free generations,
exactly as it does on the website.

Get a key first: sign in at moonfactory.app, open the account menu,
choose API, and create a named key. It shows once. A key acts with
the full power of the account, so keep it in an environment variable
or a client's credential store, never in a committed file or a URL.

## Spend safety

Generation is always two calls:

1. `quote_video`, `quote_image`, or `plan_workflow` charges nothing
   and creates nothing. It returns the exact quote, the exact balance
   cents, and a signed quote token (15 minutes) binding the account,
   the exact request, the exact quote, and the cents. A paused lane,
   a failed cost ceiling, or a balance that cannot cover the job gets
   no token, so an agent can never trigger an auto reload it did not
   price.
2. `create_video`, `create_image`, or `execute_workflow` requires the
   token, `confirm_spend: true`, a `max_cents` ceiling, and an
   `idempotency_key`. The server quotes again under a per-account
   lock and refuses if anything moved. The same idempotency key with
   the same request replays the stored result and never charges
   twice; the same key with a different request is a conflict; a
   failed or midway attempt never silently retries.

Tell your agent to show you the exact cents and wait for your clear
approval before any create call. The server instructions say the same,
and the create tools carry destructive annotations so clients that
prompt on tool calls prompt on these.

## Tools

| Tool | What it does | Spends |
|---|---|---|
| `list_models` | Catalog with sizes, lengths, controls, availability (`kind`, `query`, `available_only`, `limit`, `offset`) | No |
| `get_model` | One model's full entry | No |
| `get_balance` | Plan, balance cents, free generations, included budget | No |
| `quote_video` / `quote_image` | Exact quote plus signed token for a customer API request body | No |
| `create_video` / `create_image` | Create the exact quoted job with approval | Yes |
| `get_job` / `list_jobs` | Your own jobs, status, authenticated file address | No |
| `list_workflows` | `ad`, `ugc`, `product_shot`, `social` | No |
| `plan_workflow` | One real job plan on a real lane, quoted exactly | No |
| `execute_workflow` | Execute the exact quoted plan with approval | Yes |

Request bodies are the customer API bodies from
https://moonfactory.app/api-docs (model, prompt, duration, resolution,
aspect, start/end frames, references, music, speech, captions,
effects, characters, and each model's own controls from the catalog).
Unknown or unsupported picks refuse plainly, never silently. Finished
files download from `GET /api/v1/jobs/{id}/file` with the same Bearer
key; the address alone opens nothing.

Limits: 120 calls a minute per key, the website's per-account create
pace limits, and the plan's in-flight job limit, shared across every
surface.

Protocol notes: handshake revisions `2025-03-26`, `2025-06-18`, and
`2025-11-25` (`initialize`, `ping`, `tools/list`, `tools/call`,
notifications accepted with 202). One JSON-RPC object per POST, JSON
answers only, GET and DELETE answer 405. Auth is required on every
message, `initialize` included. The 2026-07-28 stateless revision is
not claimed; dual-era clients fall back to the handshake.

## Client setup, truthfully

Auth is the existing API key as `Authorization: Bearer <key>`. There
is no Moonfactory OAuth server today, and this page does not pretend
otherwise.

### Claude (claude.ai custom connector)

Claude custom connectors support a static credential in a request
header. Add a custom connector with URL `https://moonfactory.app/mcp`,
choose no sign-in, and under request headers add `authorization` with
value `Bearer mf_live_...` (type the word Bearer; Claude sends the
value exactly as entered). On Team and Enterprise plans an Owner adds
the connector and the credential is the organization's, so use a key
minted for that shared account on purpose, or not at all.

### Claude Code

```bash
export MOONFACTORY_API_KEY=mf_live_...
claude mcp add --transport http moonfactory https://moonfactory.app/mcp \
  --header "Authorization: Bearer $MOONFACTORY_API_KEY"
```

In a committed `.mcp.json`, keep the key out of the file:

```json
{
  "mcpServers": {
    "moonfactory": {
      "type": "http",
      "url": "https://moonfactory.app/mcp",
      "headers": {"Authorization": "Bearer ${MOONFACTORY_API_KEY}"}
    }
  }
}
```

### Codex

Codex reads `~/.codex/config.toml` (the CLI, the IDE extension, and
the ChatGPT desktop app share it). `bearer_token_env_var` takes the
variable's name, and the variable holds the raw key with no Bearer
prefix:

```bash
export MOONFACTORY_API_KEY=mf_live_...
```

```toml
[mcp_servers.moonfactory]
url = "https://moonfactory.app/mcp"
bearer_token_env_var = "MOONFACTORY_API_KEY"
```

### Cursor

In `.cursor/mcp.json` or `~/.cursor/mcp.json` (note Cursor's
`${env:NAME}` syntax):

```json
{
  "mcpServers": {
    "moonfactory": {
      "url": "https://moonfactory.app/mcp",
      "headers": {"Authorization": "Bearer ${env:MOONFACTORY_API_KEY}"}
    }
  }
}
```

### ChatGPT: not yet, and why

ChatGPT custom MCP servers offer OAuth, no authentication, or a mix.
There is no field for a static header, so a server that authenticates
with an API key cannot be added there today. Moonfactory will not run
an unauthenticated endpoint that spends real balances, and will not
fake an OAuth flow. ChatGPT support needs a real OAuth 2.1
authorization server (protected resource metadata, discovery, PKCE,
client registration, refresh tokens) in front of the same cores.
Until that ships, use Codex on the OpenAI side: it connects today
with the key above, including in the ChatGPT desktop app.

## CLI

`cli/moonfactory.py`, standard library only, same key, same endpoint,
same approval rules:

```bash
export MOONFACTORY_API_KEY=mf_live_...
python3 cli/moonfactory.py models --kind video --query seedance
python3 cli/moonfactory.py balance
python3 cli/moonfactory.py quote video --request '{"model":"seedance","prompt":"A paper boat crosses a pond at dawn","duration_seconds":5,"resolution":"720p"}'
python3 cli/moonfactory.py create video --request-file job.json
python3 cli/moonfactory.py job JOB_ID --download clip.mp4
python3 cli/moonfactory.py workflows plan ad --subject "a steel bottle"
python3 cli/moonfactory.py workflows run ad --subject "a steel bottle"
```

`create` and `workflows run` always quote first and print the exact
cents. At a terminal they ask before creating. In a script they
refuse unless `--yes` and `--max-cents` are both given. Pass
`--idempotency-key` to retry the identical request safely.
`MOONFACTORY_BASE_URL` overrides the base address.
