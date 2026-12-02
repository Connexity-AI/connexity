# Alerts: sending to Slack

- **Owner:** Dmytro
- **Slice:** Roadmap 105.185, "Alerts: issue events, alerts and sending", the second of its
  two pull requests (Decided by Dmytro, 2026-12-02: "For PR lets do two"). The model, the
  events and the alerts are in `plans/2026-12-02-alerts.md` (Connexity-AI/connexity#288);
  this plan is only the sending, and builds on that branch.
- **Design:** no UI change. The Slack message is proposed here: the Claude Design export
  has no Slack message.
- **MCP:** `list_alerts` says when an alert cannot deliver and lists what was sent;
  `get_next_task` names an alert that cannot deliver; `send_test_message` takes `alert_id`.
  Contract entries and the alerts guide updated.

## Goal

The alerts defined in the first pull request reach Slack: once per event per channel, in
one thread per issue, with the protections against alert fatigue, and nobody is left
believing an alert works when it cannot deliver.

## Changes

### Notifications (`notification`)

One message an alert sends, with `company_id`: its destination, its issue (empty for a
burst), the events and alerts it carries, its state (waiting, held, sent, failed,
dropped, each failed or dropped one with the reason), tries, when to try next, and the
Slack message id. Each issue event gets `matched_at` once the scheduled run has looked at
it, so no event is matched twice.

### The scheduled run

After the call pull and Spiking, with up to 15 seconds (the pull's share drops from 45
to 40; Slack's timeout here is 5 seconds a call), never inside a request that stores a
call:

1. **Match** the live events not yet matched (`alerts_for_event` from the first pull
   request). One notification per event per destination, naming every alert that took
   it (Decided 2026-12-01). Spiking: when two alerts on one channel have different lines,
   only the first to cross sends about that issue that day (accepted with the first
   plan).
2. **Bursts:** an alert's first five events in 10 minutes wait as usual; from the sixth
   on they are held, and when the 10 minutes end the held ones become one message per
   channel with counts and a link to the issues list (accepted with the first plan). When
   the issues come from a check first released in the last day, it says so: the agent
   did not get worse that day.
3. **Send** what is due, each notification once (claimed with `FOR UPDATE SKIP LOCKED`).
   Just before sending, a notification is dropped, with the reason, if its issue was
   archived or muted, its finding marked false positive, its agent or workspace deleted,
   or every alert it carries was turned off or deleted.
4. **Fixed** adds its line to each thread the issue already has, and edits the first
   message. It never starts a thread.

### One thread per issue per channel (`issue_thread`)

The first notification about an issue in a channel posts the issue's card; it is kept as
the thread's first message. Every later event replies in the thread and edits the card
to the issue's state now. Reopened is also shown in the channel (`reply_broadcast`).

Proposed, the card:

```txt
🔴 Critical · New
Book only after the address and zip code are provided            ← link to the issue
Front desk · version 17 · Bright Dental
3 of 41 calls in the last 24 hours · now Open
```

A reply in the thread:

```txt
Spiking: 9 of 22 calls (41%) in the last 24 hours, over the line of 5 calls and 20%.
Reopened: came back on version 18, after the fix in version 17 went live.
Marked fixed in version 18 by Alex.
```

Warning issues use 🟡. A notification carrying two alerts ends with "Alerts: Critical to
#voice-urgent, All new issues". No transcript text, caller names or phone numbers: the
title is the issue page's title, which for a spec rule is the rule's text.

### Failures

- **Retries:** 1, 5, 15 and 60 minutes, then failed. When Slack says to wait, its wait.
- **Access removed or a permission missing:** the connection is marked as needing
  reconnecting (105.18) and everything waiting for it fails with that reason.
- **Channel archived, or Connexity not in it:** failed with the reason, no retry.
- **An alert that cannot deliver** says why in `list_alerts` (`cannot_deliver`), and the
  next `get_next_task` answer names it first, until a later message to that channel goes
  through or the alert changes.

### MCP

- **`list_alerts`:** each alert's `cannot_deliver` (empty when fine) and its last 20
  notifications (event, issue, channel, state, reason, when). `would_send` stays for
  events not yet sent.
- **`get_next_task`:** a first step per alert that cannot deliver, saying why and what
  the person does (reconnect at the link, invite Connexity, choose another channel).
- **`send_test_message`** with `alert_id`: the card of the alert's latest matching issue
  (or an example card when there is none), marked "Test", to each of its channels; no
  thread is kept.
- Rules: "Nothing is sent yet" is removed.

### Docs

`docs-internal/alerts.md` (sending, the card, failures), `docs/alerts.md` (the note that
sending is coming goes), the alerts guide, `docs-internal/deployment.md` (the scheduled
run's split).

## Decisions

Decided by Dmytro (2026-12-01, the roadmap row, and 2026-12-02, the first plan): one
notification per event per channel; one thread per issue per channel with the first
message edited; Reopened shown in the channel; no call content; all the fatigue
protections; Slack being down never delays a call or a check; silent failure is worse
than no alert.

Dmytro approved this plan with every point below on 2026-12-02 ("merged approve").

Proposed by Claude:

- The card and the replies above.
- Sending gets up to 15 seconds of the minute; the pull 40.
- Retries 1, 5, 15, 60 minutes, then failed.
- A dropped notification keeps its reason, so `list_alerts` can say why nothing came.
- A test card is never threaded and leaves no thread behind.

## Done when

Against the local database through the API and the scheduled run's step, Slack mocked
with `respx`:

- An event matching two alerts on one channel sends one message naming both; on two
  channels, one each.
- The first message about an issue in a channel starts a thread; later events reply and
  edit the card; Reopened is broadcast; Fixed adds its line only where a thread exists.
- Spiking from two alerts on one channel sends once that day.
- More than 5 events of one alert in 10 minutes: five sent, the rest one message when the
  10 minutes end; from a check released that day, it says so.
- A notification is sent once when two runs overlap.
- Slack's timeout, empty and malformed answers retry with backoff then fail; a rate limit
  waits as told; removed access marks the connection and fails what waits; an archived
  channel or one Connexity is not in fails at once.
- Muted, archived, false positive, deleted agent or workspace, alert turned off: dropped
  with the reason.
- `list_alerts` shows `cannot_deliver` and the sent messages; `get_next_task` names the
  alert until a message goes through.
- `send_test_message` with `alert_id` sends a test card to each channel.
- No call content in any message; the scheduled run's other steps still run when Slack is
  down.
- Contract tests pass; `make check` passes.

## Out of scope

- The screens (105.19).
- Receiving anything from Slack; quiet hours; on-call; other destination kinds.

## Risks

- **The minute is shared.** A slow Slack is capped at 15 seconds a run; what is left
  waits for the next minute.
- **Rate limits:** Slack allows about one message per second per channel. A burst is one
  message, so this binds only with many alerts on one channel.
- **The card's wording** is proposed here, not designed. 105.19 may change it.

## Outcome

Built as planned: notifications and issue threads (migration 0066), matching, bursts and
sending from the every-minute run, the card and thread replies, retries and failures,
`cannot_deliver` and the sent messages in `list_alerts`, the warning first in
`get_next_task`, and `send_test_message` with `alert_id`. Nothing was tried against a
real Slack: every Slack call is mocked.

### Deviations from the plan

- **Two alerts on one message** end with "(for 2 alerts)", not their names: alerts have
  no names, and their sentences are too long for a Slack line.
- **Events recorded before this change count as matched** (migration 0066), so turning
  sending on sends nothing old.
- **From the code review:** a burst counts events, not messages, so an alert with two
  channels still sends five events before holding; a failed edit of the card no longer
  makes the thread reply go out again; two runs at the same time skip each other's
  events (`FOR UPDATE SKIP LOCKED` when matching).
- **The first message of a thread for Reopened or Spiking** is the card followed by the
  reason as its first reply; for New the card alone.

### Check results

Route and step tests on the local database with `TestClient` and the run's own step (no
play-through server): `test_alert_sending.py`, 15 tests, covering every "Done when"
line, with Slack's timeout, empty and malformed answers for posting and for editing the
card. `test_alerts.py`, `test_next_task.py`, `test_call_pull.py`, `test_slack.py`,
`test_workspace_deletion.py`, the schema conventions and the MCP server's 99 tests pass.

`make check`, run once after the Outcome:

| Step | Result |
|---|---|
| Plan present and complete | ok |
| Start local database | ok |
| Backend lint and format | ok |
| Backend types (pyright) | ok |
| Backend tests and coverage | ok |
| MCP server tests | ok |
| Frontend lint | ok |
| Frontend types | ok |
| Generated client is fresh | ok |

For Dmytro to check on screen:

- `/mcp-docs`: `send_test_message` and `list_alerts` describe sending and tests of an
  alert. No other screen changes.
- On production, once merged, with a Slack connected: an alert on a test channel sends
  the card on the next New issue; a reply appears in its thread for later events.

### Not done

- Nothing tried against a real Slack; the card's wording is proposed, not designed
  (105.19 may change it).
- Spiking and sending share the minute with the pull; measured only at test scale.
