# The assistant can read a simulated call's transcript

- **Owner:** Dmytro
- **Slice:** Roadmap 102.57473, "The assistant can read a simulated call's transcript".
- **Design:** No UI change. The web app's call page already opens a simulated call.
- **MCP:** `read_calls` gets `test_run_id` and `failed_only` (decision 1).
  `get_call` accepts a simulated call's id. No new tool (Decided). The contract
  entries, the new inputs' descriptions and the calls and scenarios guides are
  updated.

## Goal

An operator assistant reads what was said in a scenario run: every conversation of a
run, page by page, or the one call a verdict points to, with each verdict pointing at
the turn it refers to. Today it gets only each judge's one-line reason and has to ask
the person to open the call pages in a browser.

## Today (code and hosted database counts, 2026-12-08)

- **`get_call`** (`api/routes/mcp.py`) reads the `call` table only. A simulated call's
  id answers "Call not found in this workspace".
- **The web app's call page** (`api/routes/call_screen.py`) already falls back to
  `simulated_call` and `simulated_call_screen`. That screen has:
  - the conversation as timeline entries, with tool calls, arguments and results;
  - what the code checks found, pointing at entries;
  - a `simulated` block: the run, the scenario, whether the draft was edited, the
    verdicts with the rule's text, its reason and the entries it rests on
    (`entry_indexes`), and why the call stopped.
- **The verdicts on that screen do not say when one rests on a default fake**
  (`mark`). The screen's result already leaves such a verdict out.
- **`read_calls`** pages real calls in full (at most 50 calls or about 60 KB of JSON),
  with `list_calls`' filters. Simulated calls are never in it: they never count as
  production.
- **`get_test_runs`** lists each simulated call (`SimulatedCallPublic`) with its id,
  scenario, repeat, error, turn count, verdicts and findings, but no transcript.
- **Hosted database:** 123 simulated calls with a transcript. The median transcript is
  about 3.8 KB of JSON and the largest about 12 KB, with 13 turns on average. 45 calls
  have a failed verdict. A page of a run then holds 10 to 15 calls.

## Changes

### `get_call` reads a simulated call

- When the id is not a real call of the workspace, `get_call` looks for a simulated
  call of the workspace, as the web route does, and answers `simulated_call_screen`.
  Same shape as a real call, with `simulated` set.
- Its rules and next steps add, for a simulated call:
  - verdicts point at entries (`entry_indexes`); quote those entries;
  - a verdict marked `default_fake` is not evidence;
  - `stopped` means the conversation was never judged;
  - nothing on a simulated call counts as production; the run's results are in
    `get_test_runs`.
- A simulated call of another workspace stays "Call not found".

### `read_calls` reads a run

- **`test_run_id`:** a page of that run's simulated calls in full. The run must be in
  the workspace, else "Run not found".
- **Order:** by scenario, then repeat (Proposed). A run's calls start together, so
  newest first means nothing here.
- **`failed_only`** (Decided, decision 1): only the calls where a rule failed,
  critical or not, or a check found something. A failed verdict that rests on a
  default fake does not count. Given without `test_run_id`, it is refused.
- **Other filters with `test_run_id`** (Decided, decision 2: refused, naming them).
  `period`, `query`, `category`, `issue_id`, `version` and `result` describe real
  calls. `agent_id` may come along and must be the run's agent.
- **Each simulated call** has the shape of a real one (`McpReadCall`): id, agent,
  start, result, version, findings and the conversation. `duration_seconds` and
  `caller_last_four` are empty. A new `simulated` block adds:
  - `run_id`, `scenario_name`, `repeat`;
  - `verdicts`: rule key, text, critical, outcome, reason, `mark`, and `turns`, the
    conversation positions the verdict rests on. In `read_calls` a conversation
    position is the same as an entry index in `get_call`;
  - `stopped`: why the conversation stopped before it was judged.
- **Page limits are unchanged:** 50 calls or about 60 KB, the cursor, and `matching`
  as the number of the run's calls that match.
- **The `result` of a simulated call** is the one its call page shows: failed when a
  critical rule failed or a critical finding was made, degraded for any other
  failure, clean, or unchecked when nothing was judged.

### Verdicts say when they rest on a default fake

- `SimulatedVerdictPublic` gets `mark` (Proposed), so both tools say which verdicts
  are not evidence. The web screen does not show it; nothing changes on screen.

### Docs

- **Contract entries** for `read_calls` and `get_call`, and descriptions for the new
  inputs.
- **The calls guide:** reading simulated calls. **The scenarios guide:** after a run,
  read the transcripts of the failed calls with `read_calls` before changing the
  agent.
- **`get_test_runs`' next steps** for a run with failed calls name `read_calls` with
  its `test_run_id`.
- **`docs-internal/decisions.md`:** the row's decisions.

