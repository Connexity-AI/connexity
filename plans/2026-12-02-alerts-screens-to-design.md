# Alerts screens, built to the design

- **Owner:** Dmytro
- **Slice:** Roadmap 105.19, "Alerts screens", a correction. Connexity-AI/connexity#290
  built the screens from the design's wording but not its layout or controls; this pull
  request rebuilds them to match the design, and writes down how screens are built from a
  design so it does not happen again.
- **Design:** Claude Design export of 2026-12-02, already in `designs/screens/`:
  `Connexity Settings.dc.html` (the Alerts section, states list, silent, empty, no Slack,
  one alert as a draft and saved), `Connexity Alerts.dc.html` (the canvas that shows those
  states and the issue page's), `Connexity Issue.dc.html` (covered by, mute, muted,
  history). Every element below is read from that markup.
- **MCP:** none needed. One field is added to the web's issue page answer (below); the
  assistant's tools do not change.

## Goal

The alerts screens look and work as designed, state by state, and the selected-chip
colour bug (dark text on dark grey, near-white on near-white) is gone everywhere it
appears. The process says plainly that a screen copies its design's layout, controls and
wording.

## Changes

### How screens are built (Decided by Dmytro, 2026-12-02)

A section **"Follow the design closely"** in `frontend/CLAUDE.md`, and a line in
`docs-internal/development-lifecycle.md` under "UI: the design comes first":

1. Before building a screen, open the design export's HTML for every state and copy its
   layout, controls, wording and design-system components. Never swap a control for
   another (chips for a dropdown, a list for a picker).
2. A plan may leave a designed state out (rule 14) but never build it differently. If the
   design does not work, stop and change the design first.
3. No screenshots or browser checks; Dmytro tests the screens.

### The colour bug

`bg-accent` is shadcn's hover colour (`--accent: var(--wash)`), not the design's accent,
which the build calls `accent-ink`. Chosen chips are rebuilt to the design (no accent at
all: `border-ink bg-wash text-ink font-medium` with a 14px check), and the two other
places that use `bg-accent` as a fill switch to `bg-accent-ink`:
`components/issues/not-counted.tsx` and `components/agency/slack-view.tsx` (the
workspace switch).

### Settings › Alerts: the list (B1, B2, B3, B4)

- **The list** is one card with its own header: "Alerts", "Slack messages about issues",
  and a small "New alert" button (32px, 13px, no icon; a `sm` size on `Button`). The
  intro sentence outside the card goes.
- **Each row:** the sentence (off: `ink-secondary`, not faded), then the "can't deliver"
  line (warning, with its icon) or "Silent while the issue is archived", **and always**
  the meta line: "Last sent 2 hours ago · 4 in the last 30 days", "Last sent Nov 21" when
  off, or "Nothing sent yet". A status column: a green dot and "On", the dot and "On" in
  warning when it cannot deliver, or "Off". The "More" menu as now. No row tint.
- **The footer line** as now.
- **Empty (B3):** "Alerts", the sentence on what an alert is, a 36px "New alert", then
  "Or ask your assistant" over a code box with the request and a Copy button ("Copied"
  for 1.8s).
- **No Slack (B4):** "Alerts", "Alerts send to Slack, and no Slack is connected for
  {workspace} yet.", then "Ask an agency admin to connect Slack." or, for an Admin,
  "Connect Slack in Agency settings" with an arrow, when the workspace has no alerts.
- **No Slack, with alerts:** not in the design yet (Decided, below). Until its export,
  the list shows as designed (B1), each row with its "can't deliver" line, without the
  card; the prompt `designs/35-alerts-no-slack-with-alerts.md` asks for the state, and it
  is built as designed once exported, in this pull request if the export arrives first.

### One alert (B6 draft, B7 saved)

- **Layout:** the "‹ Alerts" back link and the live sentence above; then the form card
  and, outside it, the actions row, beside the 320px Preview card; for a saved alert, the
  full-width "What it sent" card below.
- **The live sentence** is the heading (20/32): plain words in `ink-secondary`, each part
  an underlined button that opens its menu: which ("a Critical issue", "any issue",
  "“{title}”", "2 named issues"), when ("New or Reopened"), agents ("any agent", names,
  "N agents"), where ("#a and #b", "a channel"), and with Spiking "at most once per issue
  per {day}". Multi-choice menus stay open; single-choice menus close.
