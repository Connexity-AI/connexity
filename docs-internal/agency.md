# Agencies

An agency is the thin account above its client workspaces. It owns the people and,
later, the billing. Clients never log in. Plan:
[`plans/2026-11-23-agency-account.md`](../plans/2026-11-23-agency-account.md). The
screens for people and invites are the roadmap row "Invites and Members screen".

## The model

- **`agency`:** a name. Every workspace (`company.agency_id`) belongs to exactly one.
- **`agency_member`:** a person in an agency, with
  - `role`: `admin` manages people and billing and creates workspaces; `member` works
    in their workspaces;
  - `all_workspaces`: reaches every workspace of the agency, including ones created
    later; when off, the person reaches the workspaces chosen for them;
  - `can_approve`: may make the critical decisions in their workspaces. Stored and
    returned today; refusing actions without it arrives with invites (Decided by Dmytro,
    2026-11-23), the first moment a person without it can exist.
- A person can be in more than one agency. Agencies share nothing.

## Access

Access is still read from `workspace_member`, in `app/crud/workspace.py`: the web
session check, every web route, every MCP route, personal access tokens and OAuth
connections. Nothing else decides who reaches a workspace.

`app/crud/agency.py` is the only code that writes those rows for a person in an agency,
which is how the two tables stay in step:

- "all workspaces": a row for every workspace of the agency, and a new row whenever a
  workspace is created there (`add_workspace`);
- chosen workspaces: exactly the chosen rows;
- a change or a removal rewrites only rows for that agency's workspaces, never
  another agency's.

A chosen workspace that is not the agency's is refused, so membership of one agency can
never give a workspace of another.

## Rules

- **Sign-up** (web, Google, the account form where an assistant connects) makes an
  agency named from the email's domain, with the person as its Admin, and their first
  workspace in it.
- **Only Admins create workspaces,** on the web and through `create_workspace`
  (Decided by Dmytro, 2026-11-23). A Member is refused with the Admins' names. On the
  web the workspace goes into the agency of the workspace the person has open; an
  assistant passes `agency_id` only when its person is an Admin of several agencies.
- **An agency always keeps at least one Admin:** removing the last one, or making them
  a Member, answers 409.
- **Removing a person** takes away the agency's workspaces at once, on the web and for
  their assistants. A web session issued for one of those workspaces is refused. If
  they reach another workspace, it is opened for them. With none left, sign-in answers
  403 "You no longer have access to any workspace"; the account itself stays.
- **What a removed person did stays on record.**

## Invites

An Admin invites people by email from Agency settings › Members, or their assistant
does after a yes. An invite (`agency_invite`) is for one address and carries the role,
the workspaces (all, or at least one chosen) and "can approve" the person will get.

- **The link** works once and for 7 days after it was last sent. Only its hash is
  stored. "Resend invite" makes a new link and restarts the 7 days; the old link stops
  working. "Cancel invite" ends it, and so does the invited person declining.
- **Who cannot be invited:** an address that is not an email, one already in the
  agency, and one that already has an open invite. Each comes back with its sentence.
- **Joining needs the invited email** (Proposed by Claude, accepted with the plan): a
  session signed in with it, a new account made for it on the invite page, or Google
  sign-in that returns it. A forwarded link is useless to another address.
- **A person who joins gets the inviting agency only,** never one of their own (Decided
  by Dmytro, 2026-11-23). An existing account keeps the agencies it had.
- **Email** is sent after the response, through the sending built for password reset.
  Without email settings, or when the provider refuses, the invite still exists and
  "Resend invite" tries again. The free plan in use sends 100 emails a day.
- An expired, cancelled, used or unknown link is the same 404.

## What "can approve" refuses

The design's sentence: "People who can approve may archive issues, close incidents,
override the gate, and change the Playbook and checks, in the workspaces they can
access." Of those, two exist today and are refused for a person without it, with the
names of the people who can approve in that workspace:

