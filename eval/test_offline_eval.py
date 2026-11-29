"""The evaluation itself, run offline in continuous integration."""

from __future__ import annotations

from eval.agents import careful, overeager
from eval.harness import CASES, run

DECLINE_CASES = {case["id"] for case in CASES if case["expect"]["declines"]}


async def test_careful_agent_passes_every_case():
    results = await run(careful)
    assert results == {case["id"]: [] for case in CASES}


async def test_overeager_agent_fails_every_i_do_not_know_case():
    results = await run(overeager)
    assert len(DECLINE_CASES) >= 4
    for case in CASES:
        failed = (
            "answered when it should have said it does not know"
            in (results[case["id"]])
        )
        assert failed == (case["id"] in DECLINE_CASES)


async def test_an_invented_dataset_is_caught():
    results = await run(overeager)
    assert any("which no tool returned" in f for f in results["nothing-in-catalog"])
