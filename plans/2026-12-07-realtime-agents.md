# Retell realtime (speech-to-speech) agents work end to end

- **Owner:** Dmytro
- **Slice:** Roadmap 105.6, "Retell realtime (speech-to-speech) agents work end to end".
- **Design:** No UI change. A realtime call's waits get the same latency bar every call
  already has; nothing new is drawn.
- **MCP:** No tool, input or contract change. `get_call` already returns each answer's
  latency parts and `get_agent` the agent's model; for realtime agents they now carry
  real values instead of an unexplained wait and a missing model. `docs/traces/retell.md`
  says what a realtime call shows.

## Goal

A Retell agent that runs on a speech-to-speech model (Retell's `model_config.type`
"s2s", such as `gpt-realtime-2.1-mini` or `grok-voice-3.0`) is observed as completely
as any other agent: where each wait went, which model it runs on, and honest timing
checks.

## Today (code, hosted database counts and call logs, 2026-12-07)

The row was written on 2026-12-03 with no realtime agent in production. There are some
now:

- **3 agent versions run on a speech-to-speech model:** 2 conversation-flow versions
  and 1 Retell LLM version. They come from 2 agents, with 3 calls, all on 2026-12-07.
- **Calls, transcripts, tool calls and checks** already work on the shared Retell path
  for those calls.
- **Latency:** every wait on the 3 calls is one unexplained part.
  - Retell writes a different log line for realtime answers:
    `Latency for response_id: N - e2e: N asr: N s2s: N`. It has no `llm` or `tts`.
    `retell_latency.py` reads only the `e2e asr llm tts` line, so it parses none of them.
  - A call's log is read once (`latency_read_at`), so these calls are never read again.
  - The call's own `latency` object holds `e2e`, `asr` and `s2s`. These are call-wide
    summaries (p50 to max plus `values`), not tied to an answer, so the log stays the
    source.
  - On the 5 realtime lines, `asr` then `s2s` fit within `e2e` four times; once they
    overlap by 260 ms. The existing split already caps parts at the wait.
- **The model:** the agent's model is read from flat fields (`model`, `model_choice`).
  Retell's documented field is now `model_config` (`type`, `primary.model`), on Retell
  LLMs and flows alike.
  - Flows still send `model_choice` alongside it, so the realtime flow versions are
    tracked as `gpt-realtime-2.1-mini`.
  - The realtime Retell LLM version sends no flat `model`, only `s2s_model`, so it has
    no model at all.
  - `model_config` is not treated as a model field. It stays inside the prompt's
    content, so on every Retell LLM, realtime or not, switching models is filed as a
    prompt change only.
- **Timing checks:** the slow-response check measures waits from word timings. Retell
  warns these are "not guaranteed to be accurate". On the realtime calls the word gap
  equals the log's `e2e` on 5 of 6 timed answers; the sixth differs by 241 ms. The
  check holds on this sample.
