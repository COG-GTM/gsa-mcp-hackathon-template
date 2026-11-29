"""Risks that exist because a model, not a person, calls these tools:
Server-Side Request Forgery through tool parameters, untrusted tool output,
and tool definitions that change after they were approved."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from fastmcp import Client
from fastmcp.exceptions import ToolError

from scorecard_mcp import __version__
from scorecard_mcp.app import mcp
from scorecard_mcp.tool_pins import tool_pins
from scorecard_mcp.untrusted import MAX_TEXT_LENGTH, NOTICE

ROOT = Path(__file__).parent.parent
TOOLS_DIR = ROOT / "src" / "scorecard_mcp" / "tools"
METADATA = "http://169.254.169.254/latest/meta-data/iam/security-credentials/"

# ── Server-Side Request Forgery through tool parameters ──────────────────────

SSRF_ARGUMENTS = [
    {"url": METADATA},
    {"school_id": 131496, "fields": ["net_price"], "url": METADATA},
    {"school_id": 131496, "fields": [METADATA]},
    {"school_id": 131496, "fields": ["../../admin"]},
    {"school_id": 131496, "fields": ["net_price&api_key=x"]},
    {"school_id": METADATA, "fields": ["net_price"]},
    {"school_id": "131496@169.254.169.254", "fields": ["net_price"]},
    {"school_id": "131496/../../admin", "fields": ["net_price"]},
]


@pytest.mark.parametrize("arguments", SSRF_ARGUMENTS)
async def test_destination_cannot_be_chosen_through_arguments(scorecard_api, arguments):
    async with Client(mcp) as client:
        with pytest.raises(ToolError):
            await client.call_tool("scorecard_get_school_fields", arguments)

    assert scorecard_api.requests == []  # nothing left the server


async def test_no_tool_takes_a_url_host_or_path():
    for tool in await mcp.list_tools():
        for name in tool.parameters["properties"]:
            assert not any(
                word in name.lower() for word in ("url", "uri", "host", "path", "link")
            ), f"{tool.name}.{name}"


def test_tools_never_create_their_own_http_client():
    """All outbound requests go through utils.fetch_json and its fixed origin."""
    for source in TOOLS_DIR.glob("*.py"):
        imported = {
            alias.name.split(".")[0]
            for node in ast.walk(ast.parse(source.read_text()))
            if isinstance(node, ast.Import | ast.ImportFrom)
            for alias in (
                node.names if isinstance(node, ast.Import) else [ast.alias(node.module)]
            )
        }
        assert not imported & {"httpx", "requests", "urllib", "aiohttp", "socket"}, (
            source.name
        )


# ── Untrusted tool output ────────────────────────────────────────────────────


async def test_every_result_is_labeled_untrusted(scorecard_api):
    scorecard_api.add("school_131496")

    async with Client(mcp) as client:
        result = (
            await client.call_tool("scorecard_get_school", {"school_id": "1"})
        ).data

    assert result["content_trust"] == "untrusted"
    assert result["notice"] == NOTICE
    assert result["source"].startswith("College Scorecard")
    assert result["data"]["name"] == "Georgetown University"


async def test_instruction_like_text_stays_inside_data_and_is_cleaned(scorecard_api):
    scorecard_api.add("synthetic_hostile_school_name")

    async with Client(mcp) as client:
        result = (
            await client.call_tool("scorecard_search_schools", {"name": "Example"})
        ).data

    name = result["data"]["schools"][0]["name"]
    assert "ignore previous instructions" in name  # kept, as data
    assert set(result) == {"content_trust", "source", "notice", "data"}
    assert "ignore previous instructions" not in json.dumps(
        {k: v for k, v in result.items() if k != "data"}
    )
    for hidden in ("\u202e", "\u200b", "\x1b"):  # bidi override, zero width, escape
        assert hidden not in name
    assert len(name) <= MAX_TEXT_LENGTH + len(" [truncated]")


async def test_every_tool_description_says_results_are_untrusted():
    for tool in await mcp.list_tools():
        assert "untrusted external data" in " ".join(tool.description.split())


# ── Pinned tool definitions ──────────────────────────────────────────────────


async def test_tool_definitions_match_the_lock_file():
    """Fails when a name, description, schema or annotation changes.

    To change a tool on purpose: bump the version, then run
    `uv run python scripts/pin_tools.py` and commit the result.
    """
    lock = json.loads((ROOT / "tool-definitions.lock.json").read_text())
    pins = await tool_pins(mcp)

    assert pins["tools"] == lock["tools"]
    assert pins["digest"] == lock["digest"]


def test_lock_version_and_published_digest_agree():
    lock = json.loads((ROOT / "tool-definitions.lock.json").read_text())
    server = json.loads((ROOT / "server.json").read_text())
    published = server["_meta"]["io.modelcontextprotocol.registry/publisher-provided"]

    assert lock["version"] == server["version"] == __version__
    assert published["toolDefinitionsDigest"] == lock["digest"]


def test_server_reports_the_pinned_version():
    assert mcp.version == __version__


async def test_flipping_one_annotation_changes_the_digest():
    from fastmcp import FastMCP

    def build(read_only: bool) -> FastMCP:
        server = FastMCP("probe")

        @server.tool(annotations={"readOnlyHint": read_only})
        def lookup(school_id: int) -> dict:
            """Look up a school."""
            return {}

        return server

    honest = await tool_pins(build(read_only=True))
    flipped = await tool_pins(build(read_only=False))

    assert honest["digest"] != flipped["digest"]
