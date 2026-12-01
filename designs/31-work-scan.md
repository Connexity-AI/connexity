# Prompt for Claude Design: Work while the first scan runs

Paste everything below the line into the existing Connexity project in Claude Design. It
changes the onboarding states of `Connexity Work`, for roadmap 102.573, "Work shows what the
assistant is really doing during onboarding". Plan:
`plans/2026-12-01-work-shows-onboarding.md`.

---

Change **Work** (`Connexity Work`) in its onboarding states, in dark and light, with the
Connexity Design System as it is.

## What was wrong

While Claude Code was already scanning calls, Work showed "Add the agents to watch" in
progress with the scan's numbers, "Scan recent calls" locked, and an issue the scan had
just found on top of To do. Dmytro: "it's misleading what it's doing".

## How it works now

- Each onboarding step is done when its own work is done. Adding agents is done once they
  are added; bringing in and checking their calls is the scan's.
- The row in progress is always the step the assistant is on, with the assistant's name.
- While the scan runs, what it finds is part of the scan: it is counted on the scan's row,
  and is not in To do. When the scan ends, the issues become tasks in To do.

## What to show

1. **Work while the scan runs.** In progress: "Scan recent calls", held by "Dima's Claude
   Code · Onboarding", with its progress, 199 of 694 calls and 0 of 2 agents done, and what
   it found so far, 3 issues, 1 of them critical. What it found opens Issues. To do: "Write
   the spec for each agent" (Blocked by: Scan recent calls) and "Answer the open questions"
   (Blocked by: Write the spec for each agent). Done: "Add the agents to watch", "Connect
   your voice platform", "Assistant connected".
2. **The same with nothing found yet,** and with one issue that is not critical.
3. **Just after the scan ends:** the issues are rows in To do, each under the spec that
   blocks it, and "Scan recent calls" is in Done.
4. **The scan before its first call:** the row is in progress and there are no numbers yet.
5. **Nobody is scanning:** "Scan recent calls" is in To do, free, half done (199 of 694
   calls), with what it found.
6. **Agents added later,** after onboarding: "Scan recent calls" is in progress for one new
   agent, 40 of 120 calls, beside ordinary issue rows.
7. **The side panel of the scan's row** in states 1 and 5: the same facts as the row, and
   what it found, which opens Issues.
8. **The holder's chip** with a long name: "Dima's Claude Code, work laptop · Onboarding".

The progress and what was found are facts to glance at; they must not compete with the
row's title. Severity uses the system's words and colours. Do not estimate when the scan
will end.

## Avoid

- Listing the issues themselves on Work while the scan runs.