- **Tokens:** realtime calls have no `llm_token_usage` (Retell: "Not populated if
  using … realtime API"). It is only copied into the trace's extensions when present,
  and no screen or tool shows a token count, so nothing shows zero today.
- **Simulations:** text tests run through Retell's `agent-playground-completion`.
  Retell's page does not say how it treats a speech-to-speech agent. Nothing tells
  whether it answers with the realtime model or with a text model.

## Changes

### Where a realtime answer's wait went

- The log reader also reads the realtime line
  (`e2e: N asr: N s2s: N`). The wait is split the same way as today:
  - speech to text first, from `asr`;
  - then the speech-to-speech model, from `s2s`;
  - tools and agent speech from their timestamps;
  - the rest unexplained.
- There is no separate voice part: the speech-to-speech model makes the sound itself,
  so its time to first audio is the whole model-and-voice leg.
- The model part is the existing `model` kind, so the slow-response check names
  "model" as the cause when it is the longest part.
- **Calls stored before:** not read again. Their logs were read once already, so the 3
  realtime calls in production keep their unexplained waits. Only calls pulled after
  merge get realtime parts.

### The model a realtime agent runs on

- `model_config` and `s2s_model` join the model fields:
  - they leave the prompt's content and fingerprint;
  - they become part of the model component.
- The model's name is `model_config.primary.model`, then the flat `model`, then
  `s2s_model`, then `model_choice.model`. This applies to every Retell agent:
  cascading ones get it too, and switching models shows as a model change.
- Versions already recorded keep their content and fingerprint, since the first
  observation stands. Only versions recorded from now on are read the new way.

### What the docs say

- `docs/traces/retell.md` gets a short section on realtime calls:
  - the realtime log line and how its wait is split;
  - no voice part;
  - the model from `model_config`;
  - no token usage;
  - word timings checked against `e2e` on real realtime calls.
- It also says what text tests cover for a realtime agent: the prompt, tools and flow,
  through Retell's text playground. They do not cover the realtime model's audio, its
  turn-taking or its voice.

## Tests (through the API and the mapping, invented calls and versions)

- A Retell call whose log has realtime lines is pulled.
  - Its answers have parts: speech to text, model, tools and unexplained, with no
    voice. The parts add up to the wait.
  - A realtime line whose `asr` and `s2s` overlap is capped at the wait.
- A realtime answer over 3 seconds, with the model as its longest part, raises
  `slow_response` with cause "model".
- A version read from Retell with `model_config` (`s2s`, `gpt-realtime`) records the
  model `gpt-realtime`, and its prompt content has no `model_config`.
  - Two versions that differ only in `model_config` share the prompt fingerprint and
    differ in model.
  - A Retell LLM with `s2s_model` and no flat `model` gets a model.
- A realtime call with no `llm_token_usage` maps to a trace with no token field, and
  keeps Retell's own `latency` object as sent.
- Existing latency, slow-response and version tests pass unchanged.

## Decisions

- This row closes the gaps the 2026-12-03 entry found: latency, model, timing checks,
  tokens and simulations. Decided, Dmytro 2026-12-03 ("Yes, add a row").
- The model part of a realtime wait is the existing `model` kind. Decided, Dmytro
  2026-12-07 ("Model").
- Realtime calls already stored are not read again; only new calls get parts.
  Decided, Dmytro 2026-12-07 ("No, new calls only").
- Done is proven with tests on the real log shape and the counts already read from
  the real calls, without a throwaway test agent. Decided, Dmytro 2026-12-07 ("Real
  calls, counts only").
- The model is read from `model_config` first, for every Retell agent. Proposed.

## Done when

- A pulled realtime call's answers have speech-to-text and model parts. They come from
  the `s2s` log line, in the shape read from the real calls, with no voice part.
- The pull request gives the counts read from the real realtime calls before the build
  (3 calls, 6 timed answers, the log shape and the word-timing agreement), counts
  only.
- A version with `model_config` "s2s" records its realtime model, for a Retell LLM and
  for a flow.
- `docs/traces/retell.md` says what realtime calls show and what text tests cover.
- `make check` passes.

## Out of scope

- **Retell's `duplex` model type:** none in production.
- **Per-node `model_config` in flows:** Retell uses it for cascading flows only.
- **Audio simulations of realtime agents.**
- **Showing token usage anywhere.**
- **Reading the logs of realtime calls stored before this merges** (Dmytro,
  2026-12-07).
- **Anything on Vapi or ElevenLabs realtime agents.**

## Risks

- **A small sample:** the log shape and the word-timing agreement come from 3 calls
  and 6 timed answers. A longer call, or one with tool calls, may log differently. A
  line in neither shape still leaves the wait unexplained, as today.
- **`asr` on realtime:** it may run alongside the model rather than before it; one of
  the 5 lines overlaps. The split caps it, but the speech-to-text part may then
  overstate its share.
- **Moving `model_config` out of the prompt:** this changes what a newly recorded
  prompt version's fingerprint covers.
  - Versions already recorded keep theirs.
  - A spec's stored prompt fingerprint is written but never compared (checked in
    `crud/spec.py` and `services/spec.py`), so no spec changes state.
  - Prompt versions are told apart by Retell's version number, not by fingerprint.
  - The model's own version is its fingerprint, and it now covers `model_config`. So
    the first new version read after merge files each agent's model once more,
    under a new fingerprint, even when the model is the same. Nothing compares
    fingerprints across versions, so no state changes because of it.

## Outcome

### Deviations from the plan

- **No migration.** Realtime calls stored before this merge are not read again (Dmytro's
  answer), so none was written.
- **The token check stops at the mapping:** a realtime call with no `llm_token_usage`
  maps to a trace with no token field. No screen or tool shows token usage, so there is
  nothing further to test.
- **`docs/traces/versions.md`** also says where the model's name comes from.
- **Real numbers kept out of the repo** (found in review): the example log lines in
  the code, the doc and the tests use invented numbers, not the real calls' ones.

### Check results

Tests on the local test database, through the mapping and the API (`TestClient`; no
separate play-through server, since the pull and trace routes are exercised by the
tests):

| Case | Expected | Came back |
|---|---|---|
| Realtime log line `e2e asr s2s` | Read; voice 0 | As expected |
| Realtime answer, 700 ms wait, `asr` 150, `s2s` 520 | Speech to text 150, model 520, unexplained 30, no voice | As expected |
| Realtime answer, 3.7 s wait | `slow_response`, cause "model", parts from the platform | As expected |
| `asr` + `s2s` longer than the wait | Model capped, parts add up to the wait | As expected |
| Realtime call, no `llm_token_usage` | No token field; Retell's `latency` kept as sent | As expected |
| Retell LLM with `model_config` "s2s" and `s2s_model`, no `model` | Model `gpt-realtime-invented`; prompt content without `model_config` and `s2s_model` | As expected |
| Two versions differing only in `model_config` | Same prompt fingerprint, different model | As expected |
| Realtime conversation flow | Model from `model_config`; flow content without it | As expected |

- **Read from production before the build** (read-only, counts and field names only):
  - 3 agent versions on a speech-to-speech model, from 2 agents: 2 flow versions and
    1 Retell LLM version;
  - 3 realtime calls, with the `latency` keys `e2e`, `asr` and `s2s`, and no token
    usage;
  - 6 timed answers in their logs, all in the `e2e asr s2s` shape;
  - word timings equal to `e2e` on 5 of the 6.
- Changed test files plus every test file that maps Retell calls or reads versions
  (22 files): 301 passed.
- `/code-review` (medium): 3 findings, all nits, all fixed:
  - real numbers in the example log line, now invented;
  - the one-time model and prompt fingerprint shift, now in Risks;
  - the token test's scope, now stated as above.
- `make check`: every gate passed:
  - plan, backend lint and format, pyright;
  - backend tests and coverage, in 174 s;
  - MCP server tests, frontend lint and types, generated client fresh.

  The test database is reached with the container's own password, which differs from
  `.env` on this machine.

### Not done

- **Stored realtime calls:** the 3 in production keep their unexplained waits (Dmytro,
  2026-12-07).
- **Text tests of a realtime agent:** what Retell's playground does with one was not
  tried. The doc says it is not known.
