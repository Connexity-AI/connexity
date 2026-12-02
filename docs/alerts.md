# Alerts

Connexity records what happens to each issue and lets you say which of those events
reach which Slack channels. Connect Slack first ([`slack.md`](./slack.md)).

## On screen

**Settings › Alerts** lists each alert as one sentence, with when it last sent and how
many messages it sent in the last 30 days, or why it cannot deliver. Open one to change
its four parts; the preview beside it updates as you change them, without saving, and
suggests a narrower alert when it would send a lot. "Send a test" posts the alert's
message, marked as a test, and "What it sent" lists its latest messages.

On an **issue's page**, "Alert me about this issue" starts an alert for it, or "Covered
by 2 alerts" lists the alerts that already take it; **Mute** silences it for a day, a
week or until unmuted. Its history shows what was sent and every mute.

Anyone in the workspace can do all of this on screen.

## Events

- **New:** an issue shows up for the first time.
- **Reopened:** an issue you marked fixed came back after the fix went live, or an issue
  archived "until it spikes" spiked.
- **Spiking:** an issue crossed the line you set: by default at least 5 calls and 20% of
  the agent's calls in 24 hours. It fires when the line is crossed, then stays quiet
  until the issue drops below it.

Only calls as they happen alert: a first scan of older calls, a re-check after a new
check is added, and test calls never do.

## An alert

- **When:** New, Reopened, Spiking, or any mix.
- **Which issues:** by severity, by agent (none chosen means every agent, later ones
  too), by kind (category or check), or named issues.
- **Where:** one or more Slack channels.
- **How often:** Spiking at most once per issue per hour, day or week. New and Reopened
  always send.

Before saving, an alert says what it would have sent: "In the last 30 days this alert
would have sent 14 messages about 6 issues." It is an estimate.

## In Slack

Each issue gets one thread per channel. The first message is the issue's card: its
severity, what happened, its title with a link, the agent and version, the workspace,
and how many of the agent's calls it hit in the last 24 hours. Later events reply in the
thread and the card is updated; Reopened also shows in the channel. When many events
come at once (more than 5 from one alert in 10 minutes), the rest arrive as one message.

If an alert cannot deliver (Slack access removed, a channel archived, Connexity not in a
private channel), your assistant tells you first.

## Muting

Mute an issue for a day, a week or until you unmute it. No alert sends about it; it
still counts in your score.

## With your assistant

Your assistant reads, previews and creates alerts (`list_alerts`, `write_alert`). It
narrows, turns off or deletes one, or mutes an issue (`mute_issue`), only after you say
yes. Every change is recorded with who made it.

## What is never sent

No call content: no transcript text, caller names or phone numbers.
