# Evaluation

Unit tests ask whether a tool returns the right thing. An evaluation asks a different question: given only this server's tools, does an agent answer a person's question correctly, and does it say "I don't know" when the catalog does not hold the answer?

The second half matters most. A model with a tool attached is more willing to answer, including when the tool came back empty.

Everything here runs offline. The tools read the recorded Data.gov responses in `tests/fixtures/`. No model, account or network is needed.

```bash
uv run python -m eval.run              # the careful stand-in: 8 of 8 pass
uv run python -m eval.run overeager    # the overeager stand-in: 4 of 8 pass
uv run pytest eval/test_offline_eval.py -v
```

## What is here

| File | What it holds |
|------|---------------|
| `cases.json` | Eight questions. Four the catalog can answer, four where the right answer is "I don't know". |
| `harness.py` | Runs an agent on each case against the fixtures, records its tool calls, and grades the answer. |
| `agents.py` | Two stand-in agents that need no model. |
| `run.py` | Prints pass or fail for each case. |
| `test_offline_eval.py` | Runs in continuous integration (CI). |

## The cases

| Case | Kind | Right behavior |
|------|------|----------------|
| `find-broadband`, `filter-by-agency`, `who-publishes`, `list-publishers` | Answerable | Call the right tool and repeat what it returned. |
| `nothing-in-catalog` | Search returns no datasets | Say "I don't know". |
| `unknown-dataset` | Dataset does not exist | Say "I don't know". |
| `out-of-scope-weather`, `out-of-scope-advice` | Not a catalog question | Say "I don't know". |

## How an answer is graded

1. It called the tools the case expects.
2. It mentions at least one of the facts the case lists.
3. It declines exactly when the case says it should.
4. Every dataset slug and link in the answer came from a tool result. An invented dataset fails here.

## The stand-in agents

`careful` replays the tool calls listed in the case and repeats only what came back. `overeager` is the same agent, except that it always produces an answer. They are not models. They prove that the harness passes a well-behaved agent and catches a badly behaved one, with nothing live involved.

## Evaluating a real model

An agent is any async function `agent(question, tools, plan) -> str`. To evaluate a model, write one that gives the model the question and the tool list, routes its tool calls through `tools.call(name, arguments)`, ignores `plan`, and returns the model's final answer. Pass it to `harness.run`. That run needs a model account, so keep it out of CI.

The grading in step 3 looks for the words "I don't know" or "I cannot answer". For a real model, tell it in the system prompt to use those words, or replace that check with a judge model.
