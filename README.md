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

# Terminal 1: the mock case status API
uv run uvicorn mocks.case_api.app:app --port 9100

# Terminal 2: the MCP server (stdio by default; set PORT=8080 for HTTP at /mcp)
uv run python main.py
```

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

`mocks/case_api` stands in for an agency back end. It accepts either of two credentials:

- `X-Api-Key`: one shared service key. The caller sees every case, and the API cannot tell who is really asking.
- `Authorization: Bearer <token>`: a token from the identity provider, addressed to the API. The API then applies its own rules. A member of the public sees their own cases. Staff and agents see the programs they have prior approval for (`approvals` in `cases.json`). Writing needs the `cases:write` scope.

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

Still the prototype approach, and not suitable for real controlled data:

- The server calls the case API with one shared service key (`CASE_API_KEY`), so every signed-in caller gets everything the server can see, and the case API's own records show the server as the caller.
- Any valid token can call any tool. Scopes are not checked yet.

## Not done yet

- Evaluation harness (`eval/` is a stub)
- Rate limiting
- Deployment beyond the template's kits

## License

See [LICENSE](LICENSE).
