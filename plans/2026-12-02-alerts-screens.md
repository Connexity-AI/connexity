# Alerts screens

- **Owner:** Dmytro
- **Slice:** Roadmap 105.19, "Alerts screens", the last of the three Alerts tasks. What
  an alert is, and every rule about it, is in `plans/2026-12-02-alerts.md` and
  `plans/2026-12-02-alert-sending.md` (105.185); this task only draws it.
- **Design:** Claude Design export of 2026-12-02, Part B: `Connexity Alerts.dc.html` (every
  state on one canvas), and the Alerts parts of `Connexity Settings.dc.html` and
  `Connexity Issue.dc.html`. The row's prompt is saved as `designs/33-alerts.md`; the
  three pages are copied into `designs/screens/`.
- **MCP:** no new tool; the assistant already does all of this (105.185). The preview's
  new parts (per day, per issue, the narrower suggestion) are added to the preview that
  `write_alert` and `list_alerts` answer, so the screen never knows more than the
  assistant.

## Goal

A person sees and shapes the workspace's alerts on screen: which events about which
issues reach which Slack channels, what each would send before it is saved, what each
sent, and, from an issue, "alert me about this" and mute. The screen helps write a
narrow alert; it is not a wall of checkboxes.

## Changes

### Settings in the sidebar

**Settings** joins the sidebar in its decided place (after Issues), with one section,
**Alerts**. The design's other sections (Connections, Checks, Gate, Team, Audit log) are
not built, so they are not shown (rule 14).

### Settings › Alerts: the list

- One row per alert: its sentence; on or off; "Last sent 2 hours ago" or "Nothing sent
  yet"; "14 in the last 30 days" (messages sent). A menu: Turn off (or on), Delete.
