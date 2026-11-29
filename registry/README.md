# Registry listing

`catalog-entry.json` is the entry for this server in the form the federal data MCP registry uses: one object in the `servers` list of `catalog.json` in https://github.com/GSA-TTS/fed-data-mcp-registry. Listing is a pull request to that repository that adds this object.

`catalog.schema.json` is a copy of the registry's schema, taken on 2026-11-28, so the test can check the entry offline.

The entry has no `remote_url`, because behind GSA's gateway this server has no public address. The registry requires `health_endpoint` only when `remote_url` is published. If the server is ever given a public address, add both: `remote_url` ending in `/mcp` and `health_endpoint` ending in `/health`.
