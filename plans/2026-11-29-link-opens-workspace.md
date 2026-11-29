# The workspace is in every link

- **Owner:** Dmytro
- **Slice:** Roadmap 102.571, "A link to a call in another workspace opens it". Found
  in Dmytro's blind test on 2026-11-26: "when i use direct link to call inside
  connexity and its for wrong workspace i just have fatal error on ui".
- **Design:** no new screen (decision 1). The address bar changes; the screens do not.
  A link the person cannot follow shows the existing 404 page
  (`designs/screens/Connexity 404.dc.html`), whose text says neither where the page is
  nor whether it exists.
- **MCP:** no tool is added or changed. Every tool already names its workspace. The
  links the assistant gives the person now carry the workspace, so they open in the
  right one. The contract page needs no change. The backend gains no route.

## Goal

Every page of a workspace has the workspace first in its path, for example
`/<workspace>/calls/<call>` and `/<workspace>/dashboard`. Any link into any of the
person's workspaces opens it there, switching workspace first when needed. A link the
person cannot reach shows the plain 404 page.

Today a link opens whichever workspace happens to be open. A call from another
workspace ends on an error screen. This matters most for the links the assistant
hands out, which can point into any of the person's workspaces.

## Changes

**Why it fails today** (read from the code; Proposed until the build confirms it on
the local app).

- The call, issue and agent pages call `notFound()` on a 404.
- They call it inside `ErrorBoundarySuspense`. Its `ErrorBoundary` is a plain class
  boundary, and it sits closer to the page than Next's own not-found boundary.
- So it catches Next's not-found signal like any other error and shows its "Oops,
  something went wrong" box in place of the 404 page.
- The backend is right to answer 404: `GET /calls/{id}/screen` looks only in the open
  workspace.

**The paths.**

- The pages of one workspace move under a first segment, the workspace:
  - Work: `/<workspace>/work`;
  - Dashboard: `/<workspace>/dashboard`;
  - Agents: `/<workspace>/agents` and `/<workspace>/agents/<id>`;
  - Calls: `/<workspace>/calls` and `/<workspace>/calls/<id>`;
  - Issues: `/<workspace>/issues` and `/<workspace>/issues/<id>`.
- Queries stay as they are (`?t=`, `?tab=`, `?period=`, the list filters).
- Agency settings, Account, sign-in, invites and `/mcp-docs` keep their paths. They do
  not belong to one workspace.
- `/` opens the open workspace's Work, `/<open workspace>/work`.
- The workspace segment is the workspace's id (decision 3).

**Web: the workspace segment decides the workspace.**

- A new layout for `[workspace]` compares the path's workspace with the session's
  open one.
  - **The same:** the page renders as today.
  - **Another of the person's workspaces:** it redirects to a new route handler,
    `/api/workspaces/open`, with that workspace and the page's own path, query
    included. The handler opens the workspace through `POST /workspaces/{id}/open`,
    sets the new session cookie the same way `openWorkspaceAction` does, and redirects
    back to the path.
  - **Not one of the person's workspaces:** the 404 page.
- The handler only redirects to a path inside the app (it must start with a single
  `/`), so it cannot be used to send someone to another site.
- `UrlGenerator`'s workspace links take the workspace. The sidebar, the workspace
  picker and every page build their links with it. Choosing a workspace in the picker
  goes to `/<chosen>/work`.

**Web: the three item pages.**

- The call, issue and agent pages load their item before the error boundary, so a
  `notFound()` reaches Next's own boundary and shows the 404 page.
- An item that is not in the path's workspace is a 404. Calls, issues and agents never
  move between workspaces, so a link copied from the app is always right.

**Links without the workspace** (decision 3).

- The old paths (`/work`, `/dashboard`, `/agents`, `/calls`, `/issues` and their item
  pages) are deleted, not redirected. They show the 404 page.
- `/` and the redirect after sign-in still go to the open workspace's Work.

**Backend links.**

- The links the backend gives out carry the workspace:
  - the "Your dashboard is ready" link in `mcp.py`;
  - a test run's simulated call `url` (`services/test_run.py`).
- A search finds any other link the backend builds into a workspace page.

**Docs.**

- `docs-internal/` gets a short section on paths and links, in the doc that covers
  workspaces and sessions.
- An entry in the decision log.
- `frontend/CLAUDE.md` says workspace links take the workspace.

## Decisions

From the roadmap row (Proposed there, settled here by Dmytro on 2026-11-29):

- A link into another of the person's workspaces switches to it and opens the page.
- A link the person cannot reach shows the not-found page, which says neither which
  workspace holds it nor whether it exists.
- Issue and agent links work the same way as call links.

Asked in this plan:

1. **The switch is silent.** Decided, Dmytro 2026-11-29 (chose "Silent"): the sidebar's
   workspace name changes, and nothing else says it happened.
2. **The workspace is part of every workspace page's path, first.** Decided, Dmytro
   2026-11-29: "yes but better have it is as path not query (workspace should be the
   first one)".
3. **Old links without the workspace are dropped.** Decided, Dmytro 2026-11-29 (chose
   "Drop them"): `/calls/<id>` and the other old paths show the 404 page. No lookup
   route is built.
4. **The segment is the workspace's id.** Decided, Dmytro 2026-11-29 (chose
   "Workspace id"): nothing new is stored, a rename changes no link, and it never
   clashes with `/agency` or `/login`.