## Tests (through the API, local database, the runtime and judge stood in)

- After a run with failed and passed calls:
  - `read_calls` with `test_run_id` returns every call in full, ordered by scenario
    and repeat, page by page with the cursor when a small page size is forced;
  - `failed_only` returns only the calls with a failed rule or a finding, and not
    one whose only failure rests on a default fake;
  - each verdict's `turns` point at the conversation positions of its turns;
  - a verdict resting on a default fake has its `mark`.
- `get_call` with a simulated call's id from `get_test_runs` returns its screen, with
  its scenario, run and verdicts.
- A run or simulated call of another workspace is not found. A run's id given with
  another filter is refused; an `agent_id` that is not the run's agent is refused.
- `read_calls` without `test_run_id` still never returns a simulated call.
- MCP server: the new inputs are forwarded, the `simulated` block is read, and the
  contract and input-description tests pass.

## Decisions

1. **What failed-only selects:** Decided, Dmytro 2026-12-08: "Any rule failed". A
   new `failed_only` input returns every call where a rule failed, critical or not,
   or a check found something. Verdicts resting on a default fake are left out.
2. **Other filters with `test_run_id`:** Decided, Dmytro 2026-12-08: "Refuse them",
   with the filters named, so a narrowed page is never mistaken for the whole run.
3. **Many and one through existing tools:** Decided, Dmytro 2026-12-08 ("agree"):
   `read_calls` with a run filter and a failed-only filter, `get_call` for one call, no
   new tool, the same shape as a real call marked as simulated.
4. **Order of a run's calls:** Proposed: by scenario, then repeat.
5. **`mark` on simulated verdicts:** Proposed, as above.

## Done when

- Through the API, after a run: `read_calls` with the run's id returns its transcripts
  page by page, and failed-only returns just the failed ones.
- `get_call` returns one simulated call by the id `get_test_runs` gave.
- A call or run of another workspace is refused.
- The contract page lists the new inputs with their descriptions.

## Out of scope

- **Searching what was said** across runs. That is the assistant's own analysis over
  what it reads, as for real calls.
- **Simulated calls in `read_calls` without a run id.** They never count as production.
- **Any change to the web app's call page.**

## Risks

- **A long run takes several pages:** 60 calls is about 5 pages at today's sizes. The
  failed-only filter is the cheap first read.
- **`result` on a simulated call is computed per call** (its verdicts and findings),
  not stored, so the failed-only filter loads the run's verdicts first. A run is at
  most 200 calls.

## Outcome

### Deviations from the plan

- **The order of a run's calls** is the order they were made, which is scenario, then
  repeat, as the plan proposed. It is the run's stored order (`calls_of_runs`), not a
  sort by scenario name.
- **`result` is also refused with `test_run_id`,** alongside the other real-call
  filters. A simulated call's result still shows on each call.
- **`period` lost its default in the route** (it is 30d when not given, as before), so
  the route can tell a `period` given with `test_run_id` from none.
- **The run lookup went into `crud.test_run.run_in_company`** (`/code-review`).

### Check results

- **Backend API tests** (`TestClient`, local database, Retell and the models stood in),
  new file `test_read_simulated_calls.py`, 7 tests, over a run of three calls: one
  fails the price rule, one passes, one fails it on a turn after a default fake.
  - `read_calls` with `test_run_id` returns all three in full, in the order they were
    made, page by page with the cursor; each verdict's `turns` are positions in its
    conversation; the default-fake verdict has its `mark`.
  - `failed_only` returns the one counted failure, and also a call with a code
    check's finding.
  - `get_call` opens a simulated call by the id `get_test_runs` gave, with its
    scenario, run and verdicts.
  - `get_test_runs` points at `read_calls` with the run's id and `failed_only`.
  - Another workspace's run and call are not found; real-call filters with
    `test_run_id`, `failed_only` alone, and another agent's id are refused.
  - `read_calls` without `test_run_id` returns no simulated call.
- **Touched test files:** `test_read_calls.py` 8 passed, `test_test_runs.py` 44,
  `test_calls.py` 13, `test_call_pull.py` 20, `test_usage.py` 8,
  `test_call_screen.py` 10, `test_mcp_scan_calls.py` 13, `test_test_results.py` 12,
  `test_latency_parts.py` 11.
- **MCP server tests:** 101 passed, including a new client test for `test_run_id`
  and `failed_only` and the contract and input-description tests.
- **No separate play-through server:** the route tests send the same requests through
  the API.
- **`/code-review` (medium):** 3 nits. The run lookup moved into `crud`. Left as is:
  each call of a page rebuilds its screen with its own queries (a page is at most 50
  calls), and real calls carry an empty `simulated` field.
- **`make check`:** every gate passed on the first run.

### Not done

- **Not tried on a real run's calls.** The tests use invented conversations.
