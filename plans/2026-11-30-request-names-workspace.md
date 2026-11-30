# Every web request names its workspace

- **Owner:** Dmytro
- **Slice:** Roadmap 102.5715, "Each tab stays in the workspace in its path". It comes
  out of 102.571 (`plans/2026-11-29-link-opens-workspace.md`, Not done).
- **Design:** no UI change. The same screens show the right workspace's data.
- **MCP:** none needed. Every MCP tool already names its workspace; this does the same
  for the web.

## Goal

The data on a workspace page is always the data of the workspace in its path, in every
tab and on every device.

Today the backend keeps one open workspace per person (`user.company_id`) and answers
every web request from it. A page open on workspace A asks for "the work list", and gets
B's if the person has since opened B in another tab. The column is left from when a
person had exactly one company (2026-06-16); on 2026-11-12 it was given the meaning "the
workspace open now" instead of having requests name theirs.

## Changes

**Backend.**

- The web routes scoped to a workspace (everything on `CurrentCompany`) read it from a
  request header, `X-Workspace-Id`:
  - reachable by the person: the request runs in it;
  - unreachable, made up or not an id: 404 "Workspace not found", the same for each;
  - missing: 400, saying to name the workspace. Nothing falls back to a stored one.
- The 409 "No workspace is open" goes: with no workspace there is none to name.
- `user.company_id` only remembers the workspace the person opened last. It scopes no
  data. It is still read for:
  - where `/` and sign-in land;
  - which agency Agency settings shows;
  - the agency of a new workspace, when the request names none;
  - the session checks, which stay as they are (see Out of scope).
- `GET /workspaces/` renames `is_open` to `opened_last`, which is what it now means.
- The header is added in one place in the web app, so it is left out of the OpenAPI
  schema; otherwise every generated call would ask for it.

**Web: naming the workspace.**

- **Requests from the server:** `src/proxy.ts` puts the path's workspace on the page's
  request, and `serverFetch` passes it on. Server actions post to the page's own path,
  so they get it the same way.
- **Requests from the browser** (Work's poll, the Tests tab, an issue's Not counted):
  `clientFetch` reads it from the page's address. The client proxy already forwards
  headers.
- **Pages with no workspace in their path** (Agency settings, Account): the sidebar's
  Work count and Readiness name the workspace the sidebar links to, the one opened last.
- Loading a page still marks its workspace as the one opened last, as today.

**Web: one loaded page, one workspace.**

- The sidebar shows and links to the path's workspace, not the one opened last.
- Choosing a workspace in the menu, and creating one, loads the new workspace's Work as
  a full page load. Nothing loaded for the old workspace (the sidebar, Work's cached
  list) can stay on screen, and the back button loads the old one in full.
- The "Go to" link on the page for a deleted workspace does the same.
- The logo links to the sidebar's workspace's Work instead of `/`.
- "New workspace" creates it in the agency of the sidebar's workspace, named in the
  request. Today it goes to the agency of the workspace opened last, which another tab
  may have changed.
- `components/shell/open-workspace.tsx` is deleted, with its branch in the
  `[workspace]` layout. It reopened the path's workspace when another was open, which no
  longer matters.

**Docs.**

- `docs-internal/agency.md`: the header, what "opened last" means, and the 409 removed.
- `docs-internal/decisions.md`: an entry that replaces "switching in one tab switches
  the others" (2026-11-12).
- `frontend/CLAUDE.md`: workspace requests carry the header, which the two fetch
  functions add.
- `docs/traces/ingest.md` and `docs/traces/n8n.md`: their `curl` that creates an ingest
  token gains the header and says where to find the workspace's id (the page's address).
- Any local script that calls a workspace route with a session cookie gains the header
  (`scripts/benchmark_generation.py`, if the route it calls needs it).

## Decisions

