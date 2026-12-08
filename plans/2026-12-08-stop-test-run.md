# A test run can be stopped through MCP

- **Owner:** Dmytro
- **Slice:** Roadmap 102.57474, "A test run can be stopped through MCP".
- **Design:** No new control. The tests tab shows a stopped run with the line it
  already shows for a failed one ("Stopped: …").
- **MCP:** `run_scenarios` gets an optional input, `stop`: the id of a run to stop
  (Decided, decision 2). The contract entry, the input's description and the
  scenarios guide are updated.

## Goal

The assistant can stop a test run that is going wrong (the wrong version, Retell
answering 429, a scenario set too large) without waiting for it to finish. A stop
starts no new simulated call, ends the calls in progress, keeps what finished
readable, and says what the run cost so far.

## Today (code and hosted database counts, 2026-12-08)

- **No stop exists.** `RunStatus.CANCELLED` is in the enum but nothing sets or reads it.
- **A run lives in the process that started it** (`launch`, an asyncio task). Every
  30 s it writes a heartbeat. `fail_stale_runs` marks a run failed when its process has
  been silent too long. With more than one server process, a stop request can land
  on a process that is not running the run.
- **Calls run under a semaphore** (`concurrency`, default 5). A call is marked
  started when it gets a slot (`_simulate`). `_execute` ends by marking the run
  completed whatever its status is then.
- **The Retell text runtime already checks a cancel event** before each turn and ends the
  conversation with the marker `[platform: run cancelled]`. `_execute` passes
  `cancel_event=None`. A call that ends on a marker is not judged. Its error is "The
  conversation stopped: …", and its cost so far is recorded.
- **Only a completed full run verifies a version** (`version_tested`). A failed run's
  finished calls keep their verdicts.
- **The tests tab** shows pending and running runs with progress, and a failed run as
  "Stopped: <detail>". Any other status gets the completed layout.
- **Hosted database:** 4 runs (2 completed, 1 failed, 1 running); 21 calls per run at
  the median, 60 at most.

## Changes

### Stopping

- **The input.** `run_scenarios` with `stop` set to a run id stops that run and starts
  nothing (Decided, decision 2). No other input may go with it. The backend route is
  `POST /mcp/workspaces/{workspace_id}/agents/{agent_id}/test-runs/{run_id}/stop`.
- **Who can stop.** Anyone who can run scenarios in the workspace, through the same
  checks as `run_scenarios`. A run of another agent or workspace is not found.
- **What the stop writes**, in one transaction on the run row:
  - Status `cancelled`.
  - `status_detail`: "Stopped by <person> through <assistant>".
  - `completed_at`: now.

  The row changes only while the run is pending or running. A run that has already
  ended is refused with its status and a next step to read it.
- **The running process notices** through the database, so the stop works whichever
  process gets it (Proposed):
  - Its heartbeat loop reads the run's status every 5 s and writes the heartbeat every
    30 s, as today.
  - When the status is `cancelled`, it sets the run's cancel event, which `_execute` now
    creates and passes in place of `None`.
- **No new call starts after the stop** (Done when). When a call gets a slot,
  `_simulate` checks the cancel event and reads the run's status. If the run is
  stopped, it returns without marking the call started. Calls not started are dropped
  and stay unstarted: they count in `calls`, not in `started` or `finished`.
- **Calls in progress end** (Decided, decision 3: at their next turn):
  - They end through the existing cancel check, with their transcript so far and its
    cost.
  - They are not judged. Their error reads "The conversation stopped: the run was
    stopped" (the marker's words change from "run cancelled").
  - A call whose conversation has ended and is with the judge finishes and keeps its
    verdicts.
- **The end of the run keeps the stop.** `_finish` writes `completed` or `failed` only
  while the run is still running. `fail_stale_runs` already leaves a cancelled run
  alone.

### What the assistant reads

- **The stop's answer:**
  - Finished calls kept, with their verdicts.
  - Calls in progress, which are ending.
  - Calls dropped.
  - Caller messages and their cost so far. The ending calls add the messages they
    finish with.

  Next steps: follow the ending calls with `get_test_runs` and `status_only`, then read
  the finished results.
- **`get_test_runs`** lists a stopped run with status `cancelled` and its detail.
  - Its steps say who stopped it, how many calls finished with verdicts (readable in
    the run), and to start again with `run_scenarios`.
  - It gives no run result and verifies no version, like a failed run.
  - `status_only` says the same in one line.
- **Stopping a run that has stalled** (its process gone) marks it stopped like any
  other. Nothing is running to notice.

### Web app

- **The tests tab** shows a `cancelled` run as "Stopped: <detail>", the line a failed
  run gets. One condition in `tests-tab.tsx`.
- **No stop button** (Decided, decision 1: MCP only for now).

### Docs

- **`run_scenarios`:** its contract entry and the `stop` input's description in
  `contract.py` and `app.py`.
- **The scenarios guide:** when to stop a run, and what stays.
- **`docs-internal/testing.md`:** how a stop reaches the running process.
- **`docs-internal/decisions.md`:** the row's decisions.

## Tests (through the API, local database, the runtime and judge stood in)

