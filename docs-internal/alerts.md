# Alerts

Which issue events reach which Slack channels. Plan:
[`plans/2026-12-02-alerts.md`](../plans/2026-12-02-alerts.md) (roadmap 105.185). Built in
two pull requests: the first records events and lets alerts be defined, previewed and
read through MCP; the second sends. The screens are 105.19.

```txt
findings  →  issue events  →  alert  →  destination
 (many)       (few)           (user's)  (Slack first)
```

## Issue events (`issue_event`)

Recorded whether or not any alert exists (`app/crud/issue_event.py`):

| Event | Recorded in |
|---|---|
| `new` | `replace_findings`, when the finding creates the issue (`_issues_for` reports which it created) |
| `reopened` | `replace_findings`, when Connexity reopens it: after the fix went live, or an "archive until it spikes" spiked (the reason says which) |
| `fixed` | `set_issue_state` to resolved. Only a line in the issue's threads; no alert chooses it |
| `spiking` | `record_spikes` (`app/services/alerts.py`), per alert, from the every-minute scheduled run |

**Live.** Only a live event alerts: its finding is not retroactive, and its call is a
production call that arrived live (`call.arrived_live`) and ended in the last 24 hours.
The webhook, the ingest API and the scheduled pull store calls as live; a first scan, a
manual or background sync do not, and a call keeps what it was first stored as. Calls
stored before migration 0065 are not live.

Why the flag: in the hosted data on 2026-12-02 the only live findings over a day late
were 24 findings from one first scan, on calls stored 24 to 138 hours after they ended.
The `retroactive` flag misses them because the check was older than those calls, and
the 24-hour rule alone would let a first scan's last day through.

An issue a backfill found first is not New when a live call finds it later: it was
already in the list.

## Alerts (`alert`, `destination`, `alert_destination`, `alert_spike_state`)

Belong to a workspace (`company_id`), stored so an agency can own one later.

- **When:** some of `new`, `reopened`, `spiking`. Spiking's line: `spike_calls` (5),
  `spike_share` percent of the agent's calls (20, may be empty), in `spike_hours` (24).
  It fires when crossed and is quiet until the issue drops below (`alert_spike_state`).
  Counted over production calls; it needs one of the issue's calls in the window to have
  arrived live.
- **Which:** `severities` (critical when any counted finding fails the call),
  `agent_ids` (empty: every agent, later ones too), `kinds` (category keys or check
  types), `issue_ids` (replace the other three). Every filter with choices must match;
  any choice within one matches.
- **Where:** `destination` rows, one per workspace and Slack channel, shared by alerts.
  The channel's name is read from Slack (`conversations.info`) when an alert names it.
- **How often:** Spiking at most once per issue per hour, day or week (`spike_every`).
  New and Reopened always.
- **Off** keeps the alert. An alert whose named issues are all archived is **silent**.

Nothing goes out for an archived or muted issue, a finding marked false positive, or a
deleted agent or workspace (`alerts_for_event`).

## Muting (`issue.muted_at`, `issue.muted_until`)

For a day, a week, or until unmuted (`muted_until` empty). One mute covers every alert;
the issue still counts in the score. A decision record (`issue_muted`) either way.

## The preview

`preview` replays the last 30 days: New from each matching issue's first counted
finding, Reopened from the decision records, Spiking at each of the issue's calls with
the alert's line and How often. Messages are events times channels. It treats every
stored finding as live and says it is an estimate. Over 20 messages, the assistant is
told to suggest a narrower alert.

## Who may do what

From Dmytro's standing rules (the assistant can do everything; reducing protection needs
the person):

- The assistant alone: read, preview, create, broaden.
- With `approved` (the person's yes in the conversation), and only for someone who can
  approve: narrow, turn off, delete, mute. Narrowing is any change that sends less: an
  event removed, a Spiking line raised or its window shortened, less often, a filter
  added or a choice removed from one, a channel removed (`narrowing`).
- Every change is a decision record (`alert`, with no agent; `issue_muted`).

## Screens (105.19, `plans/2026-12-02-alerts-screens.md`)

Settings › Alerts (the list, one alert with its live preview, test and what it sent) and
the issue page (alert me, covered by, mute, history lines). Settings is in the sidebar
with Alerts as its only section. On the web anyone in the workspace may do all of it
(Decided by Dmytro, 2026-12-02); through MCP, sending less still needs the person's yes
and an approver.

Web routes: `GET /alerts`, `GET /alerts/choices`, `GET /alerts/channels`,
`POST /alerts/preview`, `GET|PUT|DELETE /alerts/{id}`, `POST /alerts`,
`POST /alerts/{id}/test`, `POST /issues/{id}/mute`. The issue page answers `muted`,
`muted_until`, `covered_by`, and history lines `muted`, `unmuted` and `alert_sent`.
The rules live in `app/services/alert_writing.py`, shared with `write_alert`.

## Assistant tools

`list_alerts`, `write_alert` (create, change, turn off, delete; `save` false only
previews), `mute_issue`; `get_issue` shows a mute. Guide: `connexity://guides/alerts`.

## Sending (`notification`, `issue_thread`)

From the every-minute scheduled run, after the call pull (whose share drops to 40
seconds) and Spiking, within 15 seconds, Slack's timeout 5 seconds a call
(`app/services/alert_sending.py`, plan
[`plans/2026-12-02-alert-sending.md`](../plans/2026-12-02-alert-sending.md)):

1. **Match** each live event not yet matched (`issue_event.matched_at`; events recorded
   before migration 0066 count as matched). One notification per event per channel,
   naming every alert that took it. Two Spiking alerts on one channel send about an issue
   once in 24 hours. Fixed follows the issue's existing threads only.
2. **Bursts:** an alert's first five events in 10 minutes send; later ones are held and,
   when the 10 minutes end, become one message per channel with counts and a link to the
   issues list, saying so when every issue's check was first released in the last day.
3. **Send** what is due, one at a time with `FOR UPDATE SKIP LOCKED`, so each goes once.
   Just before, a notification is dropped with the reason when its issue was archived or
   muted, its finding marked false positive, its agent or workspace deleted, or every
   alert it carries turned off or deleted.

**One thread per issue per channel.** The first message is the card:

```txt
🔴 Critical · New
Book only after the address and zip code are provided            ← link to the issue
Front desk · version 17 · Bright Dental
3 of 41 calls in the last 24 hours · now Open
```

Later events reply in the thread ("Spiking: 9 of 22 calls (41%) ..."), and the card is
edited to the issue's state now. Reopened is also shown in the channel. No call content:
the title is the issue page's, which for a spec rule is the rule's text.

**Failures.** Timeouts, empty or malformed answers retry after 1, 5, 15 and 60 minutes,
then fail; a rate limit waits as Slack says. Removed access or a missing permission marks
the connection as needing reconnecting and fails what waits for it. An archived channel,
or one Connexity is not in, fails at once. An alert whose channel's Slack is not
connected, or whose last message there since it last changed failed, **cannot deliver**:
`list_alerts` says why, and `get_next_task` names it first.

A test of an alert (`send_test_message` with `alert_id`) posts its latest issue's card,
or an example, marked as a test, to each of its channels, and starts no thread.
