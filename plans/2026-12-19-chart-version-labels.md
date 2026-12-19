# Version labels on the dashboard chart no longer overlap

- **Owner:** Dmytro
- **Slice:** A fix to the dashboard's "Calls per day" chart, reported by Dmytro on
  2026-12-19 ("there is a bit of mess with graph labels on x axis"). Not a roadmap row.
- **Design:** `designs/screens/Connexity Home.dc.html` draws one version label per mark
  at its day, in one 18 px row, and says nothing about marks that collide. The design
  changes first: a Claude Design prompt is below.
- **MCP:** No change. `get_dashboard` already lists the marks.

## Goal

Under the "Calls per day" chart, each version label stays readable when several agents
change version on the same day or on nearby days.

## Today

- **A version mark** is a dashed line at the middle of its day, with the version under
  the chart (`components/dashboard/dashboard-view.tsx`, `Chart`). Each label sits
  centred on its day, absolutely positioned, one row.
- **Two agents that move to new versions on the same day** get two labels at the same
  spot. On the dashboard of 2026-12-19, "37" and "39" print on top of each other, and so
  do "40" and "49".
- **Labels a day or two apart** also touch on a narrow screen, where a day is a few
  pixels wide.

## Changes

1. **Same day, one label** (decision 1, Decided): the marks of one day share one dashed
   line and one label, the versions joined, e.g. "37 · 39". Hovering it lists each agent
   and its version, as the title does today ("Agent A moved to 37 on Nov 21").
2. **Labels that would still touch drop to a second row** (decision 1, Decided). The
   chart measures its own width, estimates each label's width from its characters, and
   puts a label on the first row where it clears the one before it. The label row grows
   by 18 px per extra row; with today's data it stays one row on a desktop screen.
3. **The dashed lines** stay one per day with a mark.

## Design prompt (Claude Design, for `Connexity Home`)

> On the Dashboard's "Calls per day" chart, version marks can fall on the same day or
> on days close together, when several agents change version. Show that state with the
> chart as it is otherwise:
> - Two agents move to new versions on the same day (versions 37 and 39): one dashed
>   line and one label under the chart, "37 · 39", in the label row's existing style.
>   Hovering the label lists each agent and its version, one per line.
> - Two version changes one day apart: the second label sits in a second label row
>   under the first, so neither covers the other. The day labels stay below both rows.
> - On a narrow screen, labels that would touch move to the next row the same way.
> Keep everything else on the dashboard unchanged.

## Tests

- No frontend unit tests exist for this component. Lint, types and the build.
- **Dmytro checks the screen:** on Dashboard with "All agents" and "Last 30 days", the
  version labels under the chart don't overlap. Same-day versions read "37 · 39"; hovering
  a label names each agent. On a narrow window, labels that would touch sit on a second
  row.

## Decisions

1. **How colliding labels show:** Decided, Dmytro 2026-12-19: "Join + second row".
   Same-day versions share one label; nearby labels that would touch drop to a second
   row, so nothing is hidden.

## Done when

- No two version labels overlap at any window width.
- The design export shows the same state.

## Out of scope

- **The day labels** ("Nov 19", "Nov 26") under the version labels: they don't collide.
- **Which marks are shown,** and the backend's list of marks.

## Risks

- **The label width is estimated** from its characters (8 px each, monospace), not
  measured; a much wider font could still make two labels touch.

## Outcome

### Deviations from the plan

- **Labels are kept inside the chart:** a label on the first or last day no longer
  runs past the chart's edge (`/code-review`; the build did this before too).
- **The row width is measured before the first paint**, so labels never show
  overlapping and then jump (`/code-review`).
- **8 px between labels** in a row, not 6, as a margin on the width estimate.

### Differences from the design

- **The design export (`Connexity Home`) still shows one label per mark in one row.**
  The build joins same-day versions and adds a second row. The plan's Claude Design
  prompt brings the export in line; Dmytro runs it.

### Check results

- **Lint and types:** pass. **`make check`:** every gate passed.
- **Build:** the app compiles. Pre-rendering `/mcp-docs` times out on this machine,
  and it does on `main` too, so this change doesn't cause it.
- **`/code-review` (medium):** 4 findings. 3 fixed (above). The design difference is
  listed above.
- **Dmytro checks the screen:** Dashboard, "All agents", "Last 30 days".
  - No version labels overlap.
  - Same-day versions read "37 · 39"; hovering names each agent and its version.
  - On a narrow window, labels that would touch sit on a second row, and the day
    labels move down under them.
  - A label on the first or last day stays inside the chart.

### Not done

- **The design export update** (the prompt is in this plan).
