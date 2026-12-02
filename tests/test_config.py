"""The server must not start without its upstream service key."""

from __future__ import annotations

import os
import subprocess
import sys

import pytest


def _start(tmp_path, key: str | None) -> subprocess.CompletedProcess[str]:
    """Import the server in a clean process, away from any local .env file."""
    env = {k: v for k, v in os.environ.items() if k.upper() != "CASE_API_KEY"}
    if key is not None:
        env["CASE_API_KEY"] = key
    return subprocess.run(
        [sys.executable, "-c", "import case_status_server.app"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


@pytest.mark.parametrize("key", [None, "", "   "])
def test_refuses_to_start_without_service_key(tmp_path, key):
    result = _start(tmp_path, key)
    assert result.returncode != 0
    assert "CASE_API_KEY is not set" in result.stderr


def test_starts_with_service_key(tmp_path):
    result = _start(tmp_path, "a-real-key")
    assert result.returncode == 0, result.stderr
    assert "a-real-key" not in result.stderr