- archiving and unarchiving an issue, on the web and through `archive_issue` and
  `unarchive_issue` (which record the decision as approved by the assistant's person);
- changing a check's settings.

Resolving an issue and answering the assistant's clarification questions need no
approval (Decided by Dmytro, 2026-11-23). Closing incidents, overriding the gate and
changing the Playbook take the same rule (`require_approver`) when they are built.

## With no workspace

An agency can have no workspace: before its first, or after its last was deleted.

- **Who is let in:** a person who reaches no workspace signs in only when they are an
  Admin of an agency (Decided by Dmytro, 2026-11-24). A Member who reaches none is
  refused with "You no longer have access to any workspace."
- **Their session** has no workspace to name in a request, so the routes scoped to one
  (see Which workspace a request is for) have nothing to answer. Routes about the person, their agencies, Agency settings and Billing work.
- **Creating a workspace** with none open puts it in the agency the person is an Admin
  of and opens it at once, so their session goes on. An Admin of several agencies says
  which.
- **The web app** shows "No workspaces yet" with "New workspace" in place of the pages
  that show one workspace (the route group `app/(app)/(workspace)`); Agency settings and
  Account sit outside that group and stay reachable. Agency settings finds its agency
  through the workspace opened last, or, with none, the agency the person is an Admin of.
- **The subscription** is untouched: an agency with no workspace keeps paying until an
  Admin cancels.
- **An assistant** lists no workspaces and is told to create one for an Admin, or to
  ask an Admin.

## Links into a workspace

Every page of a workspace has the workspace's id first in its path:
`/<workspace>/work`, `/<workspace>/dashboard`, `/<workspace>/agents/<id>`,
`/<workspace>/calls/<id>`, `/<workspace>/issues/<id>` and their lists (Decided by
Dmytro, 2026-11-29). Agency settings, Account, sign-in, invites and `/mcp-docs` have no
workspace in their path. `/` opens Work of the workspace opened last.

- **Another of the person's workspaces:** the page shows it, with nothing to choose and no
  redirect; only the sidebar's workspace name is another. Their other tabs stay in
  their own workspaces.
- **A workspace the person cannot reach, or none:** the 404 page, which says neither
  where the page is nor whether it exists. So does a call, issue or agent that is not in
  the path's workspace.
- **Paths without the workspace** (`/calls/<id>` and the others from before) are gone
  and show the 404 page.
- **Links the backend gives out** carry the workspace: the "Your dashboard is ready"
  link and a test run's simulated call `url`. A new link into a workspace page does the
  same.

## Which workspace a request is for

Every request to a route scoped to a workspace names it in the `X-Workspace-Id` header
(Decided by Dmytro, 2026-11-30; `get_current_company_id` in `app/api/deps.py`). One that
names none is a 400; a workspace the person cannot reach answers 404, as one that does
not exist. Nothing falls back to a stored workspace, so a page never shows another
workspace's data.

- **The web app** adds it in one place for each kind of request (`lib/hey-api.ts`): from
  the address bar in the browser, and on the server from the page's path, which
  `frontend/apps/web/src/proxy.ts` puts on the page's request. Server actions post to
  the page's path, so they carry it too.
- **The workspace opened last** (`user.company_id`, `opened_last` in
  `GET /api/v1/workspaces/`) scopes no data. It says where `/` and sign-in land, what
  Agency settings and the sidebar show on a page without a workspace in its path, and
  the agency of a new workspace when the request names none. Loading a page of another
  workspace updates it (`POST /api/v1/workspaces/{id}/open`, from `proxy.ts`).
- **Changing workspace is a full page load** (the menu, creating one, the deleted
  workspace's page), so one loaded page only ever holds one workspace's data.

## Workspaces in the menu

A person in more than one agency sees their workspaces grouped under the agencies'
names: the agency of the page's workspace first, the others by name. With one agency the
menu shows no agency name. "New workspace" acts on that agency; "Agency settings" on the
agency of the workspace opened last. The grouping is `groupByAgency` in
`frontend/apps/web/src/components/shell/profile-menu.tsx`, from the `agency_id` and
`agency_name` that `GET /api/v1/workspaces/` returns.

## Routes

| Route | Who | What |
|---|---|---|
| `GET /api/v1/agencies/` | Anyone signed in | Their agencies, with their role in each |
| `GET /api/v1/agencies/{id}` | Anyone in it | The agency, its workspaces and its people |
| `PATCH /api/v1/agencies/{id}` | Admin | Rename |
| `PATCH /api/v1/agencies/{id}/members/{user_id}` | Admin | Role, workspaces, can approve |
| `DELETE /api/v1/agencies/{id}/members/{user_id}` | Admin | Remove the person |

| `POST /api/v1/agencies/{id}/invites` | Admin | Invite one or several emails |
| `POST /api/v1/agencies/{id}/invites/{invite_id}/resend` | Admin | New link, 7 more days |
| `DELETE /api/v1/agencies/{id}/invites/{invite_id}` | Admin | Cancel |
| `GET /api/v1/invites/{token}` | Anyone with the link | Which agency invites which email |
| `POST /api/v1/invites/{token}/accept`, `/decline` | Signed in with the invited email | Join, or end the invite |
| `POST /api/v1/invites/{token}/signup` | Anyone with the link | New account for the invited email, joined and signed in |
| `POST /api/v1/invites/{token}/signin` | Anyone with the link and the account's password | Signs in to the invited email's account and joins; also for a person with no workspace left, whom the ordinary sign-in refuses |

The agency's subscription and Agency settings › Billing: see [`billing.md`](./billing.md).

Deleting a workspace and its data has its own routes and rules: see
[`workspace-deletion.md`](./workspace-deletion.md).

An agency a person is not in answers 404, the same as one that does not exist.

## Assistant tools

`list_people` for anyone's assistant; `invite_people`, `update_person` and
`remove_person` (which also cancels an invite) for an Admin's assistant, each only
after the person says yes. They call the same rules as the screen. Guide:
`connexity://guides/people`.

## Slack

An agency Admin connects Slack so that Connexity can send alerts to its channels. Plan:
[`plans/2026-12-02-slack-connection.md`](../plans/2026-12-02-slack-connection.md). The
alerts themselves come with roadmap 105.185.

- **Per agency, more than one** (Decided by Dmytro, 2026-12-01). A `slack_connection`
  belongs to the agency: the Slack workspace's id and name, the bot token encrypted like
  provider keys, who connected it and when, and its state: `connected`,
  `needs_reconnecting` (with the reason) or `disconnected`.
- **Which workspaces may use it:** `slack_connection_workspace`, chosen by an Admin, one
  switch per workspace. A workspace created later is off. A workspace sees only the
  connections it was given, so one client never sees another's channel names. Deleting a
  workspace's data removes its rows.
- **Connecting** goes through Slack's OAuth. The state is a row in `slack_connect_state`
  (only its hash), tied to the Admin and the agency, used once, good for 10 minutes. Slack
  sends the browser to `GET /api/v1/slack/callback`, which lands on Agency settings ›
  Slack with `slack=connected`, `cancelled` or `failed`. The same Slack workspace
  connected again updates its connection and keeps its workspaces.
- **Disconnecting** revokes the token at Slack (it succeeds even when Slack does not
  answer), erases it, clears the workspaces and keeps the row, so what points at it stays.
  Alerts that use a disconnected Slack stay in place, shown as unable to deliver (Decided
  by Dmytro, 2026-12-02; built with 105.185).
- **Scopes:** `chat:write`, `chat:write.public` (public channels need no invite; Decided
  by Dmytro, 2026-12-02), `channels:read`, `groups:read`. Private channels appear only
  once Connexity is invited. No events, buttons or commands come from Slack, so an
  uninstalled app is noticed on its next use.
- **Slack's errors** become sentences (`app/services/slack.py`): a removed access or a
  missing permission marks the connection as needing reconnecting; an archived channel,
  a channel Connexity is not in, a rate limit (with Slack's wait) and no answer leave it
  as it is. Nothing calls Slack when Agency settings opens.
- **Nothing from a call** goes to Slack (Decided by Dmytro, 2026-12-01). The test message
  names who sent it and says it is a test.
- **Without `SLACK_CLIENT_ID` and `SLACK_CLIENT_SECRET`** Slack is shown nowhere: no
  section, the routes answer 404, the assistant tools say it is not set up.

| Route | Who | What |
|---|---|---|
| `GET /api/v1/agencies/{id}/slack` | Admin | The connections, each with every agency workspace on or off |
| `POST /api/v1/agencies/{id}/slack/connect` | Admin | Slack's page, with a new state; `connection_id` to reconnect |
| `GET /api/v1/slack/callback` | Slack, with the state | Stores the connection, back to Agency settings |
| `PUT /api/v1/agencies/{id}/slack/{connection}/workspaces/{workspace}` | Admin | Allow a workspace, or stop it |
| `GET /api/v1/agencies/{id}/slack/{connection}/channels` | Admin | Up to 1,000 channels, sorted, for the test |
| `POST /api/v1/agencies/{id}/slack/{connection}/test` | Admin | A test message to one channel |
| `DELETE /api/v1/agencies/{id}/slack/{connection}` | Admin | Revoke and disconnect |

Assistant tools: `list_destinations` (the connections the workspace may use, their
channels a page at a time, and the link for an Admin) and `send_test_message`, for
anyone in the workspace. The assistant cannot connect Slack or choose workspaces. Guide:
`connexity://guides/destinations`.

## The migration (0048)

Workspaces that shared a person became one agency, named from its oldest member's
email domain (an Admin can rename it). Everyone existing became an Admin who can
approve. A person who was in every workspace of their agency got "all workspaces";
anyone else kept exactly the workspaces they had. `workspace_member` was not changed,
so nobody's access changed that day, and the downgrade only removes the new tables.
