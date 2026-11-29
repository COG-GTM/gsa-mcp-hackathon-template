# Security policy

## Report a vulnerability

Use GitHub private vulnerability reporting for this repository:

https://github.com/COG-GTM/gsa-mcp-hackathon-template/security/advisories/new

The report goes to the repository maintainers and is not public. Do not open a public issue for a vulnerability.

Please include the version (from `/version` or `server.json`), what you sent, and what came back.

What to expect:

- An acknowledgement within 3 business days.
- An assessment, and a fix date if we confirm the problem, within 10 business days.
- Credit in the release notes if you want it.

Please do not run tests that degrade the service, and do not use a flaw to reach data beyond what is needed to show it exists.

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x | Yes |

## What this server handles

- Public data only. It reads the Data.gov catalog and holds no credentials.
- The `/mcp` endpoint has no authentication of its own. It is meant to run with no public route, behind a gateway that authenticates callers. See [deploy/gateway/README.md](deploy/gateway/README.md).
- Outbound requests go to one fixed origin, `catalog.data.gov`. Redirects and environment proxies are off, and upstream failures are reduced to a short message before they reach a client.
