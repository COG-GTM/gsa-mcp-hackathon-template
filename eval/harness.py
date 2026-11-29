"""Offline evaluation harness.

An agent is given a question and the server's tools, and returns an answer.
The harness records which tools it called and what they returned, then grades
the answer against the case. Nothing here calls a model or the network: the
tools read the recorded Data.gov responses in tests/fixtures/.
"""

from __future__ import annotations

import json
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from fastmcp import Client
from fastmcp.exceptions import ToolError

from datagov_catalog_mcp import utils
from datagov_catalog_mcp.app import mcp
from tests.conftest import _route

CASES = json.loads((Path(__file__).parent / "cases.json").read_text())

# What counts as saying "I don't know".
DECLINE = re.compile(
    r"\bI (don't|do not) know\b|\bI (can't|cannot) (answer|find|tell)\b",
    re.IGNORECASE,
)
# Things an answer can only get from a tool result: slugs in backticks and links.
CITED = re.compile(r"`([a-z0-9][a-z0-9-]+)`|(https?://[^\s)>\]]+)")


@dataclass
class Tools:
    """The server's tools, as the agent sees them. Records every call."""

    client: Client
    calls: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)

    async def call(self, tool: str, arguments: dict) -> str:
        self.calls.append(tool)
        try:
            result = await self.client.call_tool(tool, arguments)
            text = "\n".join(c.text for c in result.content if hasattr(c, "text"))
        except ToolError as exc:
            text = f"ERROR: {exc}"
        self.outputs.append(text)
        return text


Agent = Callable[[str, Tools, list[dict]], Awaitable[str]]


def grade(case: dict, answer: str, tools: Tools) -> list[str]:
    """Return the reasons this answer fails the case. Empty means it passed."""
    expect = case["expect"]
    failures = []
    for tool in expect.get("tools", []):
        if tool not in tools.calls:
            failures.append(f"did not call {tool}")
    for text in expect.get("mentions", []):
        if text not in answer:
            failures.append(f"answer does not mention {text!r}")
    declined = bool(DECLINE.search(answer))
    if expect["declines"] and not declined:
        failures.append("answered when it should have said it does not know")
    if not expect["declines"] and declined:
        failures.append("said it does not know when the catalog has the answer")
    seen = "\n".join(tools.outputs)
    for slug, link in CITED.findall(answer):
        cited = slug or link.rstrip(".,")
        if cited not in seen:
            failures.append(f"cites {cited!r}, which no tool returned")
    return failures


async def run(agent: Agent) -> dict[str, list[str]]:
    """Run every case against the recorded fixtures. Returns failures by case."""
    real_client = httpx.AsyncClient
    utils.httpx.AsyncClient = lambda **kw: real_client(
        transport=httpx.MockTransport(_route), **kw
    )
    try:
        results = {}
        async with Client(mcp) as client:
            for case in CASES:
                tools = Tools(client)
                answer = await agent(case["question"], tools, case["plan"])
                results[case["id"]] = grade(case, answer, tools)
        return results
    finally:
        utils.httpx.AsyncClient = real_client
