# Running behind a hostname

On localhost the server answers any request. Behind a public hostname it must not: the Model Context Protocol (MCP) specification requires a Streamable HTTP server to validate the `Origin` header, so that a web page on another site cannot drive the server through a visitor's browser (DNS rebinding).

This server checks two headers on every HTTP request:

| Header | Allowed values | Otherwise |
|--------|----------------|-----------|
| `Host` | `localhost`, `127.0.0.1`, the address the server listens on, and each name in `MCP_ALLOWED_HOSTS` | `421 Misdirected Request` |
| `Origin` | absent (clients that are not browsers), `https://` plus each allowed hostname, and each origin in `MCP_ALLOWED_ORIGINS` | `403 Forbidden` |

Platform health checks call the container by its own IP address, which is why that address is allowed.

This applies on every platform, not only cloud.gov. On IBM Code Engine or Databricks Apps, the public hostname is assigned at deploy time: set `MCP_ALLOWED_HOSTS` to it after the first deploy, then redeploy.

## Deploy to cloud.gov

Set the hostname in `manifest.yaml` in both places, the route and `MCP_ALLOWED_HOSTS`, then `cf push`.

If you see `421 Misdirected Request` after deploying, the hostname in the request is not in `MCP_ALLOWED_HOSTS`.

## The capture

`capture.txt` is the saved output of `capture.sh`, run against three local servers. `curl` sends each request to 127.0.0.1 with the `Host` header a router would send, so no deployment or account is needed to reproduce it.

```bash
# 1. the base branch, in a second checkout
git worktree add /tmp/base tier1-catalog
(cd /tmp/base && uv sync && PORT=8101 uv run python main.py) &

# 2. this branch with no allowlist, 3. this branch with the hostname allowed
PORT=8102 uv run python main.py &
PORT=8103 MCP_ALLOWED_HOSTS=datagov-catalog-mcp.app.cloud.gov uv run python main.py &

./deploy/cloud-gov/capture.sh 2>&1 | tee deploy/cloud-gov/capture.txt
```

What it shows:

1. The base branch accepts a request with `Origin: https://evil.example`. FastMCP ships with the Host and Origin checks off, so nothing fails and nothing warns you.
2. With the checks on and no allowlist, a request for the hostname gets `421 Misdirected Request`.
3. With the hostname on the allowlist, the same request is served.
4. A foreign `Origin` gets `403 Forbidden`.
