# Slack connection for an agency

- **Owner:** Dmytro
- **Slice:** Roadmap 105.18, "Slack connection for an agency". The first of three Alerts
  tasks; 105.185 (alerts and sending) and 105.19 (alerts screens) are not built here.
- **Design:** Claude Design export of 2026-12-02, page `Connexity Agency.dc.html`, section
  Slack (Part A of the export). The prompt is saved as `designs/32-slack-connection.md`.
  Part B of the same export (`Connexity Alerts.dc.html` and the alerts parts of Settings
  and Issue) belongs to 105.19 and is not copied in.
- **MCP:** two new tools, `list_destinations` and `send_test_message`, with their
  `contract.py` entries and input descriptions (Decisions, item 6).

## Goal

An agency Admin connects one or more Slack workspaces to Connexity and chooses which client
workspaces may use each one. Connexity can list the channels it may post to and send a
test message. This is what 105.185 needs before an alert can be sent anywhere.

Nothing about alerts is built: after this merges, Slack can be connected and tested, and
nothing sends to it on its own.

## Changes

### Data

- **`slack_connection`**, owned by an agency (`agency_id`): the Slack workspace's id and
  name, the bot's user id, the bot token encrypted the way provider keys are
  (`app/core/encryption.py`), the scopes granted, who connected it and when, and its state:
  `connected`, `needs_reconnecting` (with the reason) or `disconnected`. One row per agency
  and Slack workspace.
- **`slack_connection_workspace`**: which of the agency's workspaces may use a connection,
  who allowed it and when. A workspace created later is not in it until an Admin adds it.
  Deleting a workspace's data deletes its rows here.
- **`slack_connect_state`**: the one-time state of a connect attempt, tied to the Admin and
  the agency. Used once, good for 10 minutes; only its hash is stored.
- One migration adds the three tables.

### Connecting (web, Admins only)

- `POST /agencies/{id}/slack/connect` answers Slack's authorize address with a new state.
  The web app sends the browser there.
- Slack sends the browser back to `GET /api/v1/slack/callback`. The backend checks the
  state (unused, unexpired), exchanges the code with `oauth.v2.access`, stores the
  connection, and sends the browser to Agency settings › Slack with the result:
  connected (its workspace list opened, all off), cancelled, or failed.
- **Connecting the same Slack workspace again** (Reconnect, or Connect another Slack with
  the same one) updates that connection: new token, state `connected`, same workspaces.
- **Disconnect** revokes the token with `auth.revoke`, erases it, and sets the state to
  `disconnected`. The row stays, so what later points at it (105.185's alerts) stays too.
  Its workspace list is cleared. Connecting that Slack again brings the row back with no
  workspaces.
- **Choosing workspaces:** a switch per agency workspace
  (`PUT /agencies/{id}/slack/{connection}/workspaces/{workspace}`).
- `GET /agencies/{id}/slack` answers the connections that are not disconnected, each with
  its state, who connected it and when, and every agency workspace with on or off.

### Channels and the test

- **Channels:** `conversations.list` for public and private channels, archived ones left
  out, sorted by name, each with its id, name and whether it is private. Private channels
  appear only once Connexity is invited, and the answer says so in a sentence. Up to
  1,000 channels for the web picker; through MCP, a page at a time with a cursor.
- **Test message:** posted to the chosen channel, clearly a test: "Test from Connexity,
  sent by {name}. This channel can now receive Connexity alerts. Nothing needs doing."
  No call content, by rule: nothing from a call is ever put in a Slack message.
- **Who may:** on the web, the agency's Admins, for any connection of the agency. Through
  MCP, anyone in a workspace, for the connections that workspace may use.

### Slack's errors

Each becomes a state a person understands:

| Slack says | Connexity says | Connection becomes |
|---|---|---|
| `invalid_auth`, `account_inactive`, `token_revoked`, `not_authed` | "Slack access was removed. Alerts can't be delivered." | needs reconnecting |
| `missing_scope` | "Connexity needs new permissions in Slack. Reconnect." | needs reconnecting |
| `is_archived` | "This channel was archived." | unchanged |
| `not_in_channel`, `channel_not_found` | "Invite Connexity to this channel in Slack first." | unchanged |
| HTTP 429, `ratelimited`, `rate_limited` | "Slack asked us to wait {n} seconds. Try again then." (from `Retry-After`) | unchanged |
| a timeout, a 5xx, an answer that is not JSON or lacks what it should have | "Slack didn't respond. Try again in a minute." | unchanged |

A connection's state changes only when Connexity talks to Slack (connect, channels, test,
and later the alerts). Nothing calls Slack when Agency settings opens.

