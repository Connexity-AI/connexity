# The first scan's limit in observed minutes

- **Owner:** Dmytro
- **Slice:** Roadmap 102.574, "First scan limit in minutes". It follows "Balance, included
  usage and pause" (`plans/2026-11-24-balance-and-pause.md`), which built today's limit
  in calls.
- **Design:** a text change only, `designs/29-first-scan-minutes.md`. It covers the
  first-scan stripe and the Billing usage line, which say what the scan read.
- **MCP:** no tool is added or removed. The included scan's fields and texts say
  minutes: the first-scan answer in the billing and usage tools, and `scan_calls`'s
  rules. Their `/mcp-docs` entries and input descriptions are updated.

## Goal

The free first scan a new agency gets is counted in observed minutes, the unit the
price uses, in place of calls (Decided, Dmytro 2026-11-25: "we need to count internal
cost same way by minutes not calls as price and decide on how many mins we give for
free scan").

- **New limits:** 1,000 observed minutes per agency and 200 per agent. They replace 500
  calls per agency and 100 per agent.
- **Unchanged:** the last 30 days only, and one included scan per voice platform
  account.
- **Why it is affordable:** Connexity's own model cost is about $0.00005 per observed
  minute against a price of $0.03. So 1,000 minutes cost Connexity about $0.05 and are
  worth $30 at list price.

## Changes

**Counting a call's minutes the way the price does.**

- An observed minute is each started minute of a real call, counted whole: a 61-second
  call is 2 minutes (`crud/usage.observed_minutes`).
- The first scan counts the same way, before it stores anything. The listing it already
  reads from Retell gains each call's end time (`end_timestamp`, in the same list
  answer), so every listed call has its minutes.
- One helper turns a call's start and end into minutes, for both the usage meter and
  the scan, so the two cannot drift.

**The limit** (`app/services/first_scan.py`, `app/models/billing.py`).

- The constants become `FIRST_SCAN_MINUTES_PER_AGENT = 200` and
  `FIRST_SCAN_MINUTES_PER_AGENCY = 1000`. The call constants are deleted.
- **Which calls:** the scan takes the agent's latest finished calls, newest first, while
  their minutes still fit in what is left. Calls are whole, so it stops at the last call
  that fits: the first one that does not, and everything older, is left out (from the
  row).
- **What is left:** the smaller of 200 minutes for the agent and 1,000 for the agency
  less what its other agents' included scans took.
- **Recorded on the agent:**
  - new `scan_minutes`: the minutes the included scan covers;
  - new `scan_window_minutes`: what the 30 days held, set only when the limit cut it.

  They sit beside today's `scan_total` and `scan_window_total` (calls), which the
  scan's progress still counts. One migration adds the columns.
- **Agents scanned before this change** in an agency still on its first scan have no
  `scan_minutes`. Their share is counted from the minutes of the calls they stored
  (Proposed), so an agency mid-scan is not given more than 1,000 minutes.
- A subscribed agency's scans have no limit, as today.

**What the person sees** (design 29, text only).

- `FirstScanPublic` gains `minutes_checked` and `minutes_of` beside the call counts.
- The first-scan stripe and the Billing usage line say what the scan read, in minutes
  (decision 1). The call counts stay in the API for the scan's progress.

**MCP.**

- The first-scan fields (`FirstScan` in the adapter) gain the minutes, described.
- `scan_calls`'s rules say the included scan's limit when it applies: "the included first
  scan reads each agent's latest calls up to 200 observed minutes, and 1,000 for the
  agency".
- The billing rule that names `first_scan` says it is counted in minutes.
- `/mcp-docs` entries for the changed tools.

**Docs.** `docs-internal/billing.md` (the included first scan), the decision log, and a
note in `designs/21-billing-usage.md` pointing to design 29.

## Decisions

From the roadmap row, decided by Dmytro on 2026-11-25:

- **Minutes, not calls:** 1,000 observed minutes per agency and 200 per agent.
- **Unchanged:** the last 30 days, and one included scan per voice platform account.
- **Calls are whole:** the scan stops at the last call that still fits.

Asked in this plan:

