# Per-turn latency breakdown in the call standard

- **Owner:** Dmytro
- **Slice:** Roadmap 105.07, "Per-turn latency breakdown in the standard call schema".
  It is built before 105.06 (the slow response check), which draws it.
- **Design:** No UI change in this row. The screens are 105.06's (design export 29,
  checked against its prompt on 2026-11-27).
- **MCP:** `get_call` gives each agent answer's parts and the agent's turn-taking
  settings. Its contract entry and the adapter models are updated.

## Goal

For each agent answer, the call standard says where the time went before it, as an
ordered list of parts: speech to text, model, each tool, agent speech, voice, and
unexplained. It also says the agent version's turn-taking settings.

Dmytro's requirement: this goes through the standard, not a Retell-only path, "so when
we add new integrations we just transform it into the standard. OR when someone
through MCP wants to build their own transformer lets say in n8n and connect to
connexity".

Retell gives the numbers in each call's log, a plain text file behind
`public_log_url`. Connexity fetches it once per call and keeps only the numbers.

What the hosted database and the logs show (counts only, 2026-11-27):

- **Log links:** all 1,131 stored calls have one. 25 random logs of graded calls all
  fetched, between 1.5 KB and 6.8 KB.
- **One line pattern:** every latency line in those 25 logs (43 lines) has the same
  shape, a response number then four times: end to end, speech to text (`asr`), model
  (`llm`) and voice (`tts`). The row asked for this check across a sample.