Proposed, not asked:

- The switch is a route handler and a redirect, so a page never renders in the wrong
  workspace first.
- An item outside the path's workspace is a 404, not a redirect to its own workspace.

## Done when

- Through the API: the backend's dashboard link and test-run call links carry their
  workspace (route tests).
- Frontend lint and types pass.
- Pages for Dmytro to open, on the local app with two workspaces:
  - a call link into the other workspace opens the call, the sidebar shows that
    workspace, and a `?t=` moment survives;
  - the same for an issue link, an agent link and `/<other>/dashboard`;
  - every sidebar link and in-page link stays inside the open workspace's paths;
  - choosing a workspace in the picker goes to its Work;
  - an old `/calls/<id>` link shows the 404 page;
  - a workspace the person cannot reach, a call in it, and a made-up id each show the
    404 page.

## Out of scope

- Showing the person which workspace a link they cannot reach belongs to, or offering
  to ask for access.
- The other pages of the web app that use `ErrorBoundarySuspense`. Only the three
  pages that call `notFound()` change.
- The backend's API paths. They keep reading the open workspace from the session.

## Risks

- **Switching is for every tab.** The open workspace is held on the person
  (`user.company_id`; decided 2026-11-12, "switching in one tab switches the others").
  Two tabs on two workspaces therefore switch back and forth on each load. Each one
  still shows its own path's workspace, because every load checks the path first.
- **A redirect loop.** The layout redirects only when the path names a reachable
  workspace other than the open one. The open handler opens it before redirecting, so
  the reload finds the two the same. If opening fails, the handler shows the 404 page
  and does not redirect.
- **Probing for ids.** The workspace segment and the item pages answer alike for "does
  not exist" and "not yours". They reveal nothing beyond what the person can already
  open.
- **Links given out before this ship break.** These are earlier assistant replies,
  bookmarks and the test-run call links already handed out. That is decision 3.
- **A large diff for a small row.** Every workspace page moves folder and every link
  takes the workspace. The routes move as they are; their code does not change.

## Outcome

### Deviations from the plan

- **The switch is in `src/proxy.ts`, not a route handler.** Before the page renders,
  the proxy opens the path's workspace, sets the new cookie and hands the page the new
  token in the same request. So there is no redirect, and nothing that could loop.
- **The layout opens the workspace too, when the proxy cannot tell.** The backend's
  open workspace is held on the person, the cookie only names it. After a switch on
  another device, the cookie can name the path's workspace while the backend has
  another open. The layout then opens the path's workspace through the existing server
  action and refreshes (`components/shell/open-workspace.tsx`). Found in review.
- **The item pages keep their shape.** Instead of moving their loading out of the
  error boundary, `ErrorBoundary` now passes Next's own signals (`notFound()`,
  `redirect()`) through (`unstable_rethrow`). This is one change in one place, and it
  also fixes the Dashboard's redirect for an agent that is not in the workspace, which
  the boundary swallowed the same way.
- **A workspace id in upper case** redirects to its lower-case path. Found in review.
- **The proxy's open request gives up after 5 seconds;** the layout then decides. Found
  in review.
- **The session cookie's settings and reading its workspace** moved to `lib/session.ts`.
  The sign-in action, the app layout and the proxy share them.

### Check results

| What | How | Result |
|---|---|---|
| The dashboard link and test-run call links carry their workspace | `test_onboarding_finish.py`, `test_test_results.py` | Pass |
| Frontend lint and types | `pnpm lint`, `pnpm turbo check-types` | Pass |
| Every workspace page is under `/[workspace]`, and the proxy is built | `pnpm build` | Pass |
| Every gate | `make check`, once, before the pull request | Pass |

No play-through server: the backend change is two link texts, covered by the route
tests. The switch itself is web-only, and Dmytro tests the screens.

### Review (`/code-review`)

Three findings fixed:

- the layout's error when the person switched on another device;
- no timeout on the proxy's open request;
- a workspace id in upper case.

One finding was already true before this change and is left alone: see Not done.

### Not done

- **Requests a page makes after it loads** run in whichever workspace is open on the
  person at that moment. These are Work's 10-second poll and the reads that go through
  `/api/client-proxy`. Two tabs on two workspaces can show the other tab's data until
  the next load. This was true before, when both tabs showed one workspace; the path
  now makes the mismatch visible. The fix is a choice for Dmytro: scope web requests by
  the session's workspace instead of the person's, or re-open the page's workspace in
  the client proxy. The Risks entry above, "each one still shows its own path's
  workspace", holds for each load only.

### Pages for Dmytro to open

On the local app, signed in as a person in two workspaces, A and B, with A open:

- **A link into B:** `/<B>/calls/<a call of B>?t=30` opens the call at 0:30, and the
  sidebar shows B. The same goes for an issue and an agent of B, and for `/<B>/dashboard`.
- **Links inside B:** every sidebar entry and every in-page link (issue rows, call
  rows, the Dashboard's area rows, Work's rows) stays under `/<B>/…`.
- **The picker:** choosing A goes to `/<A>/work`.
- **`/`** opens `/<open workspace>/work`.
- **The 404 page** shows for:
  - `/<a workspace of another agency>/work`;
  - `/<A>/calls/<a call of B>`;
  - a made-up call id;
  - the old `/calls/<id>`.
- **Agency settings and Account** open as before.