1. **Every web request names its workspace, with no fallback to a stored one.** Decided,
   Dmytro 2026-11-30 ("why Connexity stores one 'open workspace' per person, in the
   database? Its stupid"; "yes, write the plan this way"). This replaces "switching in
   one tab switches the others" (2026-11-12).
2. **The stored value only remembers the workspace opened last**, for where to land and
   for Agency settings. Decided, with 1.

Proposed:

3. The name travels in a header, `X-Workspace-Id`. The alternative is the API path
   (`/workspaces/{id}/work`), which names it as well but changes every route and every
   generated call.
4. Agency settings shows the agency of the workspace opened last, as today (Dmytro, when
   asked, had no preference).
5. Switching workspace in the menu is a full page load.
6. The logo links to the tab's own workspace, and a new workspace goes to that
   workspace's agency.

## Done when

Through the API (route tests), for a person in workspaces A and B:

- With one cookie, a request naming A answers A's data and one naming B answers B's,
  whichever was opened last. Opening B changes nothing for a request naming A.
- A call, issue or agent of B, asked for while naming A, is 404.
- A workspace the person cannot reach, a made-up id and a value that is no id are 404,
  with the same body.
- A request without the header is 400.
- A write naming A lands in A while B was opened last (a move on Work, creating an ingest
  token).
- A test goes over every route on `CurrentCompany` and checks that it refuses a request
  without the header, so a new route cannot skip it.

Frontend lint, types and build pass. Pages for Dmytro to open, with A in one tab and B in
another:

- Work in both tabs, left for longer than two polls: each keeps its own list, and the
  sidebar's count stays its own;
- reload, then answer a question or move a task in A's tab after loading B: it happens
  in A;
- choosing B in A's menu lands on B's Work; the back button returns to A, with A's
  sidebar;
- a link into another workspace still opens it, and the 404 pages of 102.571 still show;
- Agency settings and Account open, and the logo returns to the sidebar's workspace.

## Out of scope

- The session's own checks: a session still ends when the person loses the workspace its
  cookie names or the one opened last, and the cookie still names a workspace.
- Renaming the column `user.company_id`. It would need a migration and changes sign-in
  code this slice does not touch.
- Naming the agency in Agency settings' path (decision 4).
- MCP and the ingest API: the first names its workspace already, the second gets it from
  its token.

## Risks

- **A request path that does not add the header fails with a 400** instead of showing
  another workspace's data. That is the intent, and it is why the test covers every route.
- **During the deploy,** a tab loaded before it sends no header, so its polls fail until
  it is reloaded. Backend and web deploy separately, so pages can fail between the two.
- **Anyone calling these routes by hand** with a session cookie must add the header. The
  public docs show one such call, updated here.
- **A large test diff.** Around 40 backend test files call the API with a session cookie;
  those that reach a workspace route must name one. No assertion is weakened. Two change
  because the behaviour does: `test_workspaces.py` checks that the old cookie follows the
  workspace opened last, and it and `test_workspace_deletion.py` check the 409.

## Outcome

### Deviations from the plan

- **The tests' shared client names the workspace.** Instead of changing about 40 test
  files, the client most tests use (`app/tests/utils/client.py`) adds the header the way
  the web app does: the workspace its session was opened in. It never reads the workspace
  opened last. `test_request_workspace.py` uses a plain client that names none.
- **Work's cached list and count are kept under their workspace.** The plan relied on the
  full page load alone. Review found one way past it: Agency settings can refresh its
  sidebar to the workspace opened last, and its Work link is then not a full load.
- **The 404 page's links to Work** are full page loads too.
- **With no workspace left,** a request naming the one that is gone answers 404; one that
  names none answers 400. Two tests that checked the 409 now check the 404.
- **The local script is untouched:** the route it calls is not a workspace route, and no
  longer exists.

### Check results

| What | How | Result |
|---|---|---|
| One cookie, A's data when naming A and B's when naming B, whichever was opened last | `test_request_workspace.py` | Pass |
| An agent of A while naming B is 404 | the same | Pass |
| Unreachable, made-up and no id are 404 with the same body | the same | Pass |
| A write naming A (an ingest token) lands in A with B opened last | the same | Pass |
| Every workspace route refuses a request that names none | the same, one case per route | Pass |
| All API route tests | `pytest app/tests/api` (775) | Pass |
| Every workspace page and the proxy are built | `pnpm build` | Pass |
| Every gate | `make check`, once, before the pull request | Pass |

The plan also names a move on Work and a call and an issue of another workspace. They run
through the same dependency as the cases above and have no test of their own here.

No play-through server: the route tests send the same requests through the API. The web
side is for Dmytro to test on screen.

### Review (`/code-review`)

One finding fixed: Work's cache key had no workspace (above). One left, already true
before this change: a link preloaded in one tab can change which workspace was opened
last. It no longer affects any data, only where `/` lands, and Next does not let the
proxy tell a preload apart.

### Not done

None.

### Pages for Dmytro to open

On the local app, as a person in workspaces A and B, with A in one tab and B in another:

- **Work in both tabs,** left for more than 20 seconds: each keeps its own list, and the
  sidebar's count and workspace name stay its own.
- **A write:** load B, then move a task or answer a question in A's tab. It happens in A.
- **The menu:** choosing B in A's tab lands on B's Work; the back button returns to A,
  with A's sidebar. "New workspace" lands on the new one, in the tab's own agency.
- **The logo** stays in the tab's workspace.
- **A link into the other workspace** opens it, and the 404 pages of 102.571 still show.
- **Agency settings and Account** open, with a sidebar whose links work.
- **An agent's Tests tab and an issue's Not counted list** load.
