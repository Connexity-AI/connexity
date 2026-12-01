# Work shows what the assistant is really doing during onboarding

- **Owner:** Dmytro
- **Slice:** Roadmap 102.573. From Dmytro's blind test, 2026-11-24: "it's misleading what
  it's doing".
- **Design:** `designs/31-work-scan.md`, and the export Dmytro sent on 2026-12-01:
  `Connexity Work Onboarding Scan.dc.html` (every state) with `Connexity Work`.
- **MCP:** no tool is added. `connect_voice_platform`, `add_agents` and `scan_calls` now
  also move the assistant's task on, `get_next_task` and `list_tasks` hold issues back while
  the first scan runs, and the onboarding instructions change. Their entries on the contract
  page and the readiness guide say so.
- **Builds on** pull request 283 (`plans/2026-11-30-connect-another-assistant.md`): its
  helper for an assistant's product name.

## Goal

During onboarding, the row in progress is the step the assistant is on, with that step's
own progress, held by the assistant that is doing it. What the scan finds is shown as the
scan's, until the scan is done.

## What happens today (read from the code)

1. **"Add the agents to watch" is done only when every added agent's first scan is done**
   (`_sync_step` in `crud/readiness.py`). So it carries the scan's progress ("199 of 694
   calls · 0 of 2 agents"), and "Scan recent calls" is blocked until the moment both are
   done at once. The instruction to call `scan_calls` is on the wrong step too
   (`ONBOARDING_STEPS`).
2. **The assistant's own task is the one it last asked for.** It holds a step from
   `get_next_task`, then goes on without asking: `add_agents` tells it to call `scan_calls`,
   and an onboarding task's steps tell it to do Readiness's next step. Once a step is done,
   its row leaves the list and nothing shows as held, until the assistant asks again.
3. **Issues the scan finds are tasks at once.** Critical tasks come before setup, and
   nothing blocks them before an agent has a spec task, so they sit on top of To do and
   `get_next_task` can hand one out in the middle of the scan.
4. **The chip shows the name the assistant's client registered,** "Claude Code
   (connexity)".

## Changes

**Onboarding's steps.**

| Step | Done when | Its progress |
|---|---|---|
| Add the agents to watch | agents are added | "2 agents" |
| Scan recent calls | every added agent's scan has finished | "199 of 694 calls · 0 of 2 agents"; done, as today |

- On Readiness the first is called "Agents added" in place of "Agents and calls synced".
- The scan's instruction moves to the scan's step. The steps' order does not change.
- **Agents added later:** "Scan recent calls" comes back, with the new agents' progress,
  until their scans finish (today "Add the agents to watch" comes back). What was unlocked
  by the first scan stays unlocked: only the new agents' specs wait for it.

**The row in progress follows the assistant, in onboarding.**

- When an assistant's own call finishes the onboarding step its session holds, the step is
  done and the next onboarding step goes in progress for the same session, if it is free,
  not blocked and not the person's. The calls are `connect_voice_platform`, `add_agents`
  and the last `scan_calls`.
- `scan_calls` puts "Scan recent calls" in progress for its caller when nobody holds it.
  When another session holds it, nothing changes.
- A step is never taken from a session that holds it, and a session that holds something
  else keeps it.
- A `scan_calls` by the scan's holder counts as activity, so a long scan does not show
  "No activity since".
- After the scan, the assistant asks for its next task, as today: the specs are one task
  per agent.
- The onboarding instructions end with "call `get_next_task`" in place of "do Readiness's
  next step".

**What the scan finds.** While the workspace's first scan is running:

- issues on the agents being scanned, and their calls to review, are not tasks: not on
  Work, not in `list_tasks`, never handed out;
- "Scan recent calls" says what it found so far (issues, and how many are critical) on Work,
  where it opens Issues, and in the assistant's task facts;
- when the scan is done, they become tasks, in the usual order.

It applies only while added Retell agents are waiting for their first scan. Issues on
agents whose traces are sent in are tasks as today, and so is an issue an assistant already
holds. The Issues page, the Dashboard and `list_issues` do not change.

**Done.** "Scan recent calls" with who did it stands in Done; "First scan done · Connexity"
is listed only when no assistant held the scan.

**Names.** The assistant's name is its product name wherever Connexity names an assistant
that connected with a sign-in: "Dima's Claude Code". A token's name is the person's own and
is never shortened. Tasks held now keep their holder through the change; older records keep
the name they were written with.

**Docs.** `docs-internal/work.md` and `decisions.md`, the MCP guide `guides/readiness.md`,
and the contract entries of the three tools. The Onboarding section of `/mcp-docs` follows
`ONBOARDING_STEPS` by itself.

## Decisions

