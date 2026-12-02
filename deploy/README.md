# Deploying Your MCP Server

Local development runs your server over **stdio** (how Claude Desktop / Claude
Code launch it). To share it with an agent platform, deploy it to a host that
serves it over **streamable-HTTP**, then register it.

This template ships deployment kits for two targets:

| Target | Kits | Transport | When to use |
|---|---|---|---|
| **IBM watsonx Orchestrate** | [`ibm/`](ibm/) — 3 kits | stdio (local) **or** streamable-HTTP (Code Engine) | You're evaluating/agent-building in watsonx Orchestrate |
| **Databricks** | [`databricks/`](databricks/) | streamable-HTTP (Databricks Apps) | You're deploying alongside a Databricks workspace |

## The server code doesn't change

Every kit runs the **same** server in `src/datagov_catalog_mcp/`. The entry point
`app.py` auto-selects its transport:

- a platform port (`DATABRICKS_APP_PORT` or `PORT`) → **HTTP** on that port;
- `MCP_TRANSPORT=streamable-http` → HTTP on `MCP_HOST:MCP_PORT`;
- otherwise → **stdio**.

So IBM Code Engine and Databricks Apps both "just work" — they inject a port and
the server serves HTTP with `/mcp` + `/health`.

## What HTTP mode does

These are set in `src/datagov_catalog_mcp/transport.py`, not left to framework
defaults:

- **One path.** MCP is served on `/mcp` only.
- **Stateless.** Each request gets a new transport and no session ID is issued,
  so any replica can answer any request. A client does not need the
  `initialize` handshake before `tools/list` or `tools/call`.
- **Bind address.** A local HTTP run listens on `127.0.0.1`. When a platform
  injects a port, the server listens on all interfaces, because the platform's
  router reaches the container over its network interface. `MCP_HOST` overrides
  both.
- **Host check.** A request whose `Host` header is not allowed gets HTTP 421.
  Localhost is always allowed. Add the hostname clients use with
  `MCP_ALLOWED_HOSTS` (comma-separated). On cloud.gov, when no host list is set, the
  app's routes are read from `VCAP_APPLICATION` and allowed; a host list
  replaces them, so a leftover public route is refused. On a platform with no host
  list, any `Host` is accepted and the server logs a warning at start; set
  `MCP_ALLOWED_HOSTS` there.
- **Origin check.** A request with an `Origin` header that is neither the
  server's own origin nor listed in `MCP_ALLOWED_ORIGINS` gets HTTP 403. Clients
  that send no `Origin` header (most MCP clients) are not affected. Behind a
  gateway that ends TLS, a browser's origin is `https://…` while the server sees
  `http://…`, so list browser origins in `MCP_ALLOWED_ORIGINS`. That setting
  only passes the origin check. It does not add CORS headers, so a browser
  client on another origin also needs CORS handled at the gateway.
- `/health` skips both checks so a platform health probe can call the container
  directly.

## IBM (three options, lowest → highest overhead)

See [`ibm/README.md`](ibm/README.md) for the full chooser. In short:

1. **[`ibm/local-mcp-toolkit/`](ibm/local-mcp-toolkit/)** — ship the code; run it
   over stdio **inside** Orchestrate. No HTTP, no container, no registry.
   **Lowest overhead — recommended for first-timers.**
2. **[`ibm/code-engine-git-build/`](ibm/code-engine-git-build/)** — Code Engine
   builds from your public Git repo and pushes to your Container Registry.
   Needs ICR authority.
3. **[`ibm/prebuilt-image/`](ibm/prebuilt-image/)** — deploy a prebuilt public
   image to Code Engine (or build from Git). Lowest cloud authority.

## Databricks

See [`databricks/README.md`](databricks/README.md). Deploy as a Databricks App:
the kit syncs your repo to the workspace and runs `databricks apps deploy`. The
app is gated by workspace auth, so clients present a bearer token.

## cloud.gov (bonus)

Not a full kit, but the repo root includes a `manifest.yaml` for cloud.gov
(Cloud Foundry). Deploy with `cf push` after `cf login`/`cf target`. See the
comments in `manifest.yaml`.

The manifest declares one **internal** route (`<app>.apps.internal`), so the
server has no public address. It is meant to sit behind a gateway app in the
same cloud.gov organization:

1. The gateway holds the public route and TLS ends there.
2. Allow the gateway to reach the server:
   `cf add-network-policy <gateway-app> datagov-catalog-mcp --protocol tcp --port 8080`
   (run it from the gateway's space; if this server is in another space, add
   `-s <server-space>`)
3. The gateway calls `http://datagov-catalog-mcp.apps.internal:8080/mcp` over
   the platform's container network.

`cf push` does not remove routes an app already has. If the app was pushed
before with a public route, remove it:
`cf unmap-route datagov-catalog-mcp app.cloud.gov --hostname datagov-catalog-mcp`,
then check `cf routes`.

This repository does not include a gateway. To try the server without one, map
a public route yourself (`cf map-route datagov-catalog-mcp app.cloud.gov
--hostname <name>`) and then `cf restart datagov-catalog-mcp`, because the
allowed hosts are read at start. If `MCP_ALLOWED_HOSTS` is set, add the new
hostname to it as well, or the route answers 421. That exposes an endpoint with no
authentication.

The IBM Code Engine kits still create an application with a public address.

---

## Security reminder

All kits expose the MCP endpoint with **no authentication** by default (except
Databricks, which is gated by workspace SSO). That matches a public-data
hackathon posture. For anything beyond a hackathon, front the endpoint with auth
and review your agency's ATO requirements. Never commit secrets — each kit's
`.env` is git-ignored and holds coordinates only.
