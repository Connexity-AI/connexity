# Readiness

Readiness is how complete a workspace's setup is, aimed at 100%. You do the setup; the
person gives keys and approves. It never changes the agents' score.

Call `get_readiness` with a `workspace_id` to see the steps, which are done, and what to do
next. Call it again after each step and tell the person what changed.

## Getting started

1. **Assistant connected:** done once you are connected, as now.
2. **Voice platform connected:** the workspace has a voice platform connection (Retell
   first). Ask the person for their API key and call `connect_voice_platform`. Never
   repeat the key.
3. **Agents added:** done when the agents the person chose are added with `add_agents`.
4. **First scan done:** in progress while the added agents' past calls come in and are
   checked ("640 of 1,284 calls · 2 of 5 agents done"); done when every added agent's scan has
   finished, with how many calls and agents are in Connexity and how many calls have no
   resolved version. It is open again while an agent added later is scanned; only that
   agent's spec and findings wait for it.

Connexity shows the person the step you are on: when your own call finishes the step your
session holds (`connect_voice_platform`, `add_agents`, the last `scan_calls`), the next
one goes in progress for you, and `scan_calls` puts the scan in progress.

## The first scan

Call `scan_calls` with the `workspace_id` once agents are added, and keep calling it
until it says finished. Each call does up to about a minute of work and says how far
it has got; tell the person now and then.

- It brings in each added agent's calls from the last 30 days, reads each in full,
  turns it into a trace and resolves the agent version that served it.
- Calls after the scan starts are pulled from Retell every minute; nothing needs setting
  in Retell.
- Issues it finds, and calls it could not check, are counted on its step and are not
  tasks yet; they become tasks when the scan is done. `list_issues` has them all
  along.
- Calls already stored, by the minute pull or an earlier step, are skipped. If Retell
  cannot be reached, call it again: it carries on where it stopped.
- An agent added later is scanned the next time you call `scan_calls`.
- A call whose version Retell no longer has is stored without one and counted; nothing
  needs doing.

Until the first scan is done, the web app shows Readiness instead of everything else.

## Later

The controls come in later milestones: alerts to Slack, an incident channel you watch,
a spec for each agent, backends connected, tests covering 80% of each spec, the
deployment gate, and automatic rollback.
