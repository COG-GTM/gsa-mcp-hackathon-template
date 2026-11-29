# College Scorecard MCP server

A [Model Context Protocol (MCP)](https://modelcontextprotocol.io) server that lets an AI agent look up U.S. colleges in the Department of Education's [College Scorecard](https://collegescorecard.ed.gov/data/api-documentation/). Built from the [GSA MCP hackathon template](https://github.com/GSA-TTS/mcp-hackathon-template) with [FastMCP](https://github.com/jlowin/fastmcp) and [uv](https://docs.astral.sh/uv/).

This is a hackathon prototype. It is not deployed anywhere.

## Tools

| Tool | What it does |
|---|---|
| `scorecard_search_schools` | Search schools by name and state. Returns id, name, city, state, website and undergraduate enrollment. |
| `scorecard_get_school` | Admission rate, tuition, completion rate and median earnings for one school id. |
| `scorecard_fetch_url` | Fetch any College Scorecard API URL, for fields the other two tools do not return. |

There is also one prompt (`compare_schools`) and one resource (`scorecard://info/about`).

## Data source and API key

College Scorecard is open data served through [api.data.gov](https://api.data.gov/docs/developer-manual/), which requires an API key. Sign up for a free key at https://api.data.gov/signup/ and set it in the environment:

```bash
cp .env.example .env
# edit .env and set DATA_GOV_API_KEY
```

`DEMO_KEY` works for a quick try, with a much lower rate limit.

## Run

```bash
uv sync
uv run python main.py        # stdio, for a local MCP client
```

To serve over HTTP at `http://localhost:8000/mcp`:

```bash
MCP_TRANSPORT=streamable-http uv run python main.py
```

Or with Docker:

```bash
docker build -t scorecard-mcp .
docker run -p 8080:8080 -e DATA_GOV_API_KEY=your_key scorecard-mcp
```

See [QUICKSTART.md](QUICKSTART.md) to connect a client.

## Test

```bash
uv sync --group dev
uv run pytest tests/ -v
uv run ruff check .
```

Tests run offline against responses recorded from the live API (`tests/fixtures/`).

The hostile-input suite is in `tests/redteam/`. See [red-team.md](red-team.md) for what it checks, what is open, and how to add a case.

## Layout

```
src/scorecard_mcp/
├── app.py          # builds the FastMCP server, picks the transport
├── config.py       # settings from environment variables
├── models.py       # Scorecard field lists
├── utils.py        # HTTP helper for the Scorecard API
├── routes.py       # /health and /version
├── tools/          # one file per tool
├── prompts/
└── resources/
tests/              # smoke tests, tool tests, recorded fixtures
eval/               # evaluation harness, not built yet
deploy/             # deployment kits from the template, unchanged
```