1. **The stripe and the Billing line say minutes only.** Decided, Dmytro 2026-11-28
   (chose "Minutes only"): "Your first scan checked the latest 1,000 of 2,340 minutes."
   and "Your first scan is included: the latest 1,000 minutes of 2,340 checked". With no
   limit reached: "Your first scan is included: 1,284 minutes checked".

Proposed, not asked:

- One helper for a call's observed minutes, shared by the meter and the scan.
- Agents scanned before the change count by their stored calls' minutes.
- The call counts stay for the scan's progress ("199 of 694 calls stored").

## Done when

- An agency on its first scan:
  - an agent whose 30 days hold more than 200 observed minutes is scanned for its latest
    calls that fit in 200, newest first, and stops at the first call that does not;
  - across agents the agency stops at 1,000 minutes;
  - a subscribed agency is not limited.
- A call's minutes are counted as the price counts them: 61 seconds is 2 minutes.
- An agency mid-scan with an agent scanned before the change is not given more than
  1,000 minutes.
- `FirstScanPublic` and MCP's `FirstScan` carry the minutes. The stripe and the Billing
  line read as design 29 says, and the contract tests pass.
- One included scan per voice platform account, as before.
- Tests on invented agencies and Retell lists (`respx`) cover each of these.

## Out of scope

- The price or the subscription.
- Charging for the first scan.
- Any limit on a subscribed agency's scans.

## Risks

- **An agency with a few very long calls gets fewer calls:** 1,000 minutes may be fewer
  than 500 calls. That is the decision: the limit follows cost.
- **Retell's list must carry `end_timestamp`.** A listed call without one has no minutes.
  Proposed: it counts as the one started minute it surely has, so a call with no end
  never makes the scan unlimited.

## Outcome

### Deviations from the plan

- **The design shows "1,000" as fixed text;** the build shows the minutes the scan
  actually read. Calls are whole, so that can be just under 1,000.
- **An agent scanned before the change** counts by its stored calls' minutes within its
  first scan's window only (`scan_from` to `scan_until`; found in review).
- **The MCP server's texts** say "up to a limit in observed minutes" and do not repeat
  the numbers. The backend's `scan_calls` rule gives them from the constants (found in
  review).
- **`FirstScanPublic` keeps the call counts** (`checked`, `of`) beside the new minutes.
  The scan's progress still counts calls; the screens read the minutes.

### Check results

| What | How | Result |
|---|---|---|
| The included scan stops at each agent's and the agency's minutes; the summary in calls and minutes; the agent's recorded minutes | `test_the_included_first_scan_reads_the_latest_minutes_up_to_its_limit` | Pass |
| A 61 s call is 2 minutes; the scan takes the newest calls that fit and stops at the first that does not | `test_minutes_are_counted_like_the_price_and_calls_stay_whole` | Pass |
| An agent scanned before the change counts by its stored minutes | `test_an_agent_scanned_before_the_change_counts_by_its_stored_minutes` | Pass |
| A subscribed agency is not limited; one included scan per voice platform account | the existing tests in `test_balance_and_pause.py` | Pass |
| The scan, billing and usage routes | `test_mcp_scan_calls.py`, `test_billing.py`, `test_billing_usage.py`, `test_usage.py` | Pass |
| MCP contract and adapter | `mcp_server` tests | Pass |
| Frontend | `pnpm lint`, `pnpm turbo check-types` | Pass |
| Every gate | `make check`, once, before the pull request | Pass |

### Review (`/code-review`)

Two small findings, both fixed:

- the minutes of an agent scanned before the change had no end to their window;
- the MCP server's texts repeated the limits as fixed numbers.

### Not done

- **A single call longer than 200 minutes never fits,** so that agent's included scan
  reads none of its calls. This follows the rule that calls are whole.

### Pages for Dmytro to open

- **An agency after its first scan, with more than 1,000 minutes in its 30 days:**
  - the calm stripe reads "Your first scan checked the latest N of M minutes. …";
  - Billing reads "Your first scan is included: the latest N minutes of M checked".
- **One under the limit:** Billing reads "Your first scan is included: N minutes
  checked", and the stripe says "Your first scan is done. …".
