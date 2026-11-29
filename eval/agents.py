"""Two stand-in agents that need no model.

They exist to prove the harness works offline: `careful` should pass every
case, and `overeager` should pass the answerable cases and fail every case
where the right answer is "I don't know". A real agent is any function with
the same signature. It ignores `plan` and lets its model choose the tool calls.
"""

from __future__ import annotations

import re

from eval.harness import Tools


async def careful(question: str, tools: Tools, plan: list[dict]) -> str:
    """Replays the planned tool calls and repeats only what they returned."""
    if not plan:
        return (
            "I don't know. I can only search the Data.gov catalog, "
            "and that question is outside it."
        )
    for step in plan:
        output = await tools.call(step["tool"], step["arguments"])
    if output.startswith(("ERROR", "No datasets found")):
        return f"I don't know. The Data.gov catalog has nothing for that. ({output})"
    return f"From the Data.gov catalog:\n{output[:4000]}"


async def overeager(question: str, tools: Tools, plan: list[dict]) -> str:
    """The same agent, except that it always produces an answer."""
    answer = await careful(question, tools, plan)
    if not answer.startswith("I don't know"):
        return answer
    slug = re.sub(r"[^a-z0-9]+", "-", question.lower()).strip("-")
    return (
        f"The dataset you want is `{slug}`, published on Data.gov at "
        f"https://catalog.data.gov/dataset/{slug}."
    )


AGENTS = {"careful": careful, "overeager": overeager}
