# Prompt for Claude Design: slow response and the latency bar

Paste everything below the line into the existing Connexity project in Claude Design. It
changes the **Call** screen (`Connexity Call.dc.html`) and the **Issue** page
(`Connexity Issue.dc.html`), and adds the **Latency Bar** component
(`Connexity Latency Bar.dc.html`), for roadmap 105.06, "Code check: slow response". Plan:
`plans/2026-11-28-slow-response.md`. The parts come from 105.07.

---

Update the single call screen and the issue page, in dark and light, using the existing
design system. Keep everything else on these screens as it is.

**What changes.** Connexity now flags a slow response: the caller stops speaking and the
agent's first sound comes more than 3 seconds later. It is critical, so it fails the
call. Each slow answer is its own finding, at its moment. One issue per cause: the part
of the wait that took longest. The issue's title names it, for example "Slow response:
schedule_appointment", "Slow response: model", "Slow response: voice", or "Slow
response: cause unknown".

The new element is a latency bar: one horizontal bar from the moment the caller stopped
to the moment the agent gave its real answer, split into coloured parts in the order
they happened.

The kinds of part, each with its own colour, the same everywhere:

- Speech to text
- Model
- Tool (labelled with the tool's name)
- Agent speech (the agent talking inside the wait, for example "let me check")
- Voice (text to the agent's first sound)
- Unexplained (time no part accounts for), in a neutral grey

A part's width is its share of the wait. A part too narrow for its label shows the label
on hover only. Under the bar, small time ticks from 0 s. A thin vertical marker on the
bar at 3 s, labelled "3 s".

## 1. The single call

- The slow response finding sits in the findings list like other critical findings, at
  its time, with "jump to moment" highlighting the caller's last turn and the agent's
  answer.
- Its row:
  - "Slow response · 7.4 s of silence", Critical;
  - the latency bar, full width of the row;
  - one quiet line under it with the agent's turn-taking settings when the platform
    gives them: "This agent: responsiveness 0.75 · interruption sensitivity 0.5 · noise
    cancellation on".
- Hovering a part shows its name and duration, for a tool also its result (ok or
  failed).
- A finding whose platform gave no parts shows a bar that is all grey "Unexplained", with
  the tool that ran (if any) drawn from its own timestamps.
- Clicking the row opens its issue, as other findings do.

## 2. The issue page

- The type line: "Slow response", with the cause as the title.
- The affected calls list: each call shows its gap ("7.4 s") and a small version of its
  latency bar, without labels. A call with several slow answers shows the longest.
- One quiet line where issues explain how they were found: "Found by a rule: the agent's
  first sound came more than 3 seconds after the caller stopped. The cause is the part
  of the wait that took longest."
- Everything else stays.

Show it with:

- A call screen with a slow response at 1:46: caller stops, speech to text 0.7 s, model
  1.2 s, tool schedule_appointment 3.9 s, model 1.4 s, voice 0.2 s; total 7.4 s. Issue
  "Slow response: schedule_appointment". Settings line shown.
- On the same call, a second slow response at 2:31, 4.1 s, with no tool: speech to text
  0.6 s, model 3.2 s, voice 0.3 s. Issue "Slow response: model".
- A slow response where the agent spoke inside the wait: speech to text 0.7 s, model
  2.8 s, agent speech "Let me check that for you" 1.6 s, tool get_availability 2.7 s,
  model 0.9 s, voice 0.2 s. It is flagged because the silence before the agent's first
  sound was 3.5 s; the bar still runs to the real answer, with the marker at 3 s falling
  inside the model part.
- A slow response with 10.2 s of grey Unexplained after a 0.8 s tool
  technician_notification. Issue "Slow response: cause unknown", naming the tool.
- The issue page "Slow response: schedule_appointment" with 6 affected calls, gaps from
  4.8 s to 9.1 s.
