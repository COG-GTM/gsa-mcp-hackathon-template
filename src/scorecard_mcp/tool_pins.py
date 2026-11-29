"""Hash every tool definition so a change to one cannot go unnoticed.

A client or gateway approves a tool by reading its definition: name,
description, input and output schema, and annotations. If any of that changes later
(a new sentence in the description, a flipped readOnlyHint), the approval
is stale. tool-definitions.lock.json records a SHA-256 of each definition
and one digest over all of them. The digest is also published in
server.json and at /version, so a consumer can pin it and re-review when
it changes.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from fastmcp import FastMCP

PINNED_KEYS = (
    "name",
    "title",
    "description",
    "inputSchema",
    "outputSchema",
    "annotations",
)


def _sha256(value: Any) -> str:
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(canonical.encode()).hexdigest()


async def tool_pins(mcp: FastMCP) -> dict[str, Any]:
    """Return {"tools": {name: hash}, "digest": hash of all of them}."""
    tools = {}
    for tool in await mcp.list_tools():
        definition = tool.to_mcp_tool().model_dump(
            mode="json", by_alias=True, exclude_none=True
        )
        tools[tool.name] = _sha256({k: definition.get(k) for k in PINNED_KEYS})
    tools = dict(sorted(tools.items()))
    return {"tools": tools, "digest": _sha256(tools)}
