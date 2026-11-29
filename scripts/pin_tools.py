"""Rewrite tool-definitions.lock.json and the digest in server.json.

Run this after changing any tool definition:

    uv run python scripts/pin_tools.py

It refuses to run if the definitions changed and the version did not.
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path

from scorecard_mcp import __version__
from scorecard_mcp.app import mcp
from scorecard_mcp.tool_pins import tool_pins

ROOT = Path(__file__).resolve().parent.parent
LOCK = ROOT / "tool-definitions.lock.json"
SERVER_JSON = ROOT / "server.json"
META_KEY = "io.modelcontextprotocol.registry/publisher-provided"


def main() -> int:
    pins = asyncio.run(tool_pins(mcp))
    if LOCK.exists():
        old = json.loads(LOCK.read_text())
        if old["digest"] != pins["digest"] and old["version"] == __version__:
            print(
                "Tool definitions changed but the version is still "
                f"{__version__}. Bump the version first.",
                file=sys.stderr,
            )
            return 1

    LOCK.write_text(json.dumps({"version": __version__, **pins}, indent=2) + "\n")

    server = json.loads(SERVER_JSON.read_text())
    server["version"] = __version__
    server.setdefault("_meta", {})[META_KEY] = {"toolDefinitionsDigest": pins["digest"]}
    SERVER_JSON.write_text(json.dumps(server, indent=2) + "\n")
    print(f"Pinned {len(pins['tools'])} tools at version {__version__}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
