# Simulations cap open Retell requests per connection, not requests per 2 seconds

- **Owner:** Dmytro
- **Slice:** Roadmap 102.57472, "Simulations cap open Retell requests per connection,
  not requests per 2 seconds".
- **Design:** No UI change.
- **MCP:** No tool changes. The scenarios guide's line on `throttled` and on how many
  calls run at once is updated.

## Goal

A big scenario run loses no calls to Retell's "Too many API requests" or to the
10-minute limit. Connexity keeps at most N playground requests open at once per Retell
connection, across every run, workspace and backend instance. A big run is slower but
complete.

## Today (code, and hosted runs of 2026-12-08 as the row records them)

- **`PLAYGROUND_PACER`** (`services/retell.py`) lets at most 8 playground requests
  start in any 2 seconds per API key. It is held in the process, so each backend
  instance paces on its own (Decided 2026-11-20; Retell's current docs do not state
  that figure).
- **`SIMULATION_CONCURRENCY`** (default 25) is a semaphore per run: up to 25
  conversations of one run at once. Two runs on the same key add up.
- **What Retell refused follows how many conversations were open at once, not the
  start rate:**

  | At once | Refusals | Calls lost |
  |---|---|---|
  | 25 | 202 of about 420 requests | 16 to 429, 4 to the 10-minute limit |
  | 20 | 50 | 2 to 429 |
  | 5 | 1 | none |

- **A refused request** is retried up to 4 times with backoff, and counted in the
  call's `throttled`.
- **A playground answer's `latency_ms`** is measured from before the pacer's wait, so
  time waiting in Connexity's queue reads as the agent's time (`agent_s` in a call's
  timing).
- **The 10-minute limit** (`CONVERSATION_CAP_MS`) is measured from the conversation's
  start, waits included.

## Changes

### The cap

- **At most N playground requests per Retell connection are waiting for an answer at
  any moment** (Decided). The next one waits in Connexity's queue until one is
  answered.
- **N** (Decided, decision 1): one backend setting, `RETELL_PLAYGROUND_OPEN`, default
  5, the same for every connection. It is added to `.env.example`.
- **One count per connection, held in the database** (Decided), so every run, every
  workspace on the same Retell account and every backend instance share it.
  - **A connection is its API key.** The table holds the key's SHA-256, never the key.
    Two workspaces that paste the same key share one count (Proposed: Retell gives no
    account id to group by).
  - **A new table, `retell_request_slot`:** a row per key and slot number (0 to N-1),
    with `held_until` and a holder token. It is not tenant-owned (it is shared across
    workspaces by key), so it has no `company_id`.
  - **Taking a slot:** one transaction picks a free or expired slot with
    `FOR UPDATE SKIP LOCKED`, sets `held_until` to now plus a lease and the holder
    token, and commits. With none free, the request sleeps a short, jittered moment
    and tries again.
  - **Giving it back:** when Retell answers, or the request fails, the holder clears
    its own slot.
  - **The lease** (Proposed: 60 seconds, four times the request's 15-second timeout):
    a slot held by a process that crashed frees itself.
- **Every playground request takes a slot, a retry included.** Other Retell reads
  (versions, agent settings) do not: they are few and not where the refusals came
  from (Proposed).
- **The 8 per 2 seconds pacer is deleted** (Decided), with its test hook.
- **A 429 that still comes** is retried and counted in `throttled` as today
  (Proposed), so N can be tuned from data.
- **`SIMULATION_CONCURRENCY` stays** as the number of conversations a run keeps
  going. Their requests share the cap: between turns a conversation holds no slot.

### Waiting is not the agent's time

- **A call waiting in the queue does not count toward its 10-minute limit** (Decided,
  decision 2). Each request reports how long it waited for a slot, and the
  conversation's clock leaves that out.
- **A playground answer's `latency_ms` starts when the request leaves Connexity**, not
  when it began waiting. Waiting shows in the call's `server_s` ("Connexity's own
  server, mostly waiting for its turn"), not in `agent_s`.

### Docs

- **`docs-internal/testing.md`:** the cap replaces the pacer paragraph.
- **The scenarios guide:** calls of a big run wait their turn for Retell; `throttled`
  should be near zero, and a run's time grows with its size.
- **`docs-internal/data-model.md`:** the new table.
- **`docs-internal/decisions.md`:** the row's decisions.

## Tests (local database, Retell mocked with respx)

- **Shared across runs:** two runs on the same key, with Retell's answers held open,
  never have more than N requests open together. With N reached, the next request
  waits, then goes when one is answered.
- **Separate keys** do not share a count.
- **Across processes:** a slot held by another holder (written straight to the table)
  counts. An expired lease is taken over.
- **Always given back:** after a 429, a 5xx, a network error and a success, no slot is
  left held.
- **A run of 50 calls** with N held low and slow answers finishes with no call lost to
  the cap or to the 10-minute limit. Waiting is left out of the limit and of
  `agent_s`.
- **A 429** is still retried and counted.
- **Most tests run with the cap off,** as they run with the pacer off today. The cap's
  own tests turn it on.

## Decisions

1. **The starting N:** Decided, Dmytro 2026-12-09: "One setting, 5". A backend
   setting, the same for every connection, tuned later from the `throttled` counts.
2. **Queue time and the 10-minute limit:** Decided, Dmytro 2026-12-09: "No, leave it
   out". The limit measures the conversation only; waiting shows as Connexity's time.
3. **Per connection, in the database, pacer removed:** Decided, Dmytro 2026-12-09
   (the row).
4. **A connection is its API key, stored hashed:** Proposed.
5. **Only playground requests take a slot:** Proposed.
6. **429s still retried and counted:** Proposed.

## Done when

- Through the API, two runs on the same Retell connection never have more than N
  requests open at once together.
- With N reached, a further request waits and then goes.
- A run of 50 calls finishes with no call lost to the cap or to a timeout from
  waiting.

## Out of scope

- **The backend's `SIMULATION_CONCURRENCY` setting on Cloud Run** (Dmytro's setting).
  The row suggests 5 until this ships.