### Settings

- `SLACK_CLIENT_ID` and `SLACK_CLIENT_SECRET`, in `.env.example` with a line each. The
  redirect address is `<OAUTH_ISSUER_URL>/api/v1/slack/callback`, in production
  `https://api.connexity.ai/api/v1/slack/callback`.
- **Without the client id and secret,** Slack is shown nowhere: no Slack section, the web
  routes answer 404, and the MCP tools say Slack is not set up on this Connexity. Nothing
  fails.

### Screen: Agency settings › Slack

From the design, for Admins only, when Slack is set up:

- Not connected: "Send alerts to your team's Slack channels." and Connect Slack.
- One row per connection: its name, "Connected by {name} on {date}", "Used by N
  workspaces" opening the list of the agency's workspaces with a switch each, and a menu:
  Send a test, Reconnect, Disconnect. Connect another Slack under the rows.
- Just connected: the list open, all off, "Choose which workspaces may send alerts to this
  Slack." Used by none: "No workspace uses this Slack yet."
- Needs reconnecting: the row in the warning colour with the reason and Reconnect.
- Cancelled: "Connecting Slack was cancelled." Failed: "Slack didn't finish connecting."
  Each with Try again.
- Send a test dialog: the channel picker (private channels marked), Send, then "Sent to
  #channel" or the reason it failed.
- Disconnect dialog: see Decisions, Proposed.
- The line under the rows: "Only Admins see this. No call content goes to Slack." (see
  Decisions, Proposed).

### MCP

- **`list_destinations`** (`workspace_id`, optional `connection_id`, `cursor`): the Slack
  connections this workspace may use, each with its state; with `connection_id`, that
  connection's channels, a page at a time. With none, the next steps hand the person the
  link to Agency settings › Slack, or, for a person who is not an Admin, the Admins' names
  to ask. Rules: the assistant cannot connect Slack; private channels need Connexity
  invited; no call content goes to Slack.
- **`send_test_message`** (`workspace_id`, `connection_id`, `channel_id`): the test above,
  sent by the assistant's person. Answers "Sent to #channel" or the reason in the table.
- Named for destinations, not Slack, because an alert points at a destination with a kind
  (Decided 2026-12-01); email and webhooks would join as kinds of the same tools.
- `contract.py` entries and input descriptions; `/mcp-docs` shows them.

### Docs

- `docs-internal/agency.md`: a Slack section (the model, who may do what, states, errors).
- `docs/slack.md`: a short public guide: connecting, choosing workspaces, inviting
  Connexity to a private channel, what is and is not sent.
- `docs-internal/decisions.md`: the 2026-12-01 decisions, replacing the Slack part of the
  2026-11-12 incident alerts decision.
- `designs/who-does-what.md`: connecting Slack is the Admin's; the assistant lists
  destinations and sends a test.
- `designs/32-slack-connection.md` and the new `Connexity Agency.dc.html`;
  `designs/README.md` updated.
- `docs-internal/deployment.md`: the two secrets and the redirect address.

## Decisions

Decided by Dmytro, 2026-12-01 (roadmap row, "agree with all"):

1. Slack only to start, but an alert points at a destination with a kind.
2. A Slack app, not a pasted webhook URL.
3. Connected per agency by an Admin; more than one Slack; the Admin chooses which
   workspaces may use each; a workspace lists only channels from connections it was given.