- **The form card:** rows with a 112px label column and the controls to its right.
  - **When:** New, Reopened, Spiking as chips (the design's chips). With Spiking, one
    line: "at least [5] calls and [20]% of the agent's calls in [24 hours ▾]", the
    window a menu of 1 hour, 24 hours, 7 days.
  - **Which issues:** three dropdowns, "Severity Any ▾", "Agents Any ▾", "Kind Any ▾",
    each a multi-check menu, then "Choose named issues instead". Named: a pill per issue
    with its remove button, an "Add issue" dashed pill with a menu of open issues, and
    "Use severity, agents and kind instead", which keeps the issues.
  - **Where:** a pill per chosen channel ("#channel", its Slack's name, remove), "Archived
    in Slack" when the channel is gone, and an "Add channel" dashed pill with a menu
    grouped by Slack. The wall of every channel goes.
  - **How often** (with Spiking): "At most once per issue per" and a segmented hour /
    day / week.
- **Actions, outside the card:** Save (disabled when something is missing, or nothing
  changed on a saved alert), Send a test (also for a draft), Cancel (back to the list),
  then one status: "Saved", "Test sent to #a and #b" with a check, or what is missing:
  "Choose when it sends.", "Choose at least one issue.", "Choose at least one channel.",
  "Enter how many calls make a spike."
- **Defaults:** a new alert is New and Reopened, Critical. From an issue: Spiking, with
  that issue named.
- **Preview card:** "Preview" heading; the sentence ("… would have sent nothing." at
  zero); 30 bars, 48px, a baseline, empty days drawn as nothing, each bar titled "Today:
  3 messages"; "30 days ago … Today"; "That's a lot. [Critical only] would be 9." as one
  line with the inline button; the top 5 issues with their counts, then "N more issues";
  the estimate line.
- **What it sent:** a card with "What it sent · Latest first" and a table: Time ("Today
  11:02", "Yesterday 16:05", "Nov 30 10:12"), Event, Issue (a link to the issue; a burst
  "3 new issues on Car service booking", linking to Issues), Channel, Result ("Sent" or
  "Not sent: {reason}" in critical). Empty: "Nothing sent yet."

### The issue page (B8, B9, B10)

- **"Alert me about this issue"** without the icon; it opens a new alert with this issue
  and Spiking.
- **"Covered by N alerts ▾"** opens a popover (400px): "Alerts that cover this issue",
  each alert's sentence and "Last sent …" linking to it, "Muted, so neither sends: muted
  until dec 9." when muted, and "New alert for this issue".
- **Mute** without the icon opens a popover: "Mute this issue", "No alert sends about it
  while it is muted.", three radio options (For a day / Until Dec 3, For a week / Until
  Dec 9, Until unmuted), For a week chosen, "It still counts in the score.", Cancel and
  Mute.
- **Muted:** a bordered pill with the bell-off icon, "Muted until Dec 9" (or "Muted"),
  and an Unmute button (not underlined).
- History lines already match.

### Backend

- The issue page's `covered_by` gives each alert's last sent time, for "Last sent …" in
  the popover.
- Choices give each agent and kind the names the menus show (as today); the window menu
  maps 1 hour, 24 hours, 7 days to `spike_hours` 1, 24, 168.

## Decisions

Decided by Dmytro, 2026-12-02: the screens match the design; the "Follow the design
closely" rules above.

Decided by Dmytro, 2026-12-02 (this plan's question): **update the design first** for a
workspace with alerts and no Slack ("Update design first"). The prompt is
`designs/35-alerts-no-slack-with-alerts.md`; the rest of the rebuild does not wait.

Dmytro approved the plan with every point below on 2026-12-02 ("approve build"), and sent the export with prompt 35's state.

Proposed by Claude:

- **Kind's menu lists the real kinds** (the categories and checks Connexity has); the
  design's four kinds are placeholder data, as the designs README says of names and
  numbers.
- **An alert whose window is not 1, 24 or 168 hours** (set through the assistant) shows
  its own value as a fourth choice in the window menu, so opening it changes nothing.
- **A burst in "What it sent"** reads "3 new issues on Car service booking" when its
  events share one event and one agent, else "9 issues on 2 agents".

## Done when

- Frontend lint, types and build pass; `make check` passes.
- The Outcome compares every state (B1 to B10) with the design, element by element, and
  names any difference left, with why.
- For Dmytro on screen, dark and light: each of B1 to B10, and the not-counted button and
  the Slack workspace switch with the colour fix.

## Out of scope

- New behaviour: nothing here changes what alerts do.
- The other Settings sections.

## Risks

- **In-flow menus with checkmarks** need Radix checkbox items that stay open; a menu that
  closes on each pick would be a swapped control under the new rule.
- **Popovers instead of dropdowns** on the issue page need a popover primitive; one is
  added to `packages/ui` if none fits.

## Outcome

Rebuilt from the export of 2026-12-02 (`Connexity design review (34)`), which adds the
state prompt 35 asked for: a workspace with alerts and no Slack. `Connexity Alerts`,
`Connexity Settings` and `Connexity` are replaced in `designs/screens/`. The rule
"Follow the design closely" is in `frontend/CLAUDE.md` and the lifecycle guide.

### Deviations from the plan

- **The sentence is worded by the design's rules everywhere** (the list, the editor, the
  assistant's answers): "When a Critical issue is New or Reopened on any agent, tell
  #voice-alerts.", "any issue", "a channel", ", at most once per issue per day". The
  backend's `sentence` was rewritten to match; the Spiking numbers are no longer in it.
- **"Send a test" works on a draft** as the design shows: a new route,
  `POST /alerts/test`, tests the parts as they are.
- **New backend fields:** the list answers the workspace's name ("no Slack is connected
  for Bright Dental"), each covering alert its last sent time, and a burst its words.

### Comparison with the design, state by state

- **Settings frame:** matches (Alerts is the only section, by rule 14).
- **B1 list:** matches: the card header with "Alerts", "Slack messages about issues" and
  the small "New alert"; rows with the sentence (off in `ink-secondary`), the warning
  or silent line plus the meta line, the On / Off status column, the More menu, the
  footer. Left: "Last sent" reads "N hours ago" up to six hours, then "today 11:02",
  then "Nov 21"; the design shows all three forms without saying when each applies.
- **B2 silent:** matches.
- **B3 empty:** matches, with the code box and Copy ("Copied" for 1.8s).
- **B4 no Slack:** matches, with the workspace's name.
- **No Slack with alerts (prompt 35):** matches: the notice inside the card under its
  header, "New alert" hidden, each row "No Slack is connected for this workspace".
- **B6 / B7 one alert:** matches: the back link; the sentence with underlined parts and
  their menus; the form rows with a 112px label column; the chips; the Spiking line with
  the window menu; the Severity, Agents and Kind dropdowns; named issues as pills with
  "Add issue"; Where as pills with "Add channel" and "Archived in Slack"; the How often
  segments; Save (disabled when something is missing or nothing changed), Send a test,
  Cancel and the status line; the Preview card; "What it sent" as a table. Left:
  - Kind's menu lists Connexity's real kinds (accepted with the plan).
  - A window set through the assistant other than 1, 24 or 168 hours is a fourth choice
    (accepted with the plan).
  - "What it sent" shows "Sending" for a message not sent yet and "Many" as a burst's
    event; the design shows neither case.
  - A refusal from the server shows in the status line in `critical`; the design has no
    server error.
- **B8 covered by:** matches: the button with its chevron and the 400px popover with each
  alert's last sent, the muted note and "New alert for this issue".
- **B9 mute:** matches: the 320px popover, the three radio options with their dates, For
  a week chosen, Cancel and Mute.
- **B10 muted:** matches: the bordered pill, "Muted until Dec 9" or "Muted", Unmute.
- **History lines:** unchanged, they matched.
- **The colour bug:** chosen chips follow the design (no accent); the "not counted"
  button and the Slack workspace switches use `accent-ink`.

### Check results

`make check`, run once after the Outcome: every step ok (plan, local database, backend lint and format, pyright, backend tests and coverage, MCP server tests, frontend lint, frontend types, generated client). The backend's alert tests (`test_alerts_web.py`, now 12,
`test_alerts.py`, `test_alert_sending.py`, `test_issue_page.py`) pass, including the
sentence's wording and the draft test.

For Dmytro to check on screen, dark and light: B1 to B10 and the no-Slack-with-alerts
state, against `designs/screens/Connexity Alerts.dc.html`; the "not counted" button on
an issue page; the workspace switches in Agency settings › Slack.

### Not done

- `designs/34-setup-link.md` (the `/mcp-docs` link) is still to run; this export does
  not include it.
