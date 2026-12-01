# Connect an assistant to Connexity

Each person connects their own assistants. An assistant reaches the workspaces that
person can reach and acts on their behalf; everything it does is recorded as done by
their assistant. Use the MCP address of your Connexity, for example
`https://mcp.connexity.ai/mcp`.

## Claude Code

Claude Code connects with a personal access token, without a browser sign-in. It works
the same in the Claude Code app and in a terminal.

1. On Connexity's Work page, the person presses **Connect assistant**, then **Copy setup
   prompt**, and pastes it into Claude Code. **Create token** in Account › Assistant
   access gives the same prompt with a name of the person's choice.
2. Run the `claude mcp add … --header "Authorization: Bearer cxp_…"` command it contains.
   Never repeat the token in a reply or write it anywhere else. If it answers that
   connexity already exists, replace that connection: run
   `claude mcp remove --scope user connexity`, then the command again.
3. The person starts a new Claude Code session, where Connexity's tools load.

The token acts as that person in every workspace they can reach, and works until they
revoke it in Account › Assistant access. Each copy creates a new token; earlier ones keep
working until revoked.

If a token cannot be used, the sign-in route still works from a terminal: run
`claude mcp add --transport http --scope user connexity <MCP address>`, then `/mcp`,
choose `connexity` and authenticate in the browser that opens.

## Claude.ai

In Settings, then Connectors, add a custom connector with the MCP address, click
Connect and press **Allow** on the page that opens. If the person is not signed in to
Connexity in that browser, the page asks them to sign in or create an account first.

## ChatGPT

Custom connectors need ChatGPT's developer mode, which depends on your ChatGPT plan.

1. In ChatGPT, open Settings, then Apps & Connectors, then Advanced settings, and turn on
   developer mode.
2. Create a connector: give it a name, paste the MCP address, and choose OAuth.
3. Press **Allow** on the page that opens, after signing in to Connexity if not signed in
   already.
4. In a chat, turn on the connector and ask it to list your Connexity workspaces.

## After connecting

Call `list_workspaces`, then `get_readiness` for the workspace you work in. Readiness's
first step, "Assistant connected", ticks on your first call and shows your assistant's
name ("Claude Code" for a personal access token).

## Voice platforms

Once you are connected, connect the workspace's voice platform with
`connect_voice_platform`:

1. Ask the person for the API key. In Retell it is in the dashboard, under API Keys.
   Suggest they create a key just for Connexity.
2. Call `connect_voice_platform` with the `workspace_id`, `platform` ("retell") and the
   key. Do not repeat the key in your reply.
3. Connexity checks the key with the platform and stores it encrypted. It only reads
   from the platform; it never changes agents there.

Connecting again replaces the key. Vapi and ElevenLabs connect the same way.

## Choosing agents

Once Retell is connected, add the agents this workspace should watch with `add_agents`.
Connexity does not list Retell's agents for you; use your own access to Retell.

1. Look at the Retell account's agents and their recent calls.
2. One Retell account often holds several clients' agents. Recommend the ones that
   belong to this client and take real calls; leave out tests, drafts and agents with no
   recent calls.
3. Ask the person to confirm the list.
4. Call `add_agents` with their Retell agent ids. Each needs to be in the Retell account
   connected to this workspace.
5. Call `list_agents` to check, and `get_readiness`.

Only added agents are synced. An agent cannot be removed from a workspace yet, so ask
before adding.

## How calls arrive

Connexity pulls new calls of every added agent from Retell every minute, so each call
appears within about a minute of ending. Nothing needs setting in Retell. Only added
agents' calls are stored. Calls from before the agents were added come in with the first
scan: call `scan_calls` until it says finished (see `connexity://guides/readiness`).

**The webhook is optional.** Retell allows one webhook per agent, and customers often use
it for their own automation. Only where an added agent's webhook is empty, you may set it
to the address `add_agents` gives; calls then arrive seconds after they end. Never
replace a webhook that is already set.
