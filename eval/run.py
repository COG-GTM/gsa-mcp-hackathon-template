"""Run the offline evaluation: uv run python -m eval.run [careful|overeager]"""

from __future__ import annotations

import asyncio
import logging
import sys

from eval.agents import AGENTS
from eval.harness import run


def main() -> int:
    name = sys.argv[1] if len(sys.argv) > 1 else "careful"
    logging.disable(logging.ERROR)  # expected tool errors are part of the cases
    results = asyncio.run(run(AGENTS[name]))
    for case_id, failures in results.items():
        print(f"{'PASS' if not failures else 'FAIL'}  {case_id}")
        for failure in failures:
            print(f"      {failure}")
    passed = sum(not f for f in results.values())
    print(f"\n{name}: {passed} of {len(results)} cases passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
