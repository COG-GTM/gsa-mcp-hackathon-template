# Running behind GSA's gateway

Behind the gateway, clients never reach this server directly. The gateway holds the public hostname and the Transport Layer Security (TLS) certificate, authenticates the caller, and forwards the request to the server over the platform's internal network.

```
client --HTTPS--> GSA's gateway --internal network--> this server :8080
```

## What the server provides

| Path | Use |
|------|-----|
| `/mcp` | Streamable HTTP. Stateless: no session, nothing kept in one replica's memory, so the gateway can send each request to any replica. |
| `/health` | 200 when the server can reach Data.gov, 503 when it cannot. The gateway and the registry poll this. |
| `/live` | 200 when the process is up. The platform's restart check uses this, so a Data.gov outage does not restart the app. |

## No public route

`manifest.yaml` in this directory deploys to cloud.gov with an internal route only (`apps.internal`). There is no `app.cloud.gov` route, so the server has no public address. The app is named `datagov-catalog-mcp-internal` so that it is a separate app from the public deployment in the root `manifest.yaml`. If that public app exists, delete it (`cf delete datagov-catalog-mcp -r`) once the gateway is serving.

```bash
cf push -f deploy/gateway/manifest.yaml
# allow the gateway app, and nothing else, to reach the server
cf add-network-policy GATEWAY_APP datagov-catalog-mcp-internal --protocol tcp --port 8080
```

The gateway then registers `http://datagov-catalog-mcp.apps.internal:8080/mcp` as the upstream.

## What the server leaves to the gateway

- TLS. The server speaks plain HTTP on the internal network.
- Authentication and per-caller rate limits. On this tier the data is public and the server holds no credentials, so there is no token for the server to validate or exchange.
- The `Origin` check for browser clients, if the gateway serves any.
