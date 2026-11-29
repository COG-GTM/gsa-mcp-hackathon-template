# Data.gov Catalog MCP Server

A [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that lets an AI assistant search the [Data.gov](https://data.gov) catalog of open government datasets. Built for the GSA MCP hackathon from the [GSA-TTS MCP hackathon template](https://github.com/GSA-TTS/mcp-hackathon-template).

The server reads the public Data.gov catalog API at `https://catalog.data.gov/api/v1/`. The data is fully open. No API key or account is needed.

Status: hackathon prototype. See [Known gaps](#known-gaps).

## Tools

| Tool | What it does |
|------|--------------|
| `datagov_search_datasets` | Keyword search across the catalog, with an optional organization filter. |
| `datagov_get_dataset` | Description, contact, license and file links for one dataset, by slug. |
| `datagov_list_organizations` | Organizations that publish to Data.gov, with dataset counts, 25 per page. |

Every tool returns a typed object with a fixed set of keys (see `src/datagov_catalog_mcp/models.py`):

- `source` says where the data came from, when it was retrieved, how fresh it is, and what it cannot tell you.
- List results carry `has_more` and a `next_cursor` or `next_offset` for the next page. Page size is capped at 50.
- Each step of a request to Data.gov (connect, each read) times out after `UPSTREAM_TIMEOUT_SECONDS` (default 10). Responses are also capped at 5 MB.
- Tool calls are rate limited to `TOOL_CALLS_PER_SECOND` (default 2) with a burst of `TOOL_CALL_BURST` (default 10), per running copy of the server.

There is also one prompt (`find_data`) and one resource (`datagov://about`).

## Run it

Requires [uv](https://docs.astral.sh/uv/).

```bash
cp .env.example .env
uv sync
uv run python main.py
```

The server starts in stdio mode, which is how local clients launch it. To connect a desktop client, add this to its MCP configuration:

```json
{
  "mcpServers": {
    "datagov-catalog": {
      "command": "uv",
      "args": ["run", "datagov-catalog-mcp"],
      "cwd": "/absolute/path/to/this/repo"
    }
  }
}
```

Then ask: "What datasets does Data.gov have about broadband?"

To run over Streamable HTTP instead:

```bash
MCP_TRANSPORT=streamable-http uv run python main.py   # serves http://localhost:8000/mcp
```

Or in a container:

```bash
docker build -t datagov-catalog-mcp .
docker run -p 8080:8080 datagov-catalog-mcp           # serves http://localhost:8080/mcp
```

## Test

```bash
uv sync --group dev
uv run pytest tests/ -v
uv run ruff check .
```

The tests run offline. `tests/fixtures/` holds responses recorded from the live catalog API, and `tests/conftest.py` serves them in place of the network.

## Layout

```
src/datagov_catalog_mcp/
  app.py         builds the server and picks the transport
  config.py      settings from environment variables
  models.py      typed return shapes for the tools
  rate_limit.py  tool call rate limit
  utils.py       HTTP client, fixed to the catalog API origin
  routes.py      /health and /version
  tools/         one file per tool
  prompts/       find_data
  resources/     datagov://about
tests/           offline tests and recorded fixtures
eval/            empty for now
deploy/          deployment kits from the template
manifest.yaml    cloud.gov deployment
```

## Known gaps

This is where we stopped at the end of the hackathon.

- Only tested on localhost. Not yet deployed behind a real hostname.
- `/health` reports that the process is up. It does not check Data.gov.
- `server.json` and `SECURITY.md` still hold template placeholders.
- No evaluation of how well a model uses the tools.
- Continuous integration (CI) runs lint and tests only.

## License

[MIT](LICENSE).
