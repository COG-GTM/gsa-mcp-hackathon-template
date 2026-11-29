# Agency Case Status MCP server

A [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that lets an AI assistant look up the status of agency cases (benefit claims, grant applications, permits) and add notes to a case file.

Built for the GSA MCP hackathon from [GSA-TTS/mcp-hackathon-template](https://github.com/GSA-TTS/mcp-hackathon-template) with [FastMCP](https://github.com/jlowin/fastmcp) and [uv](https://docs.astral.sh/uv/).

This is a prototype. The case status API behind it is a mock that lives in this repository, and every case, person and address in it is invented.

## Data-access tier

Tier 3: controlled data. A real case system needs to know who is asking and whether they were approved in advance to see a case. See "Access today" below for how far the prototype gets.

## Tools

| Tool | What it does | Writes? |
|---|---|---|
| `case_search` | List cases, filtered by status and program office, with pagination | No |
| `case_get_status` | Status, next step and assigned office for one case | No |
| `case_add_note` | Add a note to a case file | Yes |

There is also one prompt (`explain_case_status`) and two reference resources (`case://reference/statuses`, `case://reference/programs`).

## Run it

Prerequisite: [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
uv sync --group dev

# Terminal 1: the mock identity provider
uv run uvicorn mocks.idp.app:app --port 9000

# Terminal 2: the mock case status API
uv run uvicorn mocks.case_api.app:app --port 9100

# Terminal 3: the MCP server over HTTP at http://localhost:8080/mcp
PORT=8080 uv run python main.py
```

The tools need a signed-in caller, so use HTTP. Over stdio the server starts but the tools return a sign-in error.

Or run everything in containers:

```bash
docker compose up --build
# MCP server on http://localhost:8080/mcp, case API on :9100, identity provider on :9000
```

See [QUICKSTART.md](QUICKSTART.md) to connect a client.

## Test

```bash
uv run pytest tests/ -v
uv run ruff check .
```

Tests run offline. The mock case API and the mock identity provider are mounted in process, so no network or external account is needed.

## Repository layout

```
src/case_status_server/   The MCP server (one file per tool under tools/)
mocks/case_api/           Mock agency case status API and its synthetic data (cases.json)
mocks/idp/                Mock identity provider (identities.json)
tests/                    Tool tests, mock tests, template security tests
docker-compose.yml        Server, mock API and mock identity provider together
eval/                     Evaluation harness (not built yet)
deploy/                   Deployment kits from the template
```

## The mock case status API

`mocks/case_api` stands in for an agency back end. It accepts a token from the identity provider, addressed to the API, and applies its own rules. A member of the public sees their own cases. Staff and agents see the programs they have prior approval for (`approvals` in `cases.json`). Writing needs the `cases:write` scope.

The mock also still accepts the shared `X-Api-Key` that the first prototype used. This server no longer sends it.

## The mock identity provider

No Login.gov sandbox account was available for the hackathon, so `mocks/idp` is a small OAuth 2.1 authorization server that runs locally, in tests and in a container. It issues signed tokens, each addressed to exactly one audience, and supports:

- authorization code with Proof Key for Code Exchange (PKCE), for a person
- client credentials, for an agent with its own service identity
- token exchange ([RFC 8693](https://www.rfc-editor.org/rfc/rfc8693)), for a server that needs a second token to call an upstream API on behalf of the caller

Which sign-in a caller used is configuration, not code. `mocks/idp/identities.json` holds one sample identity per federal option:

| Caller | Federal option | In the mock |
|---|---|---|
| Member of the public | [Login.gov](https://developers.login.gov/) | `public-jordan`, `public-sam` |
| Federal staff or contractor | Agency identity provider backed by Personal Identity Verification (PIV) cards | `staff-casey` |
| Another agent, no person present | A service identity of its own | `status-agent` |

To use a real provider, point the issuer and key settings at it instead of the mock. One caveat for Login.gov: its access token is only for Login.gov's own user info endpoint, so it cannot be presented to this server directly. An authorization server in front of this server (GSA's gateway, or an agency identity broker) signs the person in with Login.gov and issues the token this server receives.

The signing key is generated at startup. There is no private key in the repository. Client secrets in `identities.json` are test values for the mock only.

## Access today

The `/mcp` endpoint is an OAuth 2.1 resource server, as the MCP authorization specification (revision 2026-07-28) requires:

- It publishes protected-resource metadata ([RFC 9728](https://www.rfc-editor.org/rfc/rfc9728)) at `/.well-known/oauth-protected-resource/mcp`, naming its resource identifier and the identity provider that issues its tokens.
- A request without a valid token gets `401` and a `WWW-Authenticate` header that points to that metadata.
- Every request is checked for signature, issuer, expiry and audience. A token issued for any other service is refused.

Settings: `MCP_RESOURCE_URL`, `IDP_ISSUER`, `IDP_JWKS_URI` (see `.env.example`). The code is in `src/case_status_server/auth.py`.

### Calls to the case API: identity pass-through by token exchange

The token a client presents was issued for this server, and the MCP specification forbids sending it on to another service. For each call to the case API the server exchanges the caller's token at the identity provider ([RFC 8693](https://www.rfc-editor.org/rfc/rfc8693)) for a second token that is addressed to the case API, keeps the caller as the subject, and records this server as the actor. The case API then applies its own rules to the real caller: a member of the public sees their own cases, staff and agents see the programs they have prior approval for.

There is no shared service key. Without a signed-in caller the server makes no upstream call, so the tools return a sign-in error over stdio. The code is in `src/case_status_server/upstream_identity.py`.

Still missing, and needed before real controlled data:

- Any valid token can call any tool on this server. Scopes are checked by the case API but not here.
- The server logs tool results, including applicant names, to its application log.

## Not done yet

- Evaluation harness (`eval/` is a stub)
- Rate limiting
- Deployment beyond the template's kits

## License

See [LICENSE](LICENSE).
