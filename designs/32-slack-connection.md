# Prompt for Claude Design: Slack in agency settings

Pasted into the existing Connexity project in Claude Design for roadmap 105.18, "Slack
connection for an agency". Plan: `plans/2026-12-02-slack-connection.md`. The result is
the Slack section of `screens/Connexity Agency.dc.html` (export of 2026-12-02).

The same export also has the alerts screens of 105.19; they arrive with that task.

Where the build differs from the prompt, because no alerts exist yet (Proposed by Claude,
accepted with the plan): the disconnect dialog says "Connexity stops sending to it.
Messages already in Slack stay." with no alert count, and the line under the connections
says only "Only Admins see this. No call content goes to Slack."

---

```txt
Update agency settings in the existing Connexity project, in dark and light, using
the existing design system. Keep everything else as it is.

What changes. An agency admin can connect Slack, so that Connexity can send alerts
to Slack channels. An agency may connect more than one Slack workspace, and chooses
which of its client workspaces may use each one. Nobody but an admin sees this.

1. A "Slack" section in agency settings

- Not connected: one line, "Send alerts to your team's Slack channels.", and a
  "Connect Slack" button.
- Connected, one row per Slack workspace:
  - its name, "Connected by Alex on Dec 2";
  - "Used by 3 workspaces", opening a list of the agency's workspaces with a
    switch on each;
  - a menu: Send a test, Reconnect, Disconnect.
- "Connect another Slack" under the rows.

2. States

- Just connected: the list of workspaces open, all off, with "Choose which
  workspaces may send alerts to this Slack."
- Used by none: "No workspace uses this Slack yet."
- Needs reconnecting: the row in the warning colour, "Slack access was removed.
  Alerts can't be delivered.", with Reconnect.
- Connecting was cancelled or failed: one line saying so, with Try again.

3. Dialogs

- Send a test: choose a channel, then Send. Then "Sent to #voice-alerts", or the
  reason it failed. A private channel Connexity isn't in: "Invite Connexity to
  this channel in Slack first."
- Disconnect: "4 alerts in 2 workspaces will stop being delivered. They are kept."

Show it with: not connected; two Slacks connected ("Northwind Agency" used by 3
workspaces, "Acme Dental" used by 1); the list open; needs reconnecting; both
dialogs.
```
