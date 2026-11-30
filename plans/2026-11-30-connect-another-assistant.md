# Connect another assistant at any time

- **Owner:** Dmytro
- **Slice:** Roadmap 102.572, "Connect another assistant at any time". From Dmytro's
  blind test, 2026-11-24.
- **Design:** `designs/30-connect-assistant.md`, and the export of 2026-11-30 that Dmytro
  accepted with this plan: `Connexity Assistant Connect.dc.html` (every state), with
  `Connexity Sign in`, `Connexity Work` and `Connexity Account`.
- **MCP:** no tool changes. "Nothing is person-only" (Dmytro, 2026-11-17) is the general
  rule; the narrower decision that an assistant does not manage the credential it runs on
  (Dmytro, 2026-11-13, `docs-internal/mcp-architecture.md`) still holds for creating a
  token. The guide the assistant reads about connecting (`guides/connect.md`) changes.
- **Builds on** pull request 282 (`plans/2026-11-30-request-names-workspace.md`): `/connect`
  has no workspace in its path, and its routes must not need one.

## Goal

A person can connect one more assistant whenever they want, from Work and from Account. A
person signed in to the web app approves an assistant with one press, without signing in
again.

Today:

- The setup prompt is only on the "Connect your assistant" task, which is gone once any
  of the person's assistants has connected. Account › Assistant access lists and revokes
  tokens but creates none. A second machine has no way in from the app.
- The sign-in and approval pages are on the backend's address (api.connexity.ai). The
  web app's session is on app.connexity.ai, so a signed-in person signs in again. Those
  pages also have no Google sign-in and no "Forgot password?".
- They are hard to read, and the logo on them looks like a plain orange square: the image
  (`backend/app/assets/connexity-logo.png`) barely shows its loops.

## Changes

**Approving an assistant moves to the web app.**

- `GET /oauth/authorize` on the backend checks the request as today (client, callback,
  PKCE, resource) and redirects to `/connect` on the web app with the same parameters. An
  invalid request is a 400 and redirects nowhere, as today.
- `/connect` reads the request from the backend, which checks it again:
  - **signed in:** the assistant's name, what it will be able to do, who the person is,
    Allow and Cancel, and "Not you? Switch account";
  - **not signed in:** sign in or create an account on the same page, with Google and
    "Forgot password?" as on the normal sign-in, then the approval;
  - **a request that is not valid:** a plain page that says to start again from the
    assistant.
- Allow gives the assistant its code and returns to its callback. Cancel returns
  `access_denied`. Both as today.
- "Switch account" signs out of the web app in this browser and shows sign-in for the
  same request.
- Signing in with Google comes back to the same request: the request travels in the
  signed state, like an agency invite does, and `/api/auth/set-cookie`, which always goes
  home today, follows a return address to `/connect` only. When Google fails:
  - the state is the browser's own (the person cancelled, Google refused, the account is
    inactive or reaches no workspace): back to the same request, with "Google sign-in
    didn't finish";
  - the state cannot be trusted: the normal sign-in page with that line, as today, and the
    request is lost. Nothing in an untrusted state is followed.
- Password reset does not come back; the person starts again from the assistant.
- The page cannot be framed by another site. The backend's pages send the headers for this
  today; the web app sends none, so `/connect` gets them (`X-Frame-Options: DENY` and
  `frame-ancestors 'none'`).
- The assistant's name drops a server name the client adds in brackets: "Claude Code
  (connexity)" shows as "Claude Code". One shared helper, which 102.573 can use.

**Backend routes.** Three under `/api/v1/assistant-connection`:

| Route | Who | Answers |
|---|---|---|
| `GET` | anyone | the assistant's name, or 400 for a request that is not valid |
| `POST /allow` | the signed-in person | the address to return to, with the code |
| `POST /cancel` | anyone | the address to return to, with `access_denied` |

Every route checks the whole request again. Deleted with `oauth_pages.py` and its logo
image: the backend's sign-in, sign-up, approval, cancel and switch pages and routes, the
session cookie it set on its own address, and the MCP server's proxies of those routes.
`/oauth/authorize`, `/oauth/register`, `/oauth/token` and the `.well-known` routes stay.

**Connecting from Work.** "Connect assistant" is always at the top of Work, next to who
is working. It opens the help panel of the onboarding task's "Show how". The onboarding
task and its panel stay as they are; for a person who has connected an assistant before,
the panel leaves out the numbered steps and the closing line, which are about setup.

- The panel reloads the page every five seconds whenever it is open. Today it is never
  open once an assistant has connected; it now does so only until one has.
- "Copy setup prompt" stays one click. Its token is "Claude Code", or "Claude Code 2",
  then 3, while the person has a working token of that name.

**The setup prompt works a second time on the same machine.** `claude mcp add` fails with
"MCP server connexity already exists in user config" (tried, in a throwaway config). The
prompt now says that, if Connexity is already there, Claude Code should replace it:
`claude mcp remove --scope user connexity`, then the add command again. It says plainly
that the entry is replaced, and that the earlier token keeps working until revoked.