- **About half the answers have a latency line.** On 60 random calls of three agents
  there were 111 lines for 235 agent turns (80 of 171, 22 of 42, 9 of 22).
  - The greeting has none.
  - In the log the Issues session opened, answers right after a tool call had none
    either.
  - Those answers get their parts from the tool timestamps and word timings; what
    is left is unexplained (Decided, Dmytro 2026-11-27: "we should have cause
    unknown").
- **Raw payloads are stored** for every call, so the response numbers that tie log
  lines to answers are there for stored calls too.
- **How a line ties to an answer** (checked when the build started, 20 random calls):
  - A line reads `<date> <time> <call id> info: Latency for response_id: 5 - e2e: 2118
    asr: 170 llm: 711 tts: 177`, in milliseconds.
  - Every agent item of `transcript_with_tool_calls` carries `metadata.response_id`
    (134 of 134).
  - All 69 latency lines matched an agent item by that number. The line is written
    about when the answer's first word starts: 22 ms before it at the median.
  - Log links are on one host (`dxc03zgurdly9.cloudfront.net`).


## Changes

**The call standard** (`app/models/trace.py`, `docs/traces/trace-schema.md`).

- `schema_version` stays 1. The schema's rule: "Adding an optional field does not change
  it". Every field below is optional, so a trace in the old shape stays valid.
- **An agent utterance gains `latency`,** an ordered list of parts, in the order they
  happened (Decided, Dmytro 2026-11-27: "a nice visual like a progress bar with
  differently colored parts of latency and starting from beginning").
  - Each part has a `kind`, a `duration_ms`, an optional `start_ms`, and for a tool the
    `tool_call` it belongs to: the id of a tool call event in the trace.
  - The kinds are `speech_to_text`, `model`, `tool`, `agent_speech` (the agent talking
    inside the wait), `voice` (text to first sound) and `unexplained`.
  - A list may be partial. A list with one `unexplained` part is valid. A trace with
    none at all is valid, and checks keep using turn and tool timings.
- **What validation names:**
  - a `tool` part that names no tool call, or one not in the trace;
  - a negative duration;
  - `latency` on an utterance that is not the agent's.

  The messages name the event and the part, so an outside builder can test by sending
  a sample call to ingest.
- **The agent component gains `turn_taking`** (Decided, Dmytro 2026-11-27: "name them
  in the standard, all optional"):
  - `responsiveness` and `interruption_sensitivity`, from 0 to 1;
  - `dynamic_responsiveness`, true or false;
  - `noise_cancellation`, the platform's own name for its mode;
  - `speech_to_text_mode`;
  - `silence_reminder_ms`.

  Each is optional.
- **A new capability, `latency_parts`,** that a check can need, as checks already need
  `timing` or `tool_calls`. A trace has it when any agent answer has parts.

**Storage.** An event's parts are stored on its row (`call_event.latency`), and the
agent component's settings on its row (`call_component.turn_taking`). Both are JSON
columns, in one migration. A trace read back carries them as it was sent.

**The Retell mapping.**

- `retell_call_to_trace` takes the log's text as an optional second input and stays a
  pure conversion.
- When a call is pulled, by sync or webhook, Connexity fetches its log once.
  - The link is checked by the same outbound guard tool backends use, with a short
    timeout.
  - The log is read for its latency lines only, and is never stored: not its text, its
    tool arguments and results, or its token counts (Decided, Dmytro 2026-11-27: "ok
    lets fetch the log").
- **Each answer's parts, in time order:**
  - speech to text and model, from the answer's latency line, matched by its response
    number;
  - each tool that ran before the answer, from its own start and result timestamps;
  - the model after a tool: from the tool's result to the agent's first word, less
    the voice;
  - agent speech inside the wait, from the word timings;
  - voice, from the latency line;
  - whatever is left of the wait, measured from the caller's last word to the agent's
    first word, as unexplained.

  The wait is measured from word timings, which agree with Retell's own end-to-end
  number to within 24 ms at the median.
- **An answer with no latency line** gets its tools, agent speech and unexplained, so
  its cause can still be a tool, or else unknown.
- **A missing, unreadable or unfamiliar log** gives the call no parts, and nothing
  fails. Each pull logs how many logs it read, could not fetch, or could not parse.
- **Turn-taking settings** are taken from the agent version Connexity already keeps in
  its catalogue (Retell's agent fields `responsiveness`, `interruption_sensitivity`,
  `enable_dynamic_responsiveness`, `denoising_mode`, `stt_mode`,
  `reminder_trigger_ms`), when the components are resolved.
- **Stored calls** (decision 1): each stored Retell call gets its parts once, in the
  background, newest first, from its stored payload and a fetch of its log. It runs in
  the scheduled pull's backlog pass, a bounded number of calls each time. A call whose
  log cannot be fetched is marked as tried and left without parts. Its checks run again
  so later checks can use the parts.

**Ingest** (`POST /api/v1/ingest/...`) accepts the new fields with the validation
above. Nothing else changes for it.

**MCP.**

- `get_call`: each agent entry's parts (kind, milliseconds, tool name for a tool), and
  the call's turn-taking settings.
- A rule says that parts are the platform's own numbers, in order, that unexplained is
  time no part accounts for, and that an answer with no parts is not proof of a slow
  answer.
- The contract entry and the adapter models are updated.

**Docs.**

- `docs/traces/trace-schema.md`: the new fields, with one sample call that has them;
- `docs/traces/retell.md`: the log and how the parts are built;
- the decision log.

## Decisions

From the roadmap row, decided by Dmytro on 2026-11-27, all in force:

- **Breakdown first.** "breakdown first - we ship 10-15 features a day with ai its not a
  problem anymore".
- **Connexity fetches the log.** "ok lets fetch the log". Only the numbers are kept.
- **No estimating:** what no part explains is unexplained, and the cause is unknown.
- **Ordered parts, drawn as a bar in time order:** "Usually its STT -> LLM -> Tool Call
  -> Tool Call Result -> LLM -> TTS. But not always, as Retell allows speech before and
  after tool call result".
- **The bar runs to the agent's real answer,** with agent speech inside the wait drawn
  in (agreed as proposed). Slowness is 105.06's.
- **Turn-taking settings are named in the standard, all optional.**

Asked in this plan:

1. **Stored calls get their parts once.** Decided, Dmytro 2026-11-27 (chose "Backfill
   once"). Logs were still reachable six weeks after the call, so 105.06's slow
   responses can have causes on earlier calls too.

Proposed, not asked:

- `schema_version` stays 1, by the schema's own rule for optional fields.
- The parts are stored on the event's row and the settings on the component's row.
- The log link goes through the outbound guard, with a 10-second timeout.
- The greeting, which answers no caller turn, gets no parts.

## Done when

- A trace with `latency` on agent answers and `turn_taking` on the agent component goes
  through ingest, and reads back the same. A trace without them is unchanged.
- Ingest refuses each of these, naming the event and the part:
  - a `tool` part pointing at a tool call not in the trace;
  - a negative duration;
  - `latency` on a caller turn.
- A Retell call pulled with its log gets, on each answer that has a latency line,
  speech to text, model and voice from that line, tools from their timestamps, agent
  speech from word timings, and the rest as unexplained, in time order.
- An answer with no latency line gets its tools and unexplained only.
- A missing, timed-out, empty or malformed log gives no parts and stores the call
  anyway. The log's text is not in the database.
- The agent component carries the settings from the stored agent version.
- `get_call` gives each answer's parts and the settings, and the contract test passes.
- Stored calls get their parts once in the background. A call whose log cannot be
  fetched is tried once and left without parts.
- Tests on invented calls and invented logs cover each of these, with the log fetch
  mocked (`respx`) for timeout, empty and malformed answers.

## Out of scope

- The slow response check and its screens (105.06).
- Storing Retell's log, its token counts or its other lines.
- The time the platform takes to decide the caller has stopped. No platform reports
  it, so it falls into unexplained.
- Changing an agent's settings. Connexity only reads them.

## Risks

- **About half the answers have no latency line,** so their parts are only tools and
  unexplained. 105.06 then calls more causes unknown than it would with full lines.
- **Retell's log is not a documented API.** If its format changes, calls lose their
  parts and nothing breaks. The pull's counts show it.
- **Stored turn times can sit about 0.6 s off the audio.** The parts use word timings,
  which are better, but they are still the platform's.

## Outcome

### Deviations from the plan

- **Every log is read in one background pass,** for new and stored calls alike, not at
  pull or webhook time.
  - The pass runs in the scheduled pull, up to 50 calls each minute, newest first,
    8 at a time, each bounded by the pull's deadline.
  - Retell waits only ten seconds for a webhook's answer, so the webhook stays as it
    was; a new call gets its parts within about a minute.
  - A call is marked read (`call.latency_read_at`) whether or not its log could be
    read. Storing a call again replaces its events and clears the mark, so its log is
    read again.
- **Checks do not run again when parts arrive.** No check reads the parts yet. 105.06's
  new check runs over every stored call anyway, as any new check does.
- **Turn-taking settings** are filled in two places: when a call's agent version is
  resolved (new calls), and by the same pass for stored calls whose version was
  resolved before.
- **The answer and agent speech** are told apart by what follows. The answer is the
  first agent turn after the caller stops that no tool call follows; an agent turn
  that a tool call follows is speech inside the wait.
- **Overlapping tools** (found in review): a tool that began while another still ran
  starts where that one ended, so the parts add up to the wait.
- **A partial index,** `ix_call_latency_unread`, keeps the per-minute pass cheap once the
  backfill is done.

### Check results

| What | How | Result |
|---|---|---|
| Parts and settings validated, naming the event and the part: a tool part pointing at no tool call or one not in the trace, a negative duration, parts on a caller turn, settings on a non-agent component | `test_parts_are_validated_and_name_the_event_and_part` | Pass |
| Ingest stores parts and settings, reads them back the same, and refuses a bad part | `test_ingest_stores_parts_and_settings_and_refuses_a_bad_part` | Pass |
| The log read for latency lines only; empty and unfamiliar logs | `test_the_log_is_read_for_its_latency_lines_only` | Pass |
| Parts in time order: the greeting and speech inside the wait get none; a timed answer gets speech to text, model and voice; an untimed one gets tools, agent speech and unexplained | `test_each_answer_gets_its_parts_in_time_order`, `test_a_log_with_no_latency_lines_gives_no_timed_parts` | Pass |
| Overlapping tools add up to the wait | `test_overlapping_tools_never_add_up_to_more_than_the_wait` | Pass |
| The pass reads each call once, marks an unfetched log as tried, never stores the log, and a call stored again is read again | `test_the_pass_reads_each_call_once_and_keeps_only_numbers` | Pass |
| The log fetch through the outbound guard: success, timeout, 404, empty, too large, http refused (`respx`) | `test_fetching_a_log_survives_timeouts_errors_and_huge_bodies` | Pass |
| `get_call` gives each answer's parts with tool names and the agent's settings | `test_get_call_gives_each_answer_its_parts_and_the_agent_settings` | Pass |
| Trace model, storage and capabilities with the updated sample; Retell mapping; ingest; call screen; scheduled pull; component versions; calls; webhooks; schema | the touched test files | Pass |
| MCP contract and adapter | `mcp_server` tests | Pass |
| Frontend types with the regenerated client | `pnpm turbo check-types` | Pass |
| Every gate | `make check`, once, before the pull request | Pass |

No play-through server: the route tests send the same requests through the API.

### Review (`/code-review`)

- **Fixed, important:** a log fetch in flight when the pull's deadline passed could run
  its full 10 seconds past it. Each fetch now gets only the time left.
- **Fixed, small:**
  - overlapping tools made the parts add up to more than the wait;
  - the per-minute query for unread logs had no index.

### Not done

- **About half the answers have no latency line,** so their parts are tools, agent
  speech and unexplained. This is as planned, since no part is estimated.
- **The time the platform takes to decide the caller has stopped** is not reported by
  any platform and falls into unexplained.
- **No screen in this row.** 105.06 draws the parts.

### Pages for Dmytro to open

None in this row: it has no screen. After deploy, `get_call` on a Retell call pulled
since then gives each answer's `latency` and the call's `turn_taking`. Stored calls
fill in over the following runs, 50 a minute.
