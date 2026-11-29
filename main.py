"""Root entry point for local development.

Run locally:
    uv run python main.py

Or via the installed script:
    uv run case-status-server
"""

from case_status_server.app import main

if __name__ == "__main__":
    main()
