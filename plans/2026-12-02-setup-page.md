# A setup page for assistants

- **Owner:** Dmytro
- **Slice:** Roadmap 102.5748, "Setup page for assistants at connexity.ai/setup", part 1
  only: "App session (connexity repo)". Part 2, serving the page at `connexity.ai/setup`
  from the website, is a separate session in the web repo after this merges.
- **Design:** one change to the `/mcp-docs` screen: a link to the setup page next to the
  connect command. Built now, with its Claude Design prompt saved as
  `designs/34-setup-link.md` for the design to catch up (Decided, below).
- **MCP:** none needed. The page connects the existing MCP server and names no tool but
  the one call that checks the connection.

## Goal

An assistant asked to set up Connexity finds one page, written to it, that tells it
exactly how to connect Connexity's MCP server for the assistant it is, when to stop for
the person, how to check the connection works, and that from then on it follows what
the server tells it. Today an assistant has to piece this together from the README,
`docs/connect-your-assistant.md` and `/mcp-docs`, and the three say it differently.

## Changes

### `docs/setup.md`, written to the assistant

In the style of Cloudflare's agent setup prompt
(`developers.cloudflare.com/agent-setup/prompt.md`), in this order (Decided 2026-12-02):

1. **The first line** tells the agent to do the steps itself and stop where the person
   must act.
2. **Connect the Connexity MCP server** at `https://mcp.connexity.ai/mcp`, one section
   per assistant, with the exact command or setting:
   - **Claude Code:** `claude mcp add --transport http --scope user connexity
     https://mcp.connexity.ai/mcp`, then `/mcp`, choose `connexity`, authenticate (the
     same command as `/mcp-docs`).
   - **Claude (desktop and web):** Settings, Connectors, add a custom connector with the
     address; the person presses Allow.
   - **ChatGPT:** developer mode, a connector with the address and OAuth.
   - **Codex:** `codex mcp add connexity --url https://mcp.connexity.ai/mcp`, then
     `codex mcp login connexity`.
   - **Other assistants** that support a remote MCP server with OAuth: the address.
3. **The person signs in** when the browser opens. The agent never asks for or handles
   the password.
4. **Check the connection works:** call `list_workspaces`; it returns the workspaces the
   person can reach (or an empty list for a new account).
5. **From here, follow what the Connexity server tells you.** The page names no other
   tool and repeats nothing from the server's instructions or guides.
6. **The exact message to show the person when done.**
7. **Where the page is published,** so the agent can check it is genuine:
   `https://connexity.ai/setup` and `docs/setup.md` in `github.com/Connexity-AI/connexity`.
8. **At the bottom:** links to `docs.connexity.ai/llms.txt`, the first guides (connecting
   an assistant, the MCP page at `app.connexity.ai/mcp-docs`), and self-hosting as a
   link only.

Only Retell is named as a supported voice platform. Nothing in it is about how Connexity
was found.

### The README

Near the top: "Assistants: follow [connexity.ai/setup](https://connexity.ai/setup)." The
"Connect your assistant" section points to it; running it locally (self-hosting) moves
lower, after Docs.

### `/mcp-docs`

