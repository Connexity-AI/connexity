# A spec can be written for an agent with no calls yet

- **Owner:** Dmytro
- **Slice:** Roadmap 102.5747, "A spec can be written for an agent with no calls yet".
- **Design:** No UI change. Work's existing "Write the spec" task now also appears for
  an agent with no calls; its look does not change.
- **MCP:** `write_spec` accepts an agent with no calls; `get_spec` and `get_next_task`
  stop telling the assistant to wait for a first call. Contract entries for `write_spec`
  and `get_spec` and the spec guide updated. No new tool and no new input.

## Goal

An agent that is not live yet can be specced, and so tested, before its first call. That
keeps the chain issues, spec, test cases, tests whole for a new agent: today
`write_spec` refuses it ("The agent has no calls yet, so its version is not known") and
nothing is saved, so no scenario can be judged against its rules.

## Today (from the code)

- A spec is stored against the agent's version, and Connexity learns that version only
  from a stored call (`crud.current_agent_version`: the newest call that records one).
  With none, `write_agent_spec` refuses (`services/spec.py`), and `get_spec` says to
  write the spec after the first call (`_spec_steps` in `api/routes/mcp.py`).
- The prompt a rule quotes is read from the component catalogue, which is filled from
  calls. With no calls there is nothing to check a quote against.
- A rule's inputs must be names that calls of the last 30 days carried
  (`retell_llm_dynamic_variables`). With no calls every input is refused.
- Work and `get_next_task` leave such an agent out of "Write the spec"
  (`agents_needing_specs`: "no calls yet: its version, and so its spec, waits").

## Changes

### The version, when the agent has no calls

- `write_spec` on a Retell agent with no call that records a version reads the agent's
  version from Retell: its latest published version (`latest_published_version`, as
  `list_retell_agents` already reads it). An agent never published is specced against
  its newest version, the draft, so a new agent can be specced and tested before its
  first publish, as tests already run on drafts.
- Quotes, inputs and the spec's prompt fingerprint come from the prompt as read from
  Retell at that moment, not from the catalogue: a draft is edited in place under the
  same number, and the catalogue keeps the first content it saw.
- That version's settings, prompt and model are read from Retell and recorded in the
  component catalogue, the same way a call's version is recorded
  (`_read_retell_version` in `services/component_versions.py`). The spec is stored
  against it.
- The agent's current version, wherever Connexity asks for it (`get_spec`, Work, the
  agent page, the agent list, issues, test results), is still its newest call's. With
  no call, it is the newest agent version recorded in the catalogue (Proposed). So the
  spec just written shows as current, not as missing, until calls arrive.
- When calls arrive: on the same version the spec stays current; on a later one the
  spec is marked for review, as today. Nothing changes for an agent that has calls.
- Retell cannot be read: `write_spec` refuses with "Retell could not be read" and the
  next step to try again; nothing is stored.

### Quotes and inputs, when the agent has no calls

- Quotes are checked against the prompt (or conversation flow) read from Retell for
  that version, exactly as they are checked against a call's prompt today.
- A rule's inputs are checked against the inputs the agent's prompt or flow names: its
  `{{placeholders}}` and its default dynamic variables, without Retell's own call
  variables (such as `current_time`), which calls do not carry as inputs (Proposed). An
  unknown name is refused, listing the known ones, with wording that says they come from
  the prompt, not from calls. An input counts as long text when its default value is
  over the 200 characters used today.
- With calls, inputs are checked against calls as today.

### Next steps, Work and the guide

- `get_spec` on an agent with no calls no longer says to wait for a first call: with no
  spec it says to write one, as for any agent. Its `current_agent_version` is the version
  above, or empty until a spec is written.
- `agents_needing_specs` includes linked Retell agents with no calls, so Work's "Write
  the spec" row and `get_next_task` name them. The first scan still blocks every spec,
  as today (Work decision 26).
- Contract entries for `write_spec` and `get_spec`, and the spec guide (`guides/spec.md`):
  an agent with no calls is specced against its published version on Retell, or its
  draft when it was never published; after editing that draft, write the spec again.

## Tests (through the API, local database, Retell mocked with respx)

- `write_spec` on an agent with no calls is stored against the published version Retell
  returns; `get_spec` then answers `current` with that version.
- A rule input named in the prompt (`{{customer_name}}`) or in its default dynamic
  variables is accepted; an unknown one is refused and the known ones are listed; a
  Retell call variable (`{{current_time}}`) is not a known input.
- A quote not in the Retell prompt is refused.
- After a first call on the same version, the spec stays `current`; after a call on a
  later version, it is `needs_review`.
- Retell timing out, answering an error or a malformed body: refused, nothing stored.
- Work and `get_next_task` name an agent with no calls in "Write the spec".
- An agent never published: the spec is stored against Retell's newest version, and a
  quote is checked against that draft's prompt as Retell holds it now.
- Existing spec, Work and test-run tests pass unchanged.

## Decisions

- With no calls, the version comes from Retell; with calls, from calls as today.
  Decided, Dmytro 2026-12-07 (roadmap row: "read its version from Retell directly").
- With no calls, rule inputs come from the agent's Retell config. Decided, Dmytro
  2026-12-07 (roadmap row).
- The version read from Retell is the latest published one, matching the spec guide
  ("the version its calls run on, the published one, not a draft"). Proposed.