- **Retell's 402 "Credit balance exhausted"** (13 calls on 2026-12-08). It is not a rate
  limit.
- **Caps for other platforms.** Only Retell runs simulations today.

## Risks

- **Database round trips:** two short transactions per playground request (take and
  give back), about 850 for a run of today's largest size. Waiting adds a read every
  short moment per queued request. They are sync calls from async code, as the run's
  other writes are.
- **A run's wall time grows with its size** (about N requests at a time). The run's
  stall detection reads progress from calls starting and finishing, and from its
  heartbeat; the heartbeat keeps beating while calls wait.
- **A key changed in Retell** starts a new count. The old one's rows stay, all free.

## Outcome

### Deviations from the plan

- **Requests queue in the process first** (`/code-review`). Within one backend
  instance, requests wait on a semaphore of N per key, so at most N per instance look
  in the database. They look from a worker thread. As planned, the database count
  alone would have had every waiting request poll it from the event loop.
- **A request still waiting when its run is stopped gives up and sends nothing**
  (`/code-review`). The call ends with the run's stop marker, like a call stopped
  between turns.
- **A request has 30 seconds in all**, half the slot's 60-second lease, so a slow
  answer cannot outlive its slot (`/code-review`). It is retried like a network error.
- **A database error taking or giving back a slot is logged.** Taking tries again at
  the next look, and giving back is left to the lease. Slots removed while a server
  runs are made again (`/code-review`).
- **The stop marker** is one constant shared by the two places that write it.

### Check results

- **Backend API tests** (local database, Retell mocked with respx), new file
  `test_retell_open_requests_cap.py`, 12 tests, cap on at 2 per connection:
  - **Two runs of 25 calls on the same key**, through the run itself: never more than 2
    requests open together, all 50 calls finish with no error, and slot waits are left
    out of the agent's time. The conversation limit is set to 2 seconds while calls
    wait several. With the waiting counted again, all 50 calls stop at the limit, so
    the test fails without the change.
  - **Eight requests at once on one key:** 2 open at most; the rest wait and report
    their wait apart from Retell's time.
  - **Across servers:** slots held by another server (written to the table) count.
    Another key goes straight through, and the waiting request goes once one is
    freed. A lease past its time is taken over.
  - **Always given back:** after an answer, a 429 then an answer (counted in
    `throttled`), four 500s, four network errors and a 400.
  - A request waiting when its run is stopped gives up without sending. Slots removed
    while running are made again. A request past 30 seconds is cut and its slot given
    back.
- **Touched test files:** `test_test_runs.py`, `test_stop_test_run.py`,
  `test_read_simulated_calls.py`, `services/test_retell.py` and
  `services/eval_runtimes/test_retell.py`: 61 passed. The schema-drift tests passed.
- **No separate play-through server:** the run test drives the same code the API's
  background run does.
- **`/code-review` (high):** 2 important, 4 nits, all fixed (the deviations above, and
  the 50-call test now compares agent time with waiting time rather than fixed
  limits).
- **`make check`:** every gate passed. The first run could not reach the test
  database: the container's password differs from `.env`. The second run used the
  container's own.

### Not done

- **`SIMULATION_CONCURRENCY` on Cloud Run** (Dmytro's setting) is untouched.
