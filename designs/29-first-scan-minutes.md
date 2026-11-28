# Prompt for Claude Design: the first scan in minutes

Paste everything below the line into the existing Connexity project in Claude Design. It
changes text only, on the **app stripe** and the **Billing** page, for roadmap 102.574,
"First scan limit in minutes". Plan: `plans/2026-11-28-first-scan-minutes.md`. It
replaces the call counts that design 21 (`designs/21-billing-usage.md`) gave these lines.

---

Change text only, in dark and light. Nothing else on these screens changes.

**What changes.** The free first scan a new agency gets is now counted in observed
minutes, the unit the price uses, in place of calls: 1,000 minutes per agency and 200
per agent. The lines that say what the scan read now say minutes.

1. **The calm stripe at the top of the app,** after the first scan:
   - when the limit was reached: "Your first scan checked the latest 1,000 of 2,340
     minutes. Start your subscription to keep checking new calls and run tests." with
     the link "Start subscription";
   - otherwise, as today: "Your first scan is done. Start your subscription to keep
     checking new calls and run tests."
2. **The muted line on Billing,** for a new agency after its first scan:
   - "Your first scan is included: 640 minutes checked";
   - when the limit was reached: "Your first scan is included: the latest 1,000 minutes
     of 2,340 checked".

Show it with an agency whose 30 days held 2,340 minutes, so the limit was reached, and
one whose 30 days held 640 minutes.