Decided by Dmytro, 2026-12-01 (answers to this plan's questions):

1. **Connexity moves the row** when the assistant's own call finishes its onboarding step,
   and the scan's call puts the scan in progress (chose "Connexity moves it").
2. **Issues found during the first scan are counted on the scan's row** and become tasks
   when it ends (chose "Counted on the scan").

From the roadmap row: adding agents is done once they are added; the import and checking of
their calls is the scan's progress; the assistant's product name; design first.

Proposed:

3. Calls to review wait like issues, for the same reason.
4. `scan_calls` counts as activity on the scan's row. This widens "Only its session's
   get_next_task" (2026-11-18) for this one task.
5. The scan's row comes back for agents added later, and then blocks only their specs.
6. One line in Done for the scan, not two.
7. Older records keep the name they were written with.

## Done when

Through the API (route tests):

- With agents added and no scan started, "Add the agents to watch" is done on Readiness
  and Work, and "Scan recent calls" is free.
- During the scan its row has the progress, "Add the agents to watch" is gone from To do and
  is in Done with who did it.
- An assistant that takes "Connect your voice platform", then calls
  `connect_voice_platform`, `add_agents` and `scan_calls` and never asks again, is shown on
  each step in turn, under its session's name.
- `scan_calls` by an assistant that holds nothing puts the scan in progress for it; with the
  scan held by another session, that one keeps it; a held issue fix stays held.
- A scan held for longer than 30 minutes with calls going on is not quiet; one with none is.
- With the scan running: an issue on a scanned agent, critical or not, is on no task list and
  is not handed out; the scan's row counts it; the Issues page lists it. After the scan it is
  a task.
- An issue on an agent whose traces are sent in is a task all along, and an issue held when
  the scan starts stays held.
- Agents added after the first scan: the scan's row is back, the other agents' specs and
  issues are unaffected, and the new agent's spec is blocked by it.
- Onboarding still completes, and the Dashboard's strip and the score behave as before.
- A client registered as "Claude Code (connexity)" shows as "Claude Code" on Work, in Done
  and in the task list; a token named "Claude Code (laptop)" keeps its name; a task held
  before the change is still its holder's after it.

Frontend lint, types and build pass. Pages for Dmytro to open: Work during a scan (the
row's progress, what it found, its link), right after it ends, with agents added later, and
the holder's chip.

## Out of scope

- The same following outside onboarding (specs, fixes, scenarios).
- Any change to how a scan works, to the Issues page, the Dashboard or the score.
- Listing and revoking sign-in connections (105.7).

## Risks

- **A scan that stops leaves its issues off Work.** An assistant that gives up, or a pause
  for billing, keeps the scan's row and its count; the issues are on the Issues page
  meanwhile. They become tasks when the scan ends.
- **Workspaces in the middle of a scan at deploy** see their issue rows leave To do and the
  scan's row take over. An issue an assistant holds stays.
- **Two connections of one person with the same name and session** count as one session,
  as today; dropping the bracket can make an old sign-in and a token named "Claude Code" the
  same. Tokens have been numbered since 102.572.
- **The order of setup and Critical tasks is unchanged** (decision 24 of `work.md`); issues
  are only not listed until the scan ends. A reviewer should check nothing else is held back.

## Outcome

### Deviations from the plan

- **An agent added later holds its findings back too,** until its own scan ends. The plan
  had it for the workspace's first scan only; the design counts findings on that row as
  well. Other agents' issues are not affected.
- **That later row is Setup,** with the agent's name, as designed. Its line says the calls
  only, where one agent is scanned.
- **"0 of 2 agents done"** in place of "0 of 2 agents", on the row and on Readiness.
- **Done says what the scan brought,** "Scan recent calls · 694 calls, 3 issues found", and
  opens Issues, as designed. The line is written when the scan ends under the assistant
  that holds it.
- **"Blocked by" links each task,** as designed, up to three, then "+ N more": the questions
  row can be blocked by every agent's spec.
- **Connexity never moves an assistant on to "Answer the open questions".** Taking that
  step is part of how onboarding is judged complete, so it is only taken by asking.
- **A step Connexity put in progress is not skipped** when its session asks for the next
  task; it would count as just handed back. Found in review.
- **An outdated line is gone:** after connecting, the assistant was told that choosing
  agents "is not available in Connexity yet".
- **Migration 0062** renames the holder on tasks held now. Read-only counts on the hosted
  database before the build: one such task, no workspace in the middle of a first scan, no
  later agent unscanned.

### Check results

| What | How | Result |
|---|---|---|
| Adding agents is done once they are added; the scan's progress is on its own step | `test_mcp_scan_calls.py`, `test_mcp_add_agents.py` | Pass |
| An assistant that takes the first step and never asks again is shown on each step, under its session; Done has the scan's line and Issues link | `test_work_onboarding.py` | Pass |
| Connecting moves on to adding agents; a scan nobody holds is its caller's; one another session holds stays its own | the same | Pass |
| A long scan with calls going on is not quiet | the same | Pass |
| Issues wait for the scan, are counted on it, stay on Issues, are not handed out, and become tasks after it | the same, `test_next_task.py` | Pass |
| Issues on agents with no scan are tasks all along; a held one stays held | the same | Pass |
| An agent added later holds back only its own spec and findings | the same | Pass |
| A step Connexity placed is handed out when asked for | the same | Pass |
| The product name; a token's name is never shortened; a held task keeps its holder | the same | Pass |
| Onboarding still completes; the Dashboard | `test_onboarding_finish.py`, `test_dashboard.py` | Pass |
| Frontend lint, types, build | `pnpm lint`, `pnpm turbo check-types`, `pnpm build` | Pass |
| Every gate | `make check`, once, before the pull request | Pass |

No play-through server: the route tests send the same requests through the API.

### Review (`/code-review`)

Two findings, both fixed: asking for the next task skipped the step Connexity had just
placed, and one agent's scan row said "0 of 1 agent done".

### Not done

None. Not taken from the export: Settings, the mascot, the first agency version and the
whole-project canvas, which belong to other features.

### Pages for Dmytro to open

- **Work while a scan runs:** "Scan recent calls" in progress with its numbers and "Found so
  far"; the count opens Issues; no issue is in To do; Done has the earlier steps.
- **Before its first call:** in progress, no numbers.
- **After it ends:** the issues in To do, and the scan's line in Done, which opens Issues.
- **An agent added later:** the scan's row as Setup with the agent's name.
- **The row's panel,** scanning and with nobody scanning.
- **The chip:** "Dima's Claude Code · Onboarding", and a long token name; hovering shows it
  whole.
- **Blocked by:** each name opens its panel.
