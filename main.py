"""Root entry point for local development.

Run locally:
    uv run python main.py

Or via the installed script:
    uv run scorecard-mcp
"""

from scorecard_mcp.app import main

if __name__ == "__main__":
    main()
