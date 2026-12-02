# Alerts: which issue events reach which channels

Connexity records **issue events** and an **alert** says which of them reach which Slack
channels. Nothing is sent to Slack yet: sending arrives in the next update. Until then,
`list_alerts` shows what each alert would send (`would_send`).

## Issue events

- **New:** an issue appears for the first time on a live call. An issue a first scan or a
  sync found first is not new later: it was already in the list.
- **Reopened:** an issue marked fixed came back after the fix went live, or an issue
  archived "until it spikes" spiked.
- **Spiking:** the issue crossed the alert's own line (below). Fires on crossing, then
  stays quiet until the issue drops below the line.
- **Fixed** is recorded too, but only as a line in the issue's thread: no alert chooses it.

Only **live** events can alert: a production call that arrived as it happened (webhook,
ingest API or the scheduled pull) and ended in the last 24 hours, with a finding that is
not retroactive. First scans, syncs and re-checks never alert.

## An alert's four parts

- **When:** any of `new`, `reopened`, `spiking`. Spiking's line: at least `spike_calls`
  calls (default 5) and `spike_share` percent of the agent's calls (default 20; may be
  left out with `no_spike_share`) in `spike_hours` hours (default 24).
- **Which:** `severities`, `agent_ids` (none means every agent, later ones too),
  `kinds` (category keys or check types) and `issue_ids`, which replace the other three.
  Every filter with choices must match; any choice within one matches.
- **Where:** channels from `list_destinations` (`connection_id` and `channel_id`).
- **How often:** Spiking at most once per issue per `hour`, `day` (default) or `week`.
  New and Reopened always send.

Muted issues (`mute_issue`), archived issues, findings marked false positive and deleted
agents send nothing. An alert whose named issues are all archived stays and says it is
silent.

## What you may do

- **On your own:** read, preview, create, broaden. Tell the person the preview.
- **Only after the person's yes in this conversation,** with `approved`: narrow (remove
  an event, raise a threshold, add a filter or remove a choice, remove a channel, less
  often), turn off, delete, mute. Without it the tool refuses and says why.
- Every change is recorded with who made it.

## The preview

"In the last 30 days this alert would have sent 14 messages about 6 issues." It replays
stored findings as if they had arrived live, so it is an estimate. Over 20 messages,
suggest a narrower alert: critical issues only, named agents, or fewer events. Pass
`save` false to preview a change without saving it.

## What is never sent

No call content: no transcript text, caller names or phone numbers.
