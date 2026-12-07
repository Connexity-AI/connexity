# Writing a spec reads the agent's prompt live from the platform

- **Owner:** Dmytro
- **Slice:** Roadmap 102.57475, "Writing a spec reads the agent's prompt live from the
  platform".
- **Design:** No UI change.
- **MCP:** `write_spec` gets an optional input, `agent_version`: the version to spec,
  instead of the newest draft. `get_spec` says when the spec is behind the agent's
  newest draft, as information only. Both contract entries, the new input's
  description and the spec guide are updated.

## Goal

A spec is checked against the prompt the agent has now, not against Connexity's copy
from that version's first call. The operator writes or updates the spec when an
editing session ends; Connexity reads the prompt from the platform at that moment and
checks every quote and input against it.

## Today (code and hosted database counts, 2026-12-07)

- **Where the version comes from:** `write_agent_spec` (`services/spec.py`) specs the
  version of the newest call. It reads Retell only when the agent has no call at all
  (102.5747), and then specs the published version, or the newest draft if the agent
  was never published.
- **Where quotes are checked:** against the catalogue's copy of that version
  (`crud.agent_prompt`). A version already recorded is never updated ("the first
  observation stands"). So a draft edited under the same number keeps its first copy,
  and a quote from the edited text is refused. This is the reported bug.
- **The reported case** (counts only): 7 versions recorded, 0 to 6. The spec was
  written at version 1, copied forward to versions 2 to 6, then rewritten at version 6
  with a shorter quote that sits in text both prompts share.
- **Where inputs are checked:** with calls, against inputs calls carried in the last 30
  days; with none, against the names the prompt uses.
- **Spec state and coverage** assume a spec is never ahead of the calls:
  - `spec_state` marks a spec `needs_review` whenever its version is not the calls'
    version.
  - Adoption (`crud.spec._adopt`, after each stored call) copies the latest spec onto
    the calls' version whenever the two differ, even when the calls' version is lower.
  - `spec_covering` uses, for a call, the newest spec written for that version or an
    earlier one.
- **Production is all Retell:** 15 linked agents, 5,015 calls, 18 spec versions on 4
  agents. Vapi and ElevenLabs connect and list, but Connexity reads no prompt or
  version for them, so no spec can be written for them today.

## Changes

### The version and prompt `write_spec` reads

- On every `write_spec`, with or without calls, Connexity reads the agent from the
  platform:
  - Its version list, then that version's agent settings and its prompt or flow.
  - By default, the newest version: the latest draft (Decided).
  - **The published version under a new number.** When that draft has the same
    prompt and settings as the newest published version, the published number is used
    (Proposed). On Retell, publishing leaves a fresh draft identical to what was
    published, so a spec written just after publishing belongs to the version calls
    run on.
- With `agent_version` set, that version is read instead (Decided). A version the
  platform does not have is refused, and the versions it does have are listed.
- Quotes are checked against the prompt as read. The spec stores that version and the
  read prompt's fingerprint.
- The version is recorded in the catalogue if it is not there yet, as today. A version
  already recorded keeps its first copy; the spec's own fingerprint is what records the
  text it was written for.
- **A failed read** refuses the spec with a next step to try again. It never falls back
  to the catalogue's copy (Decided in the row's Proposed 4, kept).
- **The read is per platform.** Retell is the only platform with one now. On another
  platform, `write_spec` refuses with "Connexity cannot read this agent's prompt from
  <platform> yet". Decided, Dmytro 2026-12-07 ("Retell now, others later").

### Inputs

- A rule may name an input that calls of the last 30 days carried, or one the read
  prompt names: its `{{placeholders}}` and default dynamic variables. Decided, Dmytro
  2026-12-07 ("Calls' inputs or the prompt's"). A draft that adds a variable can then be specced before any call sends
  it, and a variable callers send that the prompt never names stays allowed.
- An input counts as long text when calls carried it over 200 characters, or the
  prompt's default value is longer.

### A spec written ahead of the calls

A spec written for a draft has a higher version than the one calls run on, until it is
published.

- **State:** `get_spec` answers `current` while the spec's version is the calls'
  version or a later one (Proposed). It answers `needs_review`, as today, only when
  calls have moved past it.
- **Adoption** copies the spec only onto a calls' version higher than the spec's.
  Today it also copies backwards, which would undo the draft spec.
- **Which spec judges a call:** a call is judged by the spec in force for its version,
  unchanged.
  - While a draft is unpublished, live calls keep being judged by the spec written for
    their version or an earlier one.
  - If the only spec is the draft's, live calls are judged by none until the draft is
    published. Decided, Dmytro 2026-12-07 ("The spec for 6 or earlier").