- A run with more calls than its concurrency, its runtime held at a turn. After the
  stop:
  - The answer counts finished, ending and dropped calls, and the cost so far.
  - The run is `cancelled` with its detail.
  - No further call is marked started.
  - Calls in progress end with the stopped error and no verdicts.
  - Finished calls keep their verdicts, readable through `get_test_runs`.
- A stop written straight to the database (as from another process) is noticed by the
  heartbeat loop, and the cancel event is set. The interval is shortened in the test.
- The run's end does not overwrite `cancelled`.
- Stopping a completed, failed or already stopped run is refused with its status.
- A run of another workspace or agent answers not found.
- `stop` with any other input is refused.
- `get_test_runs` steps and `status_only` for a stopped run. A stopped full run does not
  verify its version.
- The MCP server: the `stop` input is forwarded, and the contract and input-description
  tests pass.

## Decisions

1. **Web app or MCP only:** Decided, Dmytro 2026-12-08: "MCP only for now". He had
   already said "need a way to stop at least by MCP". A stop button needs a design
   first (rule 9).
2. **Where the stop lives:** Decided, Dmytro 2026-12-08: a "`stop` input on
   run_scenarios". `get_test_runs` stays read-only, and no new tool is added.
3. **Calls in progress:** Decided, Dmytro 2026-12-08: they "end at their next turn".
   They are not judged, and their cost so far is kept.
4. **The status value:** Proposed: the existing `cancelled`, described as "stopped" in
   every answer. No migration (the column is a VARCHAR).
5. **How a stop reaches the running process:** Proposed: through the run row, read
   every 5 s by the process running it, and once more before each call starts.

## Done when

- Through the API, a running run is stopped.
- No new simulated call starts after the stop.
- Calls in progress end.
- Finished results stay readable through `get_test_runs`.
- The stop's answer reports the cost so far.
- The contract page lists the `stop` input with its description.

## Out of scope

- **A stop button in the web app** (decision 1).
- **Retell's 429s** despite the per-process `RequestPacer`. A stop lets the assistant
  end a run that hits them; pacing across processes is its own work.
- **Resuming a stopped run.** Running the scenarios again starts a new run.

## Risks

- **Up to 5 s between the stop and calls in progress ending** when the stop lands on
  another process. No new call starts in that time: each call reads the status before
  it starts.
- **One extra status read per call** and one every 5 s per running run. Small next to
  a call's turns.
- **A call in judging when the stop comes** finishes and is charged for its judge.

## Outcome

### Deviations from the plan

- **No separate stop route.** `stop` goes in the body of the same
  `POST …/test-runs` that starts runs, so the backend, not the MCP adapter, refuses
  `stop` with `set`, `scenario_ids`, `all`, `repeats` or `version`. `repeats` became
  optional for this (3 when not given, as before).
- **A stopped run's verdicts count only in that run.** The plan said in one place that
  they count in the version's results. They do not: a version's results come from its
  latest completed full run only, as for a failed run. The answers say so.
- **The answer counts `errors` apart from `finished`:** calls that had finished with
  an error and no verdicts (found in `/code-review`).
- **A stopped run's calls in progress count as `running` for 2 minutes after the
  stop,** so `status_only` can be polled until they have ended. After that, a call
  still unfinished was lost with its process and counts nowhere, as for a failed run.
- **The run row is also locked when a run starts and ends,** so neither overwrites a
  stop that comes at that moment. The stop re-reads the row under its lock
  (`/code-review`: the session held the status read a moment earlier).
- **The marker of a call ended by a stop** reads "the run was stopped" (was "run
  cancelled", never used before).

### Check results

- **Backend API tests** (`TestClient`, local database, Retell and the models stood in),
  new file `test_stop_test_run.py`, 5 tests:
  - A run stopped mid-way: no call starts after the stop; the call in progress ends at
    a turn without verdicts; the finished one keeps its verdicts, readable through
    `get_test_runs`; the answer gives the counts and the cost so far. Passed three
    runs in a row.
  - A stop written by another process is read by the run's own check, which sets the
    cancel event; the run's end does not overwrite it; a call in progress counts as
    ending.
  - A run stopped before it starts never starts.
  - Refusals: other inputs with `stop`, an unknown run, a run already completed, failed
    or stopped, and another agent's run.
- **Touched test files:** `test_test_runs.py` 44 passed (the heartbeat test takes the
  new stop event), `test_test_results.py` 12, `test_tests_tab.py` 6, `test_usage.py` 8.
- **MCP server tests:** 100 passed, including a new client test for `stop` and the
  contract and input-description tests.
- **No separate play-through server:** the route tests send the same requests through
  the API.
- **`/code-review` (medium):** 3 findings. The stale status under the lock and the
  answer counting errored calls as finished were fixed. `session` given with `stop` is
  ignored, left as is: it only names the session.
- **`make check`:** every gate passed on the second run (backend tests 1,510 passed;
  MCP server 100). The first run failed only the plan gate (it started before this
  Outcome was written) and the generated-client gate, which regenerated the client.

### Not done

- **Not tried against a real Retell account or with two server processes.** The
  cross-process path is covered by a test that writes the stop straight to the row.
- **A stop button in the web app** (decision 1).
