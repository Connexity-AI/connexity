# Prompt for Claude Design: alerts in workspace settings and on the issue page

Pasted into the existing Connexity project in Claude Design for roadmap 105.19, "Alerts
screens". Plan: `plans/2026-12-02-alerts-screens.md`. The result is
`screens/Connexity Alerts.dc.html` (every state), and the Alerts parts of
`screens/Connexity Settings.dc.html` and `screens/Connexity Issue.dc.html` (export of
2026-12-02, Part B; Part A is `32-slack-connection.md`).

What an alert is, and every rule about it, is in `docs-internal/alerts.md`. Where the
build differs from the prompt: Settings shows only its Alerts section, because the other
sections are not built.

---

```txt
Update the workspace settings and the issue page in the existing Connexity project,
in dark and light, using the existing design system. Keep everything else as it is.

What changes. A person can define alerts: which changes to which issues Connexity
tells the team about in Slack. An alert has four parts and always reads as one
sentence:

  When a Critical issue is New or Reopened on any agent, tell #voice-alerts.

A notification is one message an alert sent. Notifications are never to-dos: no
inbox, no badge, no sidebar item. The aim is few, trusted messages, so the screen
helps a person write a narrow alert. It must not look like a wall of checkboxes.

1. Settings > Alerts: the list

- One row per alert: its sentence; on or off; "Last sent 2 hours ago" or "Nothing
  sent yet"; "14 in the last 30 days". A menu: Turn off, Delete.
- An alert that can't deliver: the warning colour and the reason ("#voice-alerts
  was archived in Slack").
- An alert whose only issue is archived: "Silent while the issue is archived".
- "New alert" at the top.
- Empty: one line on what an alert is, "New alert", and the request a person can
  copy for their assistant: "Set up Connexity alerts for critical issues."
- Slack not connected for this workspace: "Ask an agency admin to connect Slack."
  An admin sees a link to agency settings instead.

2. One alert

The sentence at the top, live, with each part editable in place (a small menu on
the underlined words), and the four parts below for anyone who prefers a form:

- When: New, Reopened, Spiking. Choosing Spiking opens one line: "at least [5]
  calls and [20]% of the agent's calls in [24 hours]". The share may be empty.
- Which: severity, agents, kind of issue, or named issues. Unset parts read as
  "any". Choosing named issues puts the other filters away.
- Where: one or more Slack channels.
- How often, shown only with Spiking: at most once per issue per hour, day, week.

Beside it, the preview, updating as parts change:
- "In the last 30 days this alert would have sent 14 messages about 6 issues.",
  a small bar per day, and the issues with their counts.
- Over about 2 a day, a quiet suggestion: "That's a lot. Critical only would be 9."
- A muted line: "An estimate: past calls counted as if they had just happened."

Then Save, "Send a test", and once saved "What it sent": the latest notifications
with time, event, issue, channel, and sent or the reason it failed. A grouped one
reads "9 new issues on Inbound agent".

3. The issue page

- "Alert me about this issue" in the page's actions: opens a new alert with this
  issue filled in. When alerts already cover it: "Covered by 2 alerts", listing
  them.
- "Mute": for a day, a week, or until unmuted, with a line "It still counts in the
  score." A muted issue shows "Muted until Dec 9" with Unmute.
- History lines: "Alert sent to #voice-alerts: Spiking", "Muted for a week by
  Alex", "Unmuted".

Show it with:

- The list with four alerts: "When any issue is New on any agent, tell #voice-all";
  "When a Critical issue is New or Reopened on any agent, tell #voice-urgent";
  one on the named issue "Slow response: schedule_appointment" (Spiking) to
  #backend; one that can't deliver; one turned off.
- The list empty, and with Slack not connected.
- One alert being written, preview of 62 messages with the suggestion.
- The same alert narrowed to Critical, 9 messages, saved, with what it sent
  including one grouped notification and one failed.
- An issue page covered by 2 alerts; the same page muted.
```