- **Behind the draft:** `get_spec` reads the newest version from the platform. When its
  prompt fingerprint differs from the spec's, it adds a line that the spec is behind the
  draft, naming both versions. This is information, never a task (Decided).
  - It adds one read of the platform per `get_spec`; if the read fails, the line is
    left out.
  - Work, Readiness and `get_next_task` do not change.

### Docs

- **The spec guide** says when to write the spec (Decided, the operator's playbook):
  - at the end of an editing session, before testing or deploying;
  - it is read from the newest draft;
  - `agent_version` specs a published version instead;
  - "behind the draft" is information.
- **The `write_spec` and `get_spec` contract entries** are updated, with the new input
  described.
- **`docs-internal/decisions.md`** gets the row's decisions.

## Tests (through the API, local database, Retell mocked with respx)

- The reported bug:
  - Version 6 is recorded from a call.
  - The draft is then edited under number 6, and no call follows.
  - `write_spec` with a quote only in the edited text is stored.
  - A quote only in the old text is refused.
- Default version:
  - Versions 6 (published) and 7 (draft, edited): the spec is stored against 7, and
    `get_spec` answers `current` while calls run on 6.
  - A call on 6 adopts nothing.
  - A call on 7 keeps it `current`; a call on 8 marks it `needs_review`.
- Publishing:
  - A draft 8 identical to published 7: the spec is stored against 7.
- `agent_version` set:
  - It is read at that version.
  - An unknown version is refused, listing the versions there are.
- Inputs:
  - A placeholder only the draft names is accepted.
  - An input only calls carry is accepted.
  - A name neither has is refused.
- Coverage:
  - With a spec at 5 and a draft spec at 7, a call on 6 is judged by the spec at 5.
- Behind the draft:
  - The draft is edited after the spec: `get_spec` says it is behind, and the state
    stays `current`.
  - Retell unreachable on `get_spec`: no line, no error.
- Failures:
  - Retell timing out, answering an error or a malformed body on `write_spec`: refused,
    nothing stored, nothing in the catalogue.
- Another platform:
  - A Vapi agent's `write_spec` is refused with the platform named.
- Unchanged:
  - The existing spec, Work, adoption and test-run tests pass. Those that assumed the
    calls' version is specced are updated to mock Retell.

## Decisions

- `write_spec` always reads the agent's current prompt from the platform, for any
  integration, and checks quotes and inputs against it; calls keep recording which
  version served them. Decided, Dmytro 2026-12-07 ("it should be normal rule for any
  integration. Write spec means getting uptodated prompt(s)").
- The spec follows the latest draft by default; an optional input names a specific
  version; the operator writes the spec when an editing session ends and Connexity
  never asks for a rewrite after a draft edit; while drafts change, `get_spec` says the
  spec is behind, as information only. Decided, Dmytro 2026-12-07 ("yeah agree").
- Retell only in this PR; Vapi and ElevenLabs get their prompt read with their mapping
  row, and until then `write_spec` refuses naming the platform. Decided, Dmytro
  2026-12-07 ("Retell now, others later").
- Noticing from calls that a version's prompt changed under the same number is its own
  roadmap row. Decided, Dmytro 2026-12-07 ("Its own row").
- A rule may name an input calls carried or one the read prompt names. Decided, Dmytro
  2026-12-07 ("Calls' inputs or the prompt's").
- A call is judged by the spec for its version or an earlier one, so a spec written on
  an unpublished draft judges no live call until it is published. Decided, Dmytro
  2026-12-07 ("The spec for 6 or earlier").
- A draft identical to the newest published version is specced as that published
  version. Proposed.
- A spec ahead of the calls is `current`; adoption never copies backwards. Proposed.

## Done when

- Through the API, a prompt edited on the platform under the same version number, with
  no new call, gets a spec whose quotes come from the edited text. A quote only in the
  old text is refused.
- A spec written on a draft stays `current` while calls run on the published version,
  and is marked for review only when calls move past it.
- `get_spec` says when the spec is behind the newest draft.
- `make check` passes, including the MCP contract tests.

## Out of scope

- **Reading prompts from Vapi and ElevenLabs:** their connectors read no prompt or
  version yet (roadmap "Vapi and ElevenLabs mappings").
- **Noticing from calls that a version's prompt changed under the same number** (the
  row's Proposed 2): its own roadmap row.
- **Updating the catalogue's copy** of a version already recorded.

## Risks

- **Retell's draft after publishing:** that publishing leaves an identical draft under
  the next number comes from how Retell's versions read. It was not tried on a real
  account. If it is wrong, the identical-draft rule simply never applies.
- **A first spec written on a draft judges no live call** until that draft is
  published. That is the decision; the spec guide says so, so an operator who wants
  live calls judged now passes the published `agent_version`.
- **Retell reads on every `get_spec`** for the latest spec: three to five in a row
  (the version list, the agent, its prompt, and the published version when the
  newest is a draft). When Retell is slow, `get_spec` waits for them. When it is down,
  `get_spec` answers without the line once the reads time out.
- **`known_inputs` in `get_spec`** comes from the catalogue's copy of the spec's
  version. After a spec is written on an edited draft, it can leave out an input that
  only the edited text names, though `write_spec` accepted it. Updating that copy is
  out of scope.
- **Tests that wrote specs without mocking Retell** now need it: every `write_spec`
  reads the platform.

## Outcome

### Deviations from the plan

- **The "behind the draft" line also accepts the spec's recorded prompt,** taken under
  today's fingerprint rules. Specs stored before #294 have a fingerprint that still
  covers the model. Without this they would all read as behind once, with nothing
  changed. Found while building; tested.
- **A version Retell answers 404 for is refused as "Retell holds no version"** with no
  "try again" (found in review). When the list is cut to its 20 newest versions, the
  refusal says so.
- **Work, Readiness and `get_next_task` leave non-Retell agents out of "Write the
  spec"** altogether, since none can be specced yet. Before this, they waited only
  until a first call.
- **Tests not about the read answer it from the catalogue.** A new autouse fixture
  (`platform_reads` marker, `app/tests/utils/platform_reads.py`) answers with what
  Connexity recorded and records nothing, so existing spec tests keep their meaning.
  Tests about the read mark themselves and mock Retell.
- **Two expected strings changed in existing tests:** the unknown-input refusal in
  `test_rule_checks.py`, and the 102.5747 tests in `test_spec_without_calls.py`. In the
  latter, the newest draft is specced, the identical-draft rule applies, the read error
  reads "prompt", and Vapi is refused by name.

### Check results

Route tests on the local test database (`TestClient`; Retell mocked with respx; no
separate play-through server, since the routes are exercised by the tests):

| Through the API | Expected | Came back |
|---|---|---|
| Version 6 recorded at a call, then edited on Retell under 6; quote only in the old text | Refused, "not in the prompt of version 6" | As expected |
| Same, quote only in the edited text | Stored against 6, with the edited prompt's fingerprint | As expected |
| Published 6, draft 7 edited; calls on 6 | Stored against 7, `current`, current version 6 | As expected |
| Another call on 6 | Spec not copied back; still `current` | As expected |
| A call on 7, then on 8 | `current`, then `needs_review` at 8 | As expected |
| Spec at 5 copied to 6, then a draft spec at 7 | The spec in force for 6 is the one at 6 (written for 5) | As expected |
| First spec on draft 7, live on 6 | No spec in force for 6 | As expected |
| Published 7, draft 8 identical | Stored against 7; Retell read at 8, then 7 | As expected |
| `agent_version` "9" of 6 and 7 | 422 "Retell holds no version 9", "Its versions: 6, 7." | As expected |
| `agent_version` "6" with a quote only in draft 7 | Refused; without it, stored against 6 | As expected |
| Inputs `clinic_city` (draft only), `customer_name` (calls only), `booking_reference` | Accepted, accepted, refused, listing both known | As expected |
| `get_spec` after the draft moves on | `current`, plus one "For information" line naming 7 and 6 | As expected |
| `get_spec` with Retell down | No line, 200 | As expected |
| Spec stored with an older fingerprint, same prompt | No line | As expected |
| Retell timeout on `write_spec` | 422 "Retell could not be read …", nothing stored or recorded | As expected |
| Vapi agent | 422 "Connexity cannot read this agent's prompt from Vapi yet …" | As expected |

- **New and changed spec tests:**
  - `test_spec_live_prompt.py`: 12 passed;
  - `test_spec_without_calls.py`: 16 passed.
- **Every test file that writes or reads specs, adopts them or reports readiness**
  (29 files): 320 passed.
- **MCP server tests:** 99 passed, including the contract and input-description tests.
- **`/code-review` (medium):** 4 findings, all nits.
  - Fixed: the 404 on a named version, and the silently cut list.
  - Recorded as Risks: `get_spec`'s Retell reads, and `known_inputs` from the
    catalogue's copy.
- **`make check`:** every gate passed on the second run:
  - plan, backend lint and format, pyright;
  - backend tests and coverage, in 161 s;
  - MCP server tests, frontend lint and types, generated client fresh.

  The first run found the generated client stale, because the `write_spec` body has a
  new field. It was regenerated with `make generate-client` (two generated files).

### Not done

- **Not tried against a real Retell account.** In particular, whether publishing
  leaves an identical draft under the next number. If it does not, the identical-draft
  rule never applies and the newest draft is specced.
- **Noticing from calls that a version's prompt changed under the same number:** sent
  to the roadmap session as its own row.
