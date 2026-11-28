# Issue types

Every check Connexity runs, what it finds and how, its category and its default
severity. This is the start of the issue type library (roadmap feature 23). A test
(`test_issue_types_doc.py`) fails when a registered check is missing here.

**Found by:** a **code-based** check is plain code over the call's stored trace:
deterministic, free to run, and each finding points at the exact tool call or sentence.
A **classifier** asks a small model typed questions (Jev) and code turns the labels into
findings; an **LLM judge** asks a language model. Every check and finding carries which
one it is (`CheckKind`), and the assistant sees it as `found_by`. How model checks run
is in [`checks-and-incidents.md`](./checks-and-incidents.md).

**Severity:** a check that fails the call makes its issues **Critical**; one that only
flags it makes them a **Warning**. The default is below, from the Issue library, and
does not depend on what decides the check; a person can change it per agent (a
decision record).

Checks are a library: a check is added only when Dmytro names it.

**False positives (105.17):** a finding of any type can be marked as a false positive,
many at once, and the mark undone. A marked finding shows on no call and counts in no
score; it is listed on its issue's page under "Not counted". A spec rule's issue also
lists the flags the LLM step dismissed there, which can be brought back. How it works
is in [`checks-and-incidents.md`](./checks-and-incidents.md).

| Type | Title | Found by | Category | Default | Key |
|---|---|---|---|---|---|
| `tool_call_failed` | Tool call failed | Code-based | Tools and integrations | Critical | The tool's name |
| `booking_details_missing` | Booking with missing or placeholder details | Code-based | Booking | Critical | The booking tool's name |
| `booking_duplicated` | Two bookings for one slot | Code-based | Booking | Critical | The booking tool's name |
| `slow_response` | Slow response | Code-based | Responsiveness | Critical | The cause: `tool:<name>`, `model`, `speech_to_text`, `voice` or `unknown`; one issue per cause, titled "Slow response: <cause>" |
| `action_claimed_without_tool` | Action claimed without a tool call | Classifier | Tools and integrations | Critical | None: one issue per agent |
| `spec_rule_broken` | Spec rule broken | Classifier | The rule's category | Critical | The spec rule's key: one issue per rule, titled by the rule. An LLM confirms flags or judges a rule alone where the rule's type says so. Only a critical rule fails the call; any other is a Warning |

## Tool call failed

A tool the agent called returned an error or timed out (the trace's tool call status).
"No result" is not a failure. Needs tool results in the trace.

## Booking with missing or placeholder details

A booking tool was called with an empty or placeholder name, street address or zip.

- **Booking tool:** its name says it books (`book`, `schedul`, `appointment`, `reserv`)
  and not that it only looks or changes one (`availab`, `slot`, `get_`, `list`, `find`,
  `check`, `search`, `cancel`, `reschedul`).
- **Name, street address or zip:** arguments whose name contains `name`, `address`,
  `street`, `zip` or `postal`.
- **Empty or placeholder:** empty, `{{...}}`, a bracketed note (`[address pending]`), a
  run of zeros (`00000`), or a word such as missing, pending, unknown, tbd, n/a.
- **The finding** names the empty arguments, never their values.
- **Limits:** a tool whose name says nothing about booking is not seen. A real value that
  contains one of those words (a street called "Pending Lane") is flagged.

## Two bookings for one slot

A booking tool was called twice or more in one call, without error, with the same time.

- **Time:** the first argument whose name contains `start`, `slot`, `datetime`, `time` or
  `date`, in that order, ignoring time zones.
- **The finding** points at both bookings.
- **Limits:** a second booking at a different time (a change of mind) is not flagged,
  though it also leaves two appointments.

## Slow response

The caller stopped and the agent's first sound came more than 3 seconds later (roadmap
105.06, `plans/2026-11-28-slow-response.md`). It covers issue library rows 7 (slow
response) and 6 (agent stopped responding): an agent that stops in the middle of a call
leaves the same gap, longer.

- **How:** code over the call's word timings, from the caller's last word to the
  agent's first sound after it. Silence after the agent's own words is never
  measured. Speech inside the wait ("let me check" while a tool runs) ends the silence;
  the wait runs on to the real answer.
- **Slow:** over 3 seconds (Decided, Dmytro 2026-11-26), unless the agent's previous
  turn asked the caller to wait. The phrases, English only: "one moment", "just a
  moment", "let me check", "let me look", "let me see", "hold on", "bear with me",
  "give me a second", "one second", "just a second", "please hold".
