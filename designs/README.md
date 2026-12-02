# Designs

Prompts written for Claude Design, where Dmytro designs the web app's screens, and the
table of who does what. They are reference for the sessions that build each feature;
the screens themselves live in Claude Design.

- **Numbered prompts (`01-` to `18-`)** were pasted into Claude Design in order. Each
  later prompt changes earlier ones, so read a screen's prompts in order: a later prompt
  wins. `15-assistant-tasks.md` arrives with the "Next task for the assistant" pull
  request; `16-work.md` replaces it. Prompt 14 (suggested answers) was deleted with 10.123,
  because Connexity shows no suggested answers. `12-adjustments.md` holds many small numbered changes across the app; a later
  item wins over an earlier one.
- **`who-does-what.md`** is the job-by-job split between Connexity, the assistant and the
  person. Its short form is [`docs-internal/responsibilities.md`](../docs-internal/responsibilities.md).

## Screens

`screens/` is an export of the Connexity project from Claude Design (HTML, one file per
page, plus `support.js`, the runtime they need). Open a page in a browser, or read its
markup. Pages link to each other by file name, so keep the names as they are. For how a
screen looks, the exported page wins over the prompts that produced it.

| Page | What it shows | Roadmap |
|---|---|---|
| `Connexity Design System.dc.html` | Tokens, type, components | Every UI feature |
| `Connexity Sidebar.dc.html` | The app shell: sidebar, profile menu, workspace picker | Milestone 1 |
| `Connexity Onboarding.dc.html` | Readiness as the first screen after sign-up; replaced by onboarding tasks on Work, and the screen deleted with 10.129 | Superseded |
| `Connexity Readiness Bar.dc.html` | The Readiness stripe and ring, and the app stripes for billing: first scan done, out of usage, unpaid, and a failed payment (the last is not built) | Milestones 1 and 5; Balance, included usage and pause |
| `Connexity Calls.dc.html`, `Connexity Call.dc.html` | The calls list and a single call | Milestone 1 |
| `Connexity Agents.dc.html` | The agents list | Milestones 1 and 2 |
| `Connexity Agent Profile.dc.html` | The agent page and its tabs (`... v1` is an older version; ignore it) | Milestones 2 and 6 |
| `Connexity Work.dc.html` | Work: the assistant's tasks, what waits for the person, onboarding as tasks; the page a person lands on ([`docs-internal/work.md`](../docs-internal/work.md)) | Demo, after the next task feature |
| `Connexity Action items.dc.html` | Replaced by Work; the page was deleted with 10.128, when its questions moved onto Work as cards | Deleted |
| `Connexity Issues.dc.html`, `Connexity Issue.dc.html` | The issues list and a single issue | Milestones 3 and 4 |
| `Connexity Incidents.dc.html`, `Connexity Incident.dc.html` | Incidents and the Playbook | Milestone 5 (Playbook later) |
| `Connexity Sign in.dc.html` | Sign in, create an account, connecting an assistant, and password reset (`17-password-reset.md`). Its invite screens are not built yet | Milestone 9; password reset |
| `Connexity Password Reset.dc.html` | Every password reset screen and state on one canvas, with both emails | Password reset |
| `Connexity Email.dc.html` | The emails Connexity sends. Built: reset, the Google-only note and the agency invite. Billing emails are not built yet | Password reset, invites, then billing |
| `Connexity Agency Members.dc.html` | Agency settings › Members in every state, the invite email, accepting an invite, the profile menu with two agencies and Settings › Team, on one canvas (`18-agency-members.md`) | Invites and Members screen |
| `Connexity Billing.dc.html` | Agency settings › Billing: balance, usage, subscription, top-ups, card, invoices and the failed-payment states. Built so far: the subscription card, the payment method and the billing details | Subscription and card; the balance and top-up rows |
| `Connexity Workspaces.dc.html` | Agency settings › Workspaces in every state: the table, the delete dialog, deleting, done, failed, the last workspace and the email, on one canvas (`19-delete-workspace.md`) | Delete workspace data |
| `Connexity Workspace Deleting.dc.html` | The full page for a person whose open workspace was deleted | Delete workspace data |
| `Connexity Settings.dc.html` | Workspace settings | Milestones 7, 8 and 10 |
| `Connexity Work Onboarding Scan.dc.html` | Work while calls are scanned: every state ([`31-work-scan.md`](./31-work-scan.md); export of 2026-12-01) | Built with 102.573 |
| `Connexity Assistant Connect.dc.html` | Every state of connecting an assistant: the page it opens, Connect assistant on Work, Create token in Account ([`30-connect-assistant.md`](./30-connect-assistant.md); export of 2026-11-30) | Built with 102.572 |
| `Connexity Account.dc.html`, `Connexity Agency.dc.html` | Personal settings, agency settings and billing | Milestone 9 |
| `Connexity Alerts.dc.html`, and the Alerts parts of `Connexity Settings.dc.html` and `Connexity Issue.dc.html` | Settings › Alerts and the issue page's alerts in every state ([`33-alerts.md`](./33-alerts.md), and [`35-alerts-no-slack-with-alerts.md`](./35-alerts-no-slack-with-alerts.md) for a workspace with alerts and no Slack; export of 2026-12-02, review 34). Built to the design state by state (`plans/2026-12-02-alerts-screens-to-design.md`). Settings shows only its Alerts section | Built with 105.19 |
| `Connexity Agency.dc.html`, Slack section | Agency settings › Slack in every state: not connected, two Slacks, the workspaces list, needs reconnecting, cancelled and failed, and the test and disconnect dialogs ([`32-slack-connection.md`](./32-slack-connection.md); export of 2026-12-02). The same export's alerts screens (`Connexity Alerts.dc.html`, the Alerts parts of Settings and Issue) arrive with 105.19 | Built with 105.18 |
| `Connexity Home.dc.html` | Dashboard (was Home) | Milestone 10 |
| `Connexity Roadmap.dc.html` | Replaced by Work; the zoomed-out roadmap is parked until after the demo | Superseded |
| `Connexity MCP Docs.dc.html` | The public MCP page, `/mcp-docs`. The setup link under the connect command was built before the design ([`34-setup-link.md`](./34-setup-link.md), to run) | 102.5748 |
| `Connexity.dc.html` | The whole project on one canvas | Reference |

The export is a snapshot (2026-11-16). When Dmytro changes a screen in Claude Design, he
exports again and the files here are replaced in a pull request. A feature's plan names
the page and the export date it was built against.

## Which source wins

Where a prompt and a document in `docs-internal/` or `CLAUDE.md`
disagree, the document wins and the prompt is history. For example, prompt 03 says the
spec is created on connection; the assistant now writes it as a Readiness step.

A build shows only what works (`CLAUDE.md` rule 14): prompts describe the whole vision,
and a feature builds only its part. All names and numbers in the prompts are
placeholders.