4. No call content leaves Connexity.
5. Links, not buttons, in messages, so the app needs no address for receiving clicks.

Decided by Dmytro, 2026-12-02 (this plan's questions):

6. **The MCP tools are named for destinations:** `list_destinations` and
   `send_test_message` ("Destination-named").
7. **Connexity posts to public channels without an invite** (`chat:write.public`);
   private channels need Connexity invited ("Include it"). The app's scopes are
   `chat:write`, `chat:write.public`, `channels:read`, `groups:read`.
8. **A disconnected Slack leaves alerts that use it in place,** shown as unable to
   deliver ("Keep, can't deliver"). Built in 105.185; this plan keeps the connection row
   for it.
9. **Real Slack is tried on production only.** Slack accepts only https redirect
   addresses, so locally Slack stays mocked, and the Slack app has one redirect address
   ("Production only").

Proposed by Claude:

- The state is kept in the database, one-time and tied to the Admin and the agency, so
  no cookie has to cross from the web app's address to the backend's.
- Disconnect keeps the row and clears its workspaces; connecting again starts with none
  on, as the design's "just connected" shows.
- The disconnect dialog says what is true today, as no alerts exist yet: "Disconnect
  {name}? Connexity stops sending to it. Messages already in Slack stay." 105.185 adds the
  count of alerts. The design's line about what alerts contain waits for 105.185 too; the
  line under the rows is "Only Admins see this. No call content goes to Slack."
- A connection's state changes only on use; Agency settings does not call Slack.
- On a rate limit the answer says how long to wait; a request never sleeps.
- Test messages are not stored.
- Up to 1,000 channels in the web picker.
- Only the Agency page of the export is copied; the rest arrives with 105.19.

## Done when

All against the local database through the API, with Slack mocked at the HTTP layer:

- Without the Slack settings: no Slack section data, web routes 404, MCP tools say Slack is
  not set up.
- An Admin starts connecting and gets Slack's address with a state; a Member is refused.
- The callback with a good state and code stores the connection (token encrypted, state
  connected) and lands on Agency settings › Slack with it opened. A used, expired or
  unknown state, Slack's `access_denied`, and a refused, timed-out, empty or malformed
  `oauth.v2.access` answer each land on cancelled or failed and store nothing.
- Connecting the same Slack workspace again updates the one row and keeps its workspaces.
- A second Slack workspace makes a second row.
- Switching a workspace on and off; a workspace of another agency is refused; a workspace
  created later is off.
- Channels: public and private, sorted, archived left out; pages followed; an empty
  answer; a workspace not given the connection gets 404 through MCP.
- Test message: sent with the test text and no call content; each row of the errors table
  gives its sentence and, where it says so, makes the connection need reconnecting.
- Disconnect calls `auth.revoke`, erases the token, hides the connection, clears its
  workspaces; it succeeds even when Slack does not answer.
- Deleting a workspace's data removes its rows in `slack_connection_workspace`.
- The two MCP tools: their answers, rules and next steps; the link for an Admin, the
  Admins' names for a Member; contract tests pass.
- `make check` passes.
- For Dmytro on screen: locally, with the Slack settings unset, no Slack section; with
  them set, the section and Connect Slack reaching Slack's page. The rest (connect, choose workspaces, send a test, reconnect, disconnect)
  on app.connexity.ai once the keys are in, because Slack can only send the browser back
  to the production address.

## Out of scope

- Alerts, their messages and sending them (105.185); the alerts screens (105.19).
- Receiving anything from Slack: events, buttons, commands, replies, uninstall notices.
- Connecting a Slack per workspace.
- Token rotation.
- The Slack Marketplace listing.

## Risks

- **Slack's error names** for a bot in a channel it is not in are not spelled out in
  Slack's docs (`not_in_channel` and `channel_not_found` are both possible). Both map to
  the same sentence; checked against a real Slack once the keys are in.
- **An uninstalled app** is noticed only on the next use, because Connexity receives
  nothing from Slack. Until then the row shows connected.
- **Large Slack workspaces:** listing is 200 channels a request and Slack allows about 20
  requests a minute, so a workspace with thousands of channels shows the first 1,000 by
  name in the picker.

## Outcome

Built as planned: the three tables (migration 0064), Slack's OAuth with a one-time state,
the web routes, the two MCP tools with their contract entries and guide, Agency
settings › Slack, and the docs. The Slack app's keys are not in yet, so every call to
Slack is mocked with `respx`; nothing was tried against a real Slack.

### Deviations from the plan

- **A new effect on `/mcp-docs`, "Sends to Slack".** `send_test_message` has the same
  annotations as `run_scenarios` (reaches outside Connexity, not idempotent), so the page
  would have called it "Talks to your agent". A contract entry may now name its effect
  (`ToolEntry.effect`), only for a tool that reaches outside; `list_destinations` shows as
  "Reads your platform", whose line now says "Retell or Slack". The page's schema and icon
  list take the new effect. This touches the `/mcp-docs` screen, which has no design for it.
- **The app's error handler keeps an error's headers.** It dropped them, so Slack's wait
  never reached the caller as `Retry-After`. Every error answered with headers now keeps
  them (for example `WWW-Authenticate` on a 401).
- **A Slack permission is deleted with its workspace.** Planned; also seeded into the
  workspace deletion test, which checks it is gone.
- **From the code review:** two callbacks storing the same Slack at once no longer fail
  (the second updates the first's row), and starting a connect removes the Admin's used
  and expired attempts.
- **Test message text and the channel picker** follow the plan; "Only the first channels
  by name are listed." is added under the picker when a Slack has more than 1,000.

### Check results

Tests run through the API with `TestClient` on the local database (no play-through
server): `app/tests/api/routes/test_slack.py`, 48 tests, covering every "Done when" line
except the screens, with Slack's timeout, empty and malformed answers for each call.
`test_workspace_deletion.py` (11) and the MCP server tests (97) pass.

`make check` (run once, after the Outcome):

| Step | Result |
|---|---|
| Plan present and complete | ok (rerun after the Outcome was written) |
| Start local database | ok |
| Backend lint and format | ok |
| Backend types (pyright) | ok |
| Backend tests and coverage | ok |
| MCP server tests | ok |
| Frontend lint | ok |
| Frontend types | ok |
| Generated client is fresh | ok |

For Dmytro to check on screen:

- **Locally, Slack settings unset:** Agency settings has no Slack section;
  `/agency/?section=slack` shows "Slack is not set up on this Connexity".
- **Locally, with `SLACK_CLIENT_ID` and `SLACK_CLIENT_SECRET` set** (any values): as an
  Admin, Agency settings › Slack shows "Send alerts to your team's Slack channels." and
  Connect Slack, which goes to Slack's page. A Member sees no Slack section.
- `/agency/?section=slack&slack=cancelled` shows "Connecting Slack was cancelled." with
  Try again; `&slack=failed` shows "Slack didn't finish connecting." with Try again.
- `/mcp-docs` lists a Slack group with `list_destinations` ("Reads your platform") and
  `send_test_message` ("Sends to Slack", only when asked).
- **On app.connexity.ai, once the keys are in:** connect, the workspaces list open and
  all off, switch one on ("Used by 1 workspace"), Send a test (a public channel without
  an invite; a private one before and after `/invite @Connexity`), Reconnect, Disconnect
  ("Connexity stops sending to it. Messages already in Slack stay."), and the dark and
  light themes.

### Not done

- Nothing tried against a real Slack: the error names for a channel Connexity is not in
  (`not_in_channel` or `channel_not_found`) are both handled, unconfirmed.
- Dialogs open from the component's own state, as the Workspaces view does, not through
  `src/constants/events.ts` (a code review note, left as it is).
