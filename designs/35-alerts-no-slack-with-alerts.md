# Prompt for Claude Design: alerts with no Slack, when alerts exist

For roadmap 105.19's rebuild to the design (`plans/2026-12-02-alerts-screens-to-design.md`).
The design's "Slack not connected" state (B4) replaces the list, and shows a workspace
with no alerts. It does not show a workspace that has alerts while its Slack is
disconnected or needs reconnecting (Decided by Dmytro, 2026-12-02: "Update design
first").

---

```txt
Update Settings > Alerts in the existing Connexity project (Connexity Settings, the
Alerts section, and the Connexity Alerts canvas), in dark and light, using the
existing design system. Keep everything else as it is.

Add one state next to B4 ("Slack not connected for this workspace"): the same
workspace, but it already has three alerts, and its Slack was disconnected (or needs
reconnecting). The person must still see their alerts and why they can't deliver.

Show:
- The "no Slack" message: "Alerts send to Slack, and no Slack is connected for
  Bright Dental yet." with "Ask an agency admin to connect Slack." (a member) or
  "Connect Slack in Agency settings" (an admin). Decide where it sits: above the list,
  inside the list card's header, or as a banner.
- The list below it, with each alert's row in the "can't deliver" style and the
  reason "No Slack is connected for this workspace".
- Whether "New alert" is offered while no Slack is connected.

Show it for a member and for an admin.
```