**Connecting from Account › Assistant access.** "Create token" asks for a name, filled in
with "Claude Code", creates the token and copies the setup prompt. The prompt can be
copied again until the dialog closes; the token itself is never shown. The new token is
in the list at once and can be revoked.

- `POST /personal-access-tokens` takes an optional `name` (1 to 60 characters after
  trimming). Without one it is the next free "Claude Code". A name the person's working
  token already has is refused (409). The dialog is filled in with the next free name.
- With no MCP address configured there is nothing to connect to: the dialog says so, as
  Work's panel does.
- Records of who did what already show the token's name.

**Docs.** `docs-internal/mcp-architecture.md` (how a connection is approved, where tokens
are created), `docs-internal/work.md` and `docs-internal/decisions.md` (new decisions),
`docs-internal/deployment.md` (connecting an assistant with OAuth needs `SITE_URL` and the
web app), `mcp_server/README.md`, `designs/README.md` (the list of prompts), and
`docs/connect-your-assistant.md` with the MCP guide `guides/connect.md`: both say the
prompt is only on the onboarding task. They gain "Connect assistant", "Create token",
replacing an entry, and that a signed-in person only presses Allow.

## Decisions

Decided by Dmytro, 2026-11-30 (answers to this plan's questions):

1. **The approval page is in the web app** (chose "In the web app"). The backend's own
   pages are deleted.
2. **"Create token" asks for a name**, filled in with "Claude Code" (chose "Ask for a
   name").
3. **"Connect assistant" is always on Work**, also while assistants are working (chose
   "Always"). The roadmap row had it next to "No assistant working" only.
4. **Work's setup prompt numbers its tokens** (chose "Number them"): "Claude Code", then
   "Claude Code 2".
5. **Connections made with a sign-in are listed and revoked by 105.7**, Account: personal
   settings (chose "Leave it to 105.7").

From the roadmap row: the onboarding task stays as it is; the approval shows the person's
name and "Not you? Switch account"; design first.

Proposed:

6. The request travels in the address of `/connect`, not in a table. Nothing new is
   stored, and every step checks it again.
7. Password reset does not return to the request.
8. A name in brackets is dropped from the assistant's name on this page. 102.573 is about
   the assistant's name on Work.
9. "Switch account" signs out of the web app in this browser.
10. The setup prompt replaces an entry that is already there.
11. Two working tokens of one person cannot have the same name.

## Done when

Through the API (route tests):

- `/oauth/authorize` with a valid request redirects to the web app with every parameter;
  with an unknown client, a callback that is not registered or no PKCE it is a 400 and
  redirects nowhere.
- A signed-in person's Allow answers with the registered callback, a code, `state` and
  `iss`, and the code exchanges for a token that reaches their workspaces. Without a
  session it is refused, and so is a session from before a password reset.
- Allow and Cancel with a tampered callback are a 400.
- Cancel answers `access_denied` with `state` and `iss`.
- The three routes need no `X-Workspace-Id`, and an Admin whose agency has no workspace can
  Allow.
- Claude.ai, ChatGPT and Claude Code's loopback callback on a new port still connect.
- Google sign-in started from a request returns to `/connect` with it; a state that was
  changed, or comes from another browser, goes to the normal sign-in and follows nothing
  in it. Cancelled at Google, an inactive account and an account with no workspace go back
  to the same request with the error. The web app
  follows a return address only to its own `/connect`.
- A token is created with the name given and, with none, as "Claude Code", then "Claude
  Code 2"; a name already in use is a 409; a revoked token's name is free again; a blank or
  61-character name is a 422; the MCP calls made with it are recorded under its name.
- The setup prompt says how to replace an entry that already exists.
- The deleted routes answer 404, on the backend and through the MCP server.

On the built web app, one request: `/connect` answers with both framing headers.

Frontend lint, types and build pass. Pages for Dmytro to open:

- **Work:** "Connect assistant" is there with no assistant connected, none working and one
  working; it opens the help.
- **Account › Assistant access:** create a token named "Test laptop", paste the prompt
  into Claude Code on a machine that already has Connexity, see it in the list, revoke it.
- **Claude Code `/mcp` sign-in while signed in to the app:** one page, your name, Allow.
- **The same, signed out:** sign in with a password, with Google, and create an account;
  each ends on the approval.
- **Cancel,** and **Switch account.**
- **`/connect` with no request:** says to start again from the assistant.

## Out of scope

- Listing and revoking connections made with a sign-in (105.7, decision 5).
- Telling the person in the app that the new assistant has connected.
- Sharing the session between addresses, and any Cloud Run or DNS setting.
- The assistant's name on Work, and the rest of 102.573.
- Returning to the request after a password reset.

## Risks

- **Connecting with OAuth now needs the web app.** Locally and self-hosted, `/connect`
  must be running at `SITE_URL`. Setup prompts with a token do not need it.
- **Deploy order.** The web app must be deployed before the backend starts redirecting to
  `/connect`; in between, connecting with OAuth fails. Assistants already connected are
  not affected: refreshing a token is unchanged. A person in the middle of approving
  starts again.
- **A connection made with a sign-in cannot be ended in Connexity yet,** unlike a token,
  and making one becomes a single press. Until 105.7 the person removes the connector in
  their assistant, and the access lasts as long as that assistant keeps using it (30 days
  after the last use). Accepted by Dmytro with decision 5.
- **102.577** changes the same file of the MCP server (other lines). Whichever merges
  second takes the other's changes in.
- **A security-sensitive path changes.** Allow must stay a deliberate press by the
  signed-in person: it is a POST through a server action (same origin only), the page
  cannot be framed, and the callback is checked on every step. A reviewer should look
  hardest at the return address after Google and at `/allow`.
- **A web session now approves assistants.** Before, the person gave their password on the
  approval page itself, or had a session there. Someone at an unlocked, signed-in browser
  can connect an assistant; they can already create a token there today.

## Outcome

### Deviations from the plan

- **The onboarding panel changes too.** The plan kept it as it is. The accepted design gives
  each tab its own numbered steps (Claude Code: copy the prompt, paste it; Claude.ai or
  ChatGPT: copy the address, add it, sign in), so a step no longer tells Claude Code people
  to sign in. Built as designed.
- **"Reaches 6 workspaces" is gone from the token rows** in Account, as designed. The line
  above the list says what an assistant reaches.
- **Which panel "Connect assistant" opens** depends on whether the workspace has a connected
  assistant, as Work already reports it, not on the person.
- **The designed pages after Allow and Cancel are not built** ("Claude Code is connected"):
  the browser goes straight to the assistant's own page, as it does today.
- **The token list says two more things,** so the dialog needs no rules of its own: the next
  free name, and whether there is an MCP address.
- **Names are compared ignoring case,** as the design does.
- **An unused test is replaced, not kept:** `test_oauth.py` tested the deleted pages. Its
  checks of the pages themselves are gone with them; those of the flow now run on the new
  routes, with more.
- **Not taken from the export:** Settings' team section, the mascot, the first agency
  version and the whole-project canvas. They belong to other features.

### Check results

| What | How | Result |
|---|---|---|
| `/oauth/authorize` redirects with the whole request, and nowhere for one that is not valid (client, callback, PKCE, method, type) | `test_oauth.py` | Pass |
| Allow gives a code that becomes a token for the person's workspaces; Cancel answers `access_denied` | the same | Pass |
| Allow refuses: no session, a session from before a password reset, an assistant's own token, a changed callback | the same | Pass |
| An Admin with no workspace can Allow; no route needs `X-Workspace-Id` | the same | Pass |
| Claude Code's loopback on a new port, ChatGPT, Claude.ai | the same | Pass |
| The backend's old pages answer 404; the MCP server proxies none of them | the same, `mcp_server/tests/test_server.py` | Pass |
| Google returns to the request, also after a cancel, a failure, an inactive account and one with no workspace; a changed state, or one from another browser, is not followed | `test_google_auth.py` | Pass |
| Token names: given, numbered, taken in any case, free again after a revoke, 1 to 60 characters; the name is the assistant people see | `test_personal_access_tokens.py` | Pass |
| Frontend lint, types, build | `pnpm lint`, `pnpm turbo check-types`, `pnpm build` | Pass |
| Every gate | `make check`, on main after pull request 282 merged | Pass |

Play-through, on a local backend and the built web app with the test database, because it
crosses both:

| Request | Result |
|---|---|
| `/oauth/authorize` as Claude Code | 302 to `/connect`; a parameter that is not the request's is left out |
| `/connect` signed out | "Claude Code wants to connect to Connexity", "Sign in to continue."; no Allow |
| The same, signed in | Allow, "Switch account", the person's name and email; no sign-in form |
| `/connect` with no request, or with a changed callback | "This connection request no longer works"; no Allow |
| Headers on `/connect` | `X-Frame-Options: DENY`, `frame-ancestors 'none'` |
| `/api/auth/set-cookie` with a request | back to `/connect` with it; an address added to it is dropped |
| The same with another site as the request | home |
| `/account` with no tokens | "Create token", "No tokens yet."; no "Reaches" |

### Review (`/code-review`)

One finding fixed: pressing Back after Allow, when the assistant could not be reached, could
restore the page with its buttons disabled. One left: creating a token answers 409 both for
a name in use and for no MCP address; the dialog is not offered without an address.

### Not done

None.

### Pages for Dmytro to open

- **Work:** "Connect assistant" with no assistant connected (the onboarding panel), none
  working and one working (its own panel); both tabs.
- **Account › Assistant access:** create a token named "Test laptop", paste the prompt into
  Claude Code on a machine that already has Connexity, see it in the list, revoke it. A name
  in use and one over 60 characters.
- **Claude Code `/mcp` sign-in, signed in to the app:** one page, your name, Allow.
- **The same, signed out:** a password, Google, and a new account; each ends on the
  approval. A wrong password, and Google cancelled.
- **Cancel, Switch account,** and Back after Allow.
- **`/connect`** on its own: says to start again from the assistant.
- **At phone width, dark and light.**
