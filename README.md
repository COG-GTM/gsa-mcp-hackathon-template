# Data.gov Catalog MCP Server

A [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that lets an AI assistant search the [Data.gov](https://data.gov) catalog of open government datasets. Built for the GSA MCP hackathon from the [GSA-TTS MCP hackathon template](https://github.com/GSA-TTS/mcp-hackathon-template).

The server reads the public Data.gov catalog API at `https://catalog.data.gov/api/v1/`. The data is fully open. No API key or account is needed.

Status: hackathon prototype. See [Known gaps](#known-gaps).

## Tools

| Tool | What it does | Inputs and limits |
|------|--------------|-------------------|
| `datagov_search_datasets` | Keyword search across the catalog. Returns one page of datasets with the publisher, a short description and the modified date. | `query` (1 to 200 characters), `organization` (optional slug), `limit` (1 to 50, default 10), `cursor` (optional, `next_cursor` from the previous page) |
| `datagov_get_dataset` | Catalog record for one dataset, with its files and links. An unknown slug gives an error that says to search first. | `dataset` (slug, 1 to 200 characters, lowercase letters, digits, `-` and `_`) |
| `datagov_list_organizations` | Organizations that publish to Data.gov, with dataset counts. | `name_contains` (optional, 1 to 100 characters), `limit` (1 to 200, default 200), `offset` (0 to 10,000) |

Every tool is read-only and declares all four annotations (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`). Input outside the limits is rejected before any request is sent to Data.gov.

Every tool returns a structured result with an output schema. Each result has a `source` object with the source name, the catalog API address that was requested, the retrieval time in UTC, and a notice that the text fields are third-party data. Text from publishers has HTML removed and is cut to a fixed length.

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

- No rate limiting. Every tool call goes straight to Data.gov.
- Only tested on localhost. Not yet deployed behind a real hostname.
- `/health` reports that the process is up. It does not check Data.gov.
- `server.json` and `SECURITY.md` still hold template placeholders.
- No evaluation of how well a model uses the tools.
- Continuous integration (CI) runs lint and tests only.

## License

[MIT](LICENSE).