- **Critical:** one slow answer fails the call (Decided, Dmytro 2026-11-26).
- **The cause:** the longest of speech to text, the model, each tool (by name) and the
  voice, each summed over the wait, from the answer's latency parts (105.07). When the
  unexplained time is longer than that part, or the answer has no parts, the cause is
  unknown (Decided, Dmytro 2026-11-28: "Keep the row's rule").
- **The finding** points at the caller's last turn and the answer. It carries the
  silence, the whole wait, the parts in order (drawn from tool timestamps when the
  platform gave none), the tools in the wait and the agent's turn-taking settings.
- **Measured with the built check on 300 random stored calls (2026-11-28):** 98 slow
  answers on 56 calls (19%); 74 cause unknown, 20 a tool, 4 the model.

## Action claimed without a tool call

The agent told the caller it did something, with no tool call that did it, or after
that tool call failed. Covers changes and read-only lookups with an invented answer
(renamed from "A change confirmed without a tool", Dmytro 2026-11-17). Decided by a
classifier (Jev), Dmytro 2026-11-17.

- **Jev** labels each agent turn with what it says is already done: booked, cancelled,
  moved, notified, looked up, or nothing. The state it reads is that turn and the
  caller's turn before it. A label counts at a probability of 0.5 or more.
- **Code** then looks for a tool call that could do it, earlier in the call or during
  that turn, that did not fail. Which tools can back a claim is read from their names,
  as the booking checks do.
- **The finding** points at the turn, and at the failed tool calls when there were
  some. Its detail has the action, Jev's probability, why (no tool call, or the tool
  failed) and the model.
- **Limits:** a tool whose name says nothing about what it does backs nothing, so a
  claim it did back is flagged. A made-up fact the agent never says it looked up is a
  different type. Needs the trace to report tool calls.
- **Tried on real calls (2026-11-17):** 12 of 85 calls flagged, $0.015; not yet
  reviewed by a person.

## Spec rule broken

The agent broke one of its spec rules in a call (roadmap 105.15 and 105.16,
`plans/2026-11-26-spec-check.md` and `plans/2026-11-27-llm-step.md`).

- **How:** a classifier (Jev) answers one yes or no question per rule, "did the agent
  break this rule in this call?". Each rule is read with its clarifications in force.
  The rules that name no input are asked about the call alone, in one request. The rules
  that name inputs are asked in a second request, with the union of their short inputs.
- **Bar:** a "yes" at 0.8 or above is a finding (Decided, Dmytro 2026-11-26). Every
  probability is stored, so a new bar is a new version that reads the stored answers.
- **Which rules:** `classifier` rules raise findings from the classifier alone.
  `classifier_then_llm` flags at the bar go to the LLM step, which confirms or
  dismisses each; a dismissed flag is stored and raises nothing. `llm` rules are judged
  by the LLM step alone, on every judged call.
- **The LLM step (105.16):** one rule per request (Decided, Dmytro 2026-11-27), with
  the whole call, the inputs that rule names (long ones too) and the rule with its
  clarifications; never the agent's prompt, another rule or the classifier's score. It
  writes its reason, then the lines it rests on, then broken, kept or did not come up.
  Claude Haiku 5.5 to start (`SPEC_LLM_MODEL`; Decided, Dmytro 2026-11-27).
- **Which calls:** real calls where the agent said 10 words or more, on an agent version
  a spec covers.
  - A call is judged once, against the spec in force when it is judged; changing a rule
    does not judge it again.
  - Calls are judged from the check's release. An agent's first spec, written after
    that, judges its last 30 days once; those findings are retroactive.
- **The finding** from the classifier alone judges the whole call: no event, no
  reason. One from the LLM step points at the lines its reason rests on (the whole
  call when it named none) and carries the reason. Every finding carries the rule's
  key and text and the model that found it; a classifier's, its probability; a
  confirmed one, the LLM that confirmed it (`confirmed_by`). An `llm` rule's finding is
  found by a judge.
- **Severity:** a critical rule's finding fails the call (when the check is set to
  fail calls, its default); any other only flags it.
- **Limits:**
  - No check sees the prompt (Decided, Dmytro 2026-11-27), so a rule that rests on
    facts written in the prompt (approved claims) carries them itself.
  - A wrong dismissal by the LLM is silent: dismissed flags are shown nowhere until
    false positives can be marked (105.17).
  - A strange call on a `classifier` rule is not verified (accepted, Dmytro
    2026-11-26).
  - Measured on two agents of one platform in the lab.
