# Slow response: a code check, one issue per cause

- **Owner:** Dmytro
- **Slice:** Roadmap 105.06, "Code check: slow response". It covers issue library rows 7
  (slow response) and 6 (agent stopped responding). It builds on 105.07 (the latency
  parts).
- **Design:** `designs/28-slow-response.md`, the prompt from the roadmap row.
  - Export "Connexity design review (29)", checked against the prompt on 2026-11-27.
  - Taken from it: the Call and Issue screens and the new Latency Bar component.
- **MCP:** `get_call` and `get_issue` give the finding's detail: the silence, the
  ordered parts, the tools in the wait and the agent's settings. The issue's tip says
  what usually fixes each cause. Contract entries updated.

## Goal

Connexity flags a slow answer: the caller stops speaking, and the agent's first sound
comes more than 3 seconds later. It is a rule in code with no model cost and needs no
spec. Each slow answer is a critical finding at its moment. One issue per cause, the
part of the wait that took longest: a tool by name, the model, speech to text, the
voice, or cause unknown.

What the stored calls show (300 random graded calls, measured with 105.07's code on
their stored payloads and logs, counts only, 2026-11-28):

- 769 answers to a caller; 128 slow (17%), on 61 calls (20%).
  - The middle slow answer waits 4.5 s, and one in ten 9.5 s or more.
  - The wait phrases excused none, as the Issues session also found (2 of 255).
- Uneven by agent: 77 of the 128 are on one agent, 36 and 15 on the two others.
- Only 38 of the 128 have Retell's own timing line. The other 90 are answers right
  after a tool call, which Retell's log does not time, or answers its log skipped.
- **The cause** under the row's rule, "unknown when no part explains the gap"
  (decision 1):

  | How the cause is chosen | Tool | Model | Speech to text | Voice | Unknown |
  |---|---|---|---|---|---|
  | Unknown when the unexplained time, all of it, is longer than the longest part | 21 | 3 | 0 | 0 | 104 |
  | Unknown when the longest unexplained stretch is longer than the longest part | 36 | 3 | 0 | 0 | 89 |
  | The longest part, whatever is unexplained; unknown only with no part at all | 81 | 22 | 15 | 1 | 9 |

  Even on timed answers with no tool, the unexplained time is usually longer than the
  model's: Retell's own numbers account for about half of a slow wait. The rest is
  likely the platform deciding the caller has stopped, which no platform reports.

## Changes

**The check, `slow_response`** (a code check, registered beside the others).

- **Where it measures:**
  - From the caller's last word to the agent's first sound after it, by word timings.
  - Silence that follows the agent's own words is never measured: that is the caller
    not answering.
  - The agent's first sound may be speech inside the wait ("let me check"). The wait
    still runs to the agent's real answer, which 105.07's parts describe.
- **Slow:** the silence is over 3 seconds (Decided, Dmytro 2026-11-26).
- **Excused:** the agent's previous turn asked the caller to wait. This is a fixed list
  of English phrases in the check's code (Decided, Dmytro 2026-11-27: "lets start with
  list"): "one moment", "just a moment", "let me check", "let me look", "let me see",
  "hold on", "bear with me", "give me a second", "one second", "just a second",
  "please hold". The list is documented in the issue-types doc.
- **Severity:** critical by default, so one slow answer fails the call (Decided, Dmytro
  2026-11-26).
- **Category:** Responsiveness.
- **Needs:** `timing`. The parts are used when the answer has them. With none, the
  cause is unknown and the finding names any tool that ran in the wait, from the tool
  events.
- **The cause** (decision 1): the longest of speech to text, the model, each tool and
  the voice. When the unexplained time, all of it, is longer than that part, or the
  answer has no parts, the cause is unknown. Agent speech and unexplained time are
  never a cause.
- **The issue:**
  - One per agent and cause (Decided, Dmytro 2026-11-27: "issue per cause is ideal";
    "confirm one issue per tool").
  - The key is `tool:<name>` for a tool, so a tool named "model" cannot collide, and
    the cause's name otherwise.
  - It is titled "Slow response: schedule_appointment", "Slow response: model",
    "Slow response: speech to text", "Slow response: voice" or "Slow response: cause
    unknown".
- **The finding:**
  - It points at the caller's last turn and the agent's answer, so "jump to moment"
    lights both. Its moment is the answer.
  - Its detail holds the silence, the whole wait to the real answer, the ordered parts
    (kind, milliseconds, tool name and result), the tools that ran in the wait, and the
    agent's turn-taking settings when the platform gave them.