- Cannot deliver: the warning colour and the reason ("#voice-alerts was archived in
  Slack"). Silent: "Silent while the issue is archived".
- "New alert" at the top.
- Empty: one line on what an alert is, "New alert", and the request to copy for the
  assistant: "Set up Connexity alerts for critical issues."
- No Slack this workspace may use: "Ask an agency admin to connect Slack"; an Admin sees
  a link to Agency settings › Slack instead.

### One alert (new and existing)

- The sentence at the top, live, each part editable in place from the underlined words;
  the four parts below as a form: When (New, Reopened, Spiking, and Spiking's line),
  Which (severity, agents, kind, or named issues, which put the others away), Where
  (Slack channels of the connections this workspace may use), How often (only with
  Spiking).
- Beside it the preview, refreshing as parts change, without saving: "In the last 30
  days this alert would have sent 14 messages about 6 issues.", a small bar per day, the
  issues with their counts, the estimate line, and, over about 2 a day, "That's a lot.
  Critical only would be 9."
- Save, Send a test, and once saved "What it sent": the latest notifications with time,
  event, issue, channel, and sent or the reason. A burst reads "9 events in 10 minutes".
- Only what exists is offered: Slack channels, the three events.

### The issue page

- **"Alert me about this issue"** opens a new alert with this issue named. When alerts
  already take it: "Covered by 2 alerts", listing their sentences with links.
- **Mute** for a day, a week, or until unmuted, with "It still counts in the score."
  Muted: "Muted until Dec 9" with Unmute.
- **History lines:** "Alert sent to #voice-alerts: Spiking", "Muted for a week by Alex",
  "Unmuted".

### Backend: what the screens need that 105.185 did not add

Web routes in the workspace (`X-Workspace-Id`), anyone in it (Decided, above):

- `GET /alerts`: the list, with Slack's state for this workspace and whether the person
  is an Admin.
- `GET /alerts/{id}`, `POST /alerts`, `PUT /alerts/{id}`, `DELETE /alerts/{id}`,
  `POST /alerts/{id}/test`.
- `POST /alerts/preview`: the preview of unsaved parts.
- `GET /alerts/channels`: the channels this workspace may send to, by connection.
- `POST /issues/{id}/mute`; the issue page answers its mute, the alerts that cover it,
  and the new history lines.

The rules behind them move out of the MCP routes into one service shared by both, so the
web and the assistant cannot drift: validating the parts, naming channels from Slack,
deciding what narrows, recording the change.

### The preview grows

`preview` also answers messages per day and per issue, and, when the alert is not already
critical-only, what critical only would send. The MCP answers carry the same.

### Docs

`docs/alerts.md` (the screens), `docs-internal/alerts.md`, `designs/README.md`,
`frontend` sidebar note in `docs-internal/work.md` if it lists the sidebar.

## Decisions

Decided by Dmytro, 2026-12-01 (the roadmap row): people define alerts on screen or
through MCP; "alert" and "notification" as named; Settings › Alerts and the issue page,
no new sidebar item for alerts and no inbox; the preview and every fatigue control on
screen; no suggested first alert here.

Decided by Dmytro, 2026-12-02 (this plan's questions):

- **On the web, anyone in the workspace** may create, change, narrow, turn off and
  delete alerts, and mute or unmute an issue ("Anyone in workspace"). Through MCP the
  assistant still needs the person's yes and someone who can approve (105.185).
- **One pull request** ("One pull request").

Dmytro approved the plan with every point below on 2026-12-02 ("Approve, build").

Proposed by Claude:

- Settings appears in the sidebar now, with Alerts as its only section.
- The preview refreshes on every change, after a short pause in typing (300 ms).
- "14 in the last 30 days" counts messages sent, not events.
- The rules shared by the web and MCP move into one service.

## Done when

- Backend, through the API on the local database: each new route, in another workspace
  404, the preview of unsaved parts with per day and per issue counts and the
  suggestion, the mute and the issue page's new fields and history lines; the MCP
  answers unchanged except the preview's new parts.
- Frontend: lint, types and the build pass.
- For Dmytro on screen, every state in the design's Part B that the build has data for:
  the list (four alerts, empty, no Slack), writing an alert with the live preview and the
  suggestion, saving, Send a test, What it sent (with a burst and a failure), and the
  issue page covered by alerts, muted, and its history.

## Out of scope

- The Slack connection screens (105.18), a workspace feed of notifications, agency-wide
  alerts, the suggested first alert, the other Settings sections.

## Risks

- **Preview cost:** it replays 30 days on each change; fine at today's scale, and the
  pause in typing keeps requests few.
- **Two front doors, one rule:** the web and MCP share the service, so a rule changed for
  one changes for both, which is the point.

## Outcome

Built: Settings in the sidebar with its Alerts section (the list, a new alert, one
alert with the live preview, Send a test and What it sent), the issue page's "Alert me
about this issue" or "Covered by N alerts", Mute and Unmute, and history lines for
messages sent and mutes. The web routes, the preview's per-day, per-issue and
critical-only figures (on the web and in the assistant's answers), and one service for
the rules both use.

### Deviations from the plan

- **The sentence is live but not edited in place.** The design edits each part from the
  sentence's underlined words; the build shows the sentence as it changes and edits the
  parts in the form below it, which the design also has. In-place editing is left for a
  later change.
- **A burst in "What it sent"** reads "9 events at once", not "9 new issues on Inbound
  agent": a burst can mix events and agents.
- **A preview never calls Slack** (from the code review): the web sends a channel's name
  with it, trusted for the preview only; saving names it from Slack.
- **Refusals are worded for people** (from the code review), with the assistant's tool
  names kept in its next steps.
- **Without Slack, existing alerts still show** (from the code review), under the "no
  Slack" box, so their "cannot deliver" reasons stay visible.
- **An unreadable Slack token** (the encryption key changed) now counts as no access
  instead of stopping every other alert; found when stale test data broke the sending
  tests.
- "Alert me about this issue" starts a new alert with only this issue named, New and
  Reopened chosen.

### Check results

Route tests through the API with `TestClient` on the local database (no play-through
server): `test_alerts_web.py` (8), with `test_alerts.py`, `test_alert_sending.py`,
`test_issue_page.py` and `test_mcp_issues.py`, all passing; the MCP server's 99 tests
pass. Frontend lint and types pass.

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

For Dmytro to check on screen (dark and light):

- **Sidebar:** Settings after Issues; it opens Settings › Alerts.
- **No Slack for the workspace:** "Ask an agency admin to connect Slack", or for an Admin
  the link to Agency settings › Slack.
- **Empty list:** "No alerts yet." with the copyable request for the assistant.
- **New alert:** pick events (Spiking shows its line), severity, agents, kind or named
  issues, channels, how often; the sentence and the preview (bars per day, issues, the
  estimate line) follow each change; over 60 messages, "That's a lot. Critical only
  would be N." Save opens the alert.
- **One alert:** Send a test (the message arrives in Slack marked as a test); What it
  sent after a real event; the list shows last sent and the 30-day count; Turn off, Turn
  on, Delete from the row's menu.
- **Issue page:** "Alert me about this issue" with no alert; "Covered by 1 alert" once
  one takes it; Mute for a day, a week or until unmuted, "Muted until …" with Unmute; the
  history's "Alert sent to #channel: New" and "Muted for a week by …".

### Not done

- Editing the sentence in place (above).
- Nothing tried against a real Slack.