- The current version with no calls is the newest agent version recorded in the
  catalogue, so every reader agrees without a new column. Proposed.
- Retell's own call variables are not known inputs. Proposed.
- An agent never published is specced against its newest version, the draft. Decided,
  Dmytro 2026-12-07 ("Spec the newest draft").

## Done when

- The roadmap row's check passes through the API: `write_spec` succeeds for an agent
  with no calls, stored against its Retell version; a dynamic variable of the agent is
  accepted as an input and an unknown one refused; after a first call on the same
  version the spec stays current; after a version change it is marked for review.
- `make check` passes, including the MCP contract tests.

## Out of scope

- Vapi and ElevenLabs agents: their calls record no version and their specs are not
  versioned this way; nothing changes for them.
- Noticing that a never-called agent published a newer version on Retell before its
  first call. Connexity learns it from the next `write_spec` or the first call.
- How the spec is written (rules, checks, critical marks): unchanged.

## Risks

- **A version Connexity has not seen on a call** now appears as the agent's current
  version on the agent page and in the agent list, until calls arrive. It is the
  version Retell says is published, which is what its calls would run on.
- **Placeholders are not the same as what calls carry.** A prompt may name a variable
  no caller ever sends, or callers may send one the prompt never names. Once calls
  arrive, inputs are checked against calls again, and a rule naming an input calls never
  carry is refused on its next write.
- **A draft keeps changing under one number.** A spec written on a draft can go stale
  without its version changing; Connexity does not notice until the assistant writes
  the spec again or a call arrives on a new version. The spec guide tells the assistant
  to rewrite the spec after editing a draft.
- **Retell's list of its own call variables** may grow; one missing from the list is
  accepted as an input though calls never carry it.

## Outcome

### Deviations from the plan

- **The published version comes from Retell's list of the agent's versions**
  (`GET /list-agent-versions/{agent_id}`, `is_published`), not from the account-wide
  agent list (`latest_published_version`) the plan named. It reads one agent instead of
  every agent in the account, and gives the newest draft from the same answer. With no
  version listed, the latest version (`get-agent` without a number) is specced.
- **`get_spec` lists the prompt's inputs once a spec is written,** not before:
  `known_inputs` is empty until an agent has a spec, for every agent, and with no calls
  and no spec Connexity has not read the prompt yet. The guide says to read the names in
  the prompt, and a refused input lists the known ones.
- **The catalogue entry is recorded once the spec is stored** (found in review), so a
  refused or failed write leaves no current version behind.
- Retell's own call variables leave out contact fields (`first_name` and the like),
  because a caller may pass them itself.
- `_read_retell_version` is split into a fetch and a record
  (`fetch_retell_version`, `record_retell_version`) so the spec can read Retell on the
  event loop and record on its own thread; calls' version resolution behaves as before.
- The old test "an agent with no calls cannot have a spec yet" is replaced by its
  opposite, plus a test that an agent on another platform still waits for its first call.

### Check results

Route tests on the local test database (`TestClient`; no separate play-through
server, as the routes are exercised by the tests):

| Through the API | Expected | Came back |
|---|---|---|
| `write_spec`, agent with no calls, Retell versions 3 (published) and 4 (draft) | Stored against "3", state `current`, quotes checked | As expected; Retell read at version 3 only |
| `get_spec` after it | `current`, version "3"; inputs `clinic_city`, `customer_name` (not `current_time`) | As expected |
| `write_spec`, never published (drafts 1 and 2) | Stored against "2" | As expected |
| `write_spec`, no version listed | Stored against the latest version Retell returns | As expected |
| Rule input `customer_name` / `clinic_city` | Accepted | Accepted |
| Rule input `current_time` / `booking_reference` | Refused, known inputs listed, nothing stored | As expected |
| A quote not in the Retell prompt | Refused, nothing stored | As expected |
| First call on version 3, then a call on version 4 | `current`, then `needs_review` "moved to version 4" | As expected |
| Retell timeout, 500, HTML body, `items` not a list | 422 "Retell could not be read…", nothing stored, no current version | As expected |
| Vapi agent with no calls | Refused "no calls yet"; `get_spec` says after its first call | As expected |
| Readiness, Retell agent with no calls, first scan done | "Write each agent's spec" names it | As expected |

- `test_spec_without_calls.py` and `test_spec_api.py`: 28 passed.
- Route tests near specs, Work, onboarding, agents and versions (23 files): 230 passed.
- Spec and Retell version service tests: 70 passed. MCP server tests: 99 passed.
- `/code-review` (medium): 4 findings, all nits. Fixed 3: the catalogue entry recorded
  after the spec is stored, the guide and tool texts on when `get_spec` lists the
  prompt's inputs, and a test for an empty version list. Skipped 1: `get_spec` reads a
  draft's prompt as first recorded, which is the draft risk above.
- `make check`: every gate passed (backend lint and format, pyright, backend tests and
  coverage in 171 s, MCP server tests, frontend lint and types, generated client
  fresh). The plan gate failed only because the Outcome was still empty when it ran;
  run on its own after this Outcome was written, it passes.

### Not done

- Not tried against a real Retell account: the version list endpoint and its answer
  shape come from Retell's documentation (read 2026-12-07), and the tests answer it
  with invented data. The reader accepts both `{"items": [...]}` and a bare list.