**Release.** Like every new check, it runs over stored calls in the backlog pass.
Findings on calls that started before its release are retroactive and count for
nothing in the score. Calls whose parts 105.07 has not read yet are measured without
them; parts that arrive later change nothing, since a check runs once per version.

**MCP.**

- `get_call` and `get_issue` give the detail, and the detail fields are described.
- The issue's tip says what usually fixes each cause:
  - a tool: its backend, and its "speak during execution" and "speak after execution"
    settings;
  - the model: a smaller model or a shorter prompt;
  - speech to text: its mode;
  - the voice: the voice provider or the voice;
  - unknown: the turn-taking settings, starting with responsiveness, and the platform's
    own call log.
- A rule says that it is found by a rule in code, and how the cause is chosen.
- Contract entries for `get_call` and `get_issue`.

**Screens (design 28).**

- **Call screen:** the slow finding's row reads "Slow response · 7.4 s of silence",
  Critical.
  - It has the latency bar, the full width of the row, in time order and coloured by
    part.
  - It has a marker at 3 s, a quiet line with the agent's settings, a part's name and
    duration on hover, and a tool's result.
  - A finding with no parts shows an all-grey bar, with any tool from its own
    timestamps.
- **Issue page:**
  - "Slow response" as the type line, with the cause as the title.
  - Each affected call shows its silence and a small bar without labels; a call with
    several slow answers shows the longest.
  - The line on how it was found: "Found by a rule: the agent's first sound came more
    than 3 seconds after the caller stopped. The cause is the part of the wait that
    took longest."
- The bar is one component, used on both.

**Docs.**

- `issue-types.md`: the check's row and section, the wait phrases, and that row 6 is
  covered by it.
- `checks-and-incidents.md`, and the decision log.
- Issue library rows 7 and 6 in Notion set to Built on merge.

## Decisions

From the roadmap row, decided by Dmytro on 2026-11-26 and 2026-11-27, all in force:

1. **3 seconds, with the wait exception.** "slow response over 3 seconds to answer -
   unless in previous turn it asks to wait while he is doing something".
2. **Critical.** "longer then 3 seconds ... sounds critical to me - its degrades call a
   lot".
3. **One issue per cause; a tool is a cause; no single "no tool" issue.** "issue per
   cause is ideal"; "confirm one issue per tool"; "one for no tool is too big. This is
   where breakdown comes in".
4. **The cause is the longest part.** "one cause, the longest part". Dmytro objected to
   blaming a tool that returned quickly: "if slow turn had tool before but tool
   returned quickly and the problem was in breakdown why we cant flag it as TTS problem
   for example?".
5. **Cause unknown.** "we should have cause unknown and the issues will grouped here
   (or rather findings)".
6. **Wait phrases are a fixed list in code.** "lets start with list".
7. **A bar, not a line of numbers,** from the caller stopping to the real answer.
8. **"Agent stopped responding" (row 6) is not a separate check:** this check covers it.

Asked in this plan:

1. **Cause unknown when the unexplained time is longer than the longest part.** Decided,
   Dmytro 2026-11-28 (chose "Keep the row's rule", shown the table above).
   - The cause is the longest of speech to text, the model, a tool and the voice. When
     the unexplained time, all of it, is longer than that part, or there are no parts,
     the cause is unknown.
   - On stored calls this sends about 8 in 10 slow answers to "Slow response: cause
     unknown", with the tools in the wait named on each finding.

Proposed, not asked:

- The tool key is `tool:<name>`, and issues are titled from a subject.
- The finding points at the caller's last turn and the answer.
- Category Responsiveness.
- The wait phrases as listed above.

## Done when

- A caller turn followed by more than 3 s of silence before the agent's first sound is
  a critical finding at the answer. A silence after the agent's own words is not, and
  neither is one after the agent asked the caller to wait.
- Its issue is the cause: the longest named part, or unknown when the unexplained time
  is longer or there are no parts. It is titled as above, one per agent and
  cause. Two slow answers with the same cause on one call are two findings of one
  issue.
- Speech inside the wait ends the silence, while the bar runs to the real answer.
- With no parts, the cause is unknown and the finding names the tools in the wait.
- The detail carries the silence, the wait, the parts, the tools and the settings.
  `get_call` and `get_issue` give it, with the tip per cause, and the contract tests
  pass.
- The call screen and the issue page show the bar as the design does.
- The issue-types doc has the check's row; its test passes.
- Tests on invented calls cover each of these.

## Out of scope