A link to `connexity.ai/setup` next to the Claude Code command, saying it has the steps
for every assistant. Built before the design, which catches up from `designs/34-setup-link.md` (Decided,
below; noted at the top of the pull request as an exception to rule 9's order).

### `docs/connect-your-assistant.md`

A line at the top: an assistant setting itself up follows `connexity.ai/setup`. The
rest stays for a person.

### `docs/README.md`

Lists `setup.md` first.

## Decisions

Decided by Dmytro, 2026-12-02 (the roadmap row): one setup page, written to the
assistant; its address is `connexity.ai/setup`; it only connects the MCP server, then
the server's instructions and guides take over; the README and `/mcp-docs` point an agent
to it (the homepage and the docs site in part 2); one file in `docs/` is the source,
copied onto the website.

Decided by Dmytro, 2026-12-02 (this plan's questions):

- **The `/mcp-docs` link is built now; the design catches up** ("Build now, design
  catches up"). The prompt is saved as `designs/34-setup-link.md`.
- **Cursor is left out for now** ("Leave Cursor out for now"): Connexity's sign-in
  accepts Claude's and ChatGPT's callbacks and any `localhost` callback (Claude Code,
  Codex), and Cursor may use a `cursor://` callback it would refuse. Cursor joins once
  checked, with any sign-in change as its own task.
- **Links point to `connexity.ai/setup` from this merge** ("connexity.ai/setup now"),
  though it answers only once part 2 ships.

Dmytro approved the plan with every point below on 2026-12-02 ("merged build").

Proposed by Claude:

- ChatGPT is on the page, as in `connect-your-assistant.md`, though the row lists
  "Claude Code, Claude desktop and web, Codex, Cursor and others".
- The check is `list_workspaces`, the first tool the server's own instructions name.
- The done message: "Connexity is connected. Ask me to set it up: I'll connect your
  voice platform, add your agents and check their recent calls."

## Done when

- `docs/setup.md` has the eight parts in order, every command matching the client's own
  current docs, and names no tool but `list_workspaces`.
- The README's first screen tells an assistant to follow `connexity.ai/setup`;
  self-hosting is lower.
- `/mcp-docs` shows the link next to the command (frontend lint, types and build pass).
- `connect-your-assistant.md` and `docs/README.md` link to the page.
- `make check` passes.
- For Dmytro on screen: `/mcp-docs` with the link, dark and light.

## Out of scope

- Serving the page at `connexity.ai/setup`, the homepage line, the docs site sync and
  `llms.txt`: part 2, in the web repo.
- The GitHub repository's description (Dmytro's, outside the repo).
- Cursor, and any change to Connexity's sign-in to accept its callback.

## Risks

- **Clients change their commands.** Each section names the client's own docs page, so a
  stale command is easy to check.
- **`connexity.ai/setup` does not answer until part 2 ships** (Decided to link it
  anyway). Part 2 follows this merge.

## Outcome

Built as planned: `docs/setup.md`, the README's line for assistants with running it
yourself moved after Docs, the line in `docs/connect-your-assistant.md` and
`docs/README.md`, and the link on `/mcp-docs` with its design prompt
(`designs/34-setup-link.md`, to run so the design catches up).

### Deviations from the plan

- **The `/mcp-docs` link shows only on the hosted product** (from the code review): a
  self-hosted Connexity has its own MCP address, and the setup page gives the hosted
  one.
- **The page asks for a new session** when the tools do not appear right after signing
  in, since some assistants load a new server's tools only then.
- **Rule 9's order is not kept for this one line:** the link is built before the design
  (Decided by Dmytro, 2026-12-02).

### Check results

No backend change. Frontend lint, types and build pass; the commands on the page match
the clients' own docs as of 2026-12-02 ([Claude Code](https://code.claude.com/docs/en/mcp),
[Codex](https://developers.openai.com/codex/mcp)).

`make check`, run once after the Outcome:

| Step | Result |
|---|---|
| Plan present and complete | ok |
| Start local database | ok |
| Backend lint and format | ok |
| Backend types (pyright) | ok |
| Backend tests and coverage | ok |
| MCP server tests | ok |
| Frontend lint | ok |
| Frontend types | ok |
| Generated client is fresh | ok |

For Dmytro to check on screen:

- `app.connexity.ai/mcp-docs` (after deploy), dark and light: under "Copy Claude Code
  command", "Steps for every assistant, written for it: connexity.ai/setup".
- The README on GitHub: the line for assistants sits right above the first paragraph.

### Not done

- `connexity.ai/setup` answers only once part 2 (the website) ships; the links point to
  it already (Decided).
- The page was not followed end to end by an assistant: it can be once part 2 serves it.
