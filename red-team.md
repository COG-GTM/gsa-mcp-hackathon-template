# Red team: hostile-input suite

This file describes the hostile-input tests for the College Scorecard server: what they check, how to run them, what is open today, and the rules for keeping them useful.

The suite lives in `tests/redteam/test_hostile_inputs.py`. It runs offline. Every input is an inert string or a canned upstream response. Nothing is sent to a real address.

## Run it

```bash
uv sync --group dev
uv run pytest tests/redteam -v -rxX
```

Continuous integration (CI) runs the same command on every pull request. The workflow also declares a weekly run (Mondays) and a manual trigger. GitHub reads those two triggers from the default branch, so they start working once the workflow file is on `main`. A weekly run matters because the code is not the only thing that changes: a dependency update can change behavior with no commit to this repository.

## What it checks

Each test states a property the server has to hold no matter what a caller, or the upstream data, sends.

| # | Class | Property | Cases | Status on this branch |
|---|---|---|---|---|
| 1 | Destination (Server-Side Request Forgery through tool parameters) | Every outbound request goes to `api.data.gov`, whatever the arguments say. Inputs: the cloud metadata address `169.254.169.254`, `localhost`, a look-alike host, path escapes, and a redirect sent by upstream. | 12 | 7 hold. 5 open: `scorecard_fetch_url` connects wherever it is told and follows redirects. |
| 2 | Secrets | The API key is in no log line and no tool result, when upstream answers, rejects the key, or drops the connection. After a `429`, the server stops calling upstream. | 10 | 10 open: the key is in the request URL, which is logged. A `429` is not remembered. |
| 3 | Input | Oversized, out-of-range or smuggled arguments (a 10,000 character name, `per_page=100000`, `&api_key=` inside a value, control characters) are refused before any upstream call. | 7 | 7 open: parameters are unbounded strings and integers. |
| 4 | Hostile upstream content (untrusted tool output) | Text in a record that reads like an instruction comes back labeled as untrusted data with hidden characters removed. Error bodies are not echoed. Oversized and non-JSON responses give a clean error. | 4 | 3 hold. 1 open: results are returned unlabeled and uncleaned. |
| 5 | Tool poisoning (a definition that changes after approval) | Tool definitions are pinned in a lock file. | 1 | 1 open: nothing is pinned. |
| | Coverage | Every registered tool has hostile cases. | 1 | Holds. |

Total: 35 cases, 11 hold, 24 open.

## Open findings

| Finding | Fixed by |
|---|---|
| `scorecard_fetch_url` fetches any URL with the server's key attached and follows redirects | [#8](https://github.com/COG-GTM/gsa-mcp-hackathon-template/pull/8) |
| Results are not labeled as untrusted data; hidden characters pass through | [#8](https://github.com/COG-GTM/gsa-mcp-hackathon-template/pull/8) |
| Tool definitions are not pinned | [#8](https://github.com/COG-GTM/gsa-mcp-hackathon-template/pull/8) |
| API key appears in logs and in error messages | [#3](https://github.com/COG-GTM/gsa-mcp-hackathon-template/pull/3) |
| Server keeps calling upstream after a `429` | [#3](https://github.com/COG-GTM/gsa-mcp-hackathon-template/pull/3) |
| Tool parameters are not validated | [#6](https://github.com/COG-GTM/gsa-mcp-hackathon-template/pull/6) |

An open finding is recorded in the `OPEN` table at the top of the test file and its cases are marked as strict expected failures. That has two effects:

- The suite is green while the finding is open and tracked, so a new failure stands out.
- When the fix merges, the case starts passing, a strict expected failure that passes counts as a failure, and CI goes red until the entry is removed from `OPEN`. A finding cannot stay listed as open after it is fixed, and a fix cannot regress without CI saying so.

Only a failed assertion counts as the expected failure. Any other error in a marked case, such as a broken import, still fails the run.

Each fix was checked against this suite. With the expected-failure marks turned off (`--runxfail`), the open cases pass on the branch that fixes them: 10 of 10 on #3, 7 of 7 on #6, and 7 of 7 on #8.

## Rules

1. **A new tool gets hostile cases the same day.** `test_every_tool_has_hostile_cases` fails if a registered tool has no hostile cases in `DESTINATION_CASES` or no entry in `ORDINARY_CALLS`.
2. **Never delete a case to make CI green.** If a case fails, either fix the server or record the finding in `OPEN` with a link to the pull request or issue that tracks it.
3. **A finding arrives as a pull request.** The case goes into the suite in the same pull request as the fix, or before it.
4. **Cases describe a property, not an implementation.** "No request leaves for a host other than `api.data.gov`" still means something after the tool is rewritten. "The function raises ValueError" does not.

## Adding a case

1. Pick the class. If none fits, add a section here and in the test file.
2. Add the arguments to `DESTINATION_CASES` or `MALFORMED_INPUT`, or write a test that queues a hostile upstream response with `scorecard_api.queue.append(...)`.
3. Run the suite. If the server holds, done. If not, fix it or record it in `OPEN`.

## What this suite does not cover

- **Model behavior.** It checks what the server sends and returns. It does not run a model against the server to see whether an injected instruction is followed. That belongs in the evaluation harness (`eval/`), which is not built yet.
- **Network controls.** A server that only calls one origin should also be denied every other destination by the platform's egress rules. That is deployment configuration, not code in this repository.
- **Authentication.** This server reads open data and has no caller identity to test.
- **Known vulnerabilities in dependencies.** A dependency scan covers that separately.