- Excusing a wait by a model's judgement, and wait phrases in other languages.
- Measuring the time the platform takes to decide the caller has stopped (no platform
  reports it).
- Judging old calls again when their parts arrive after the check ran.

## Risks

- **It fails many calls on some agents.** On the stored sample, 20% of graded calls,
  and most slow answers on one agent. That is the point of a critical check, but the
  dashboard and score will drop when it is released. Retroactive findings count for
  nothing, so only calls from its release on lower the score.
- **85 of the Issues session's 255 slow answers followed a caller turn of one or two
  words.** That may be the platform waiting to be sure the caller finished. It is not
  looked at yet.
- **Word timings are the platform's own,** and the gap depends on them.

## Outcome

### Deviations from the plan

- **A word said while the agent is still talking opens no wait** (found in review). A
  caller's "yeah" in the middle of the agent's turn would otherwise have flagged the
  agent's next turn as slow.
- **The cause sums each kind over the wait:** the model before and after a tool counts
  as one model time, and the same tool twice as one. This keeps "the part that took
  longest" from splitting one cause in two.
- **The tool's key is `tool:<name>`** and issues are titled from a subject, as
  proposed.
- **The bar** is one frontend component (`latency-bar.tsx`), with its colours in the
  theme file like every other colour. Its tooltip names a part and its duration, and a
  tool's result. It does not quote what the agent said inside the wait, because a
  finding's detail never holds what a party said.
- **The issue page's moment column reads "Silence"** for a slow response issue, with the
  gap and the small bar.

### Check results

| What | How | Result |
|---|---|---|
| The longest part names the cause; the finding points at the caller's turn and the answer; detail and parts | `test_the_longest_part_names_the_cause` | Pass |
| Speech inside the wait ends the silence; the model summed over the wait | `test_the_model_summed_over_the_wait_can_be_the_cause` | Pass |
| Unexplained longer than any part is cause unknown, naming the tool | `test_unexplained_time_longer_than_any_part_is_cause_unknown` | Pass |
| No parts: tools drawn from timestamps, cause unknown | `test_with_no_parts_the_tools_are_drawn_from_their_timestamps` | Pass |
| 2.9 s, an announced wait, and silence after the agent's own words are not slow | `test_quick_answers_waits_announced_and_silence_after_the_agent_are_not_slow` | Pass |
| A word said while the agent talks opens no wait | `test_a_word_said_while_the_agent_talks_opens_no_wait` | Pass |
| Each slow answer is its own finding | `test_each_slow_answer_is_its_own_finding` | Pass |
| Through the engine: the call screen, the issue page's affected call, `get_issue`'s steps and rules, `get_call`'s detail | `test_the_screens_and_mcp_show_the_wait` | Pass |
| The issue-types doc row | `test_issue_types_doc.py` | Pass |
| MCP contract and adapter | `mcp_server` tests | Pass |
| Frontend | `pnpm lint`, `pnpm turbo check-types` | Pass |
| Every gate | `make check`, once, before the pull request | 1 of 1,275 backend tests failed; every other gate passed. `test_call_screen.py`'s invented call has a real 7.5 s silence, so it now also has a slow response finding. The test now expects it, and its file passes; the full run was not repeated. |

Measured with the built check on a new random sample of 300 stored calls: 98 slow
answers on 56 calls (19%), 74 cause unknown, 20 a tool, 4 the model.

### Review (`/code-review`)

- **Fixed, important:** a caller's backchannel during the agent's turn flagged the
  agent's next turn as slow.
- **Fixed, small:** a slow response issue's next steps had lost the step on marking a
  wrong finding as a false positive.

### Not done

- **Most slow answers are "cause unknown"** (decision 1), because Retell's numbers cover
  only about half of a slow wait. The tip for unknown points at the turn-taking
  settings.
- **Short caller turns** (one or two words) before a slow answer are not looked at.
- **Issue library rows 7 and 6** are set to Built in Notion after the merge.

### Pages for Dmytro to open

- **A call with a slow answer** (on hosted data, any call where the agent took more than
  3 s after the caller):
  - The finding reads "Slow response · N s of silence", Critical, with the issue's name
    under it.
  - The latency bar has its parts in time order, the 3 s marker, ticks, and a
    tooltip on hover.
  - The agent's settings line is under the bar once 105.07's pass has read the call.
  - Clicking the time lights the caller's turn and the answer.
  - Before 105.07 has read a call's log, its bar is grey "Unexplained" with any tool
    drawn in.
- **A "Slow response: …" issue page:**
  - The "Found by a rule" line.
  - The "Silence" column with each call's gap and a small bar.
