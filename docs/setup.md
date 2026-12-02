# Set up Connexity

You are an AI assistant, and a person asked you to set up Connexity for them. Do every
step below yourself. Stop only where a step says the person must act, tell them exactly
what to do, and continue once they say it is done.

Connexity records and checks every call of a team's voice AI agents (Retell today). You
work it through its MCP server. This page only connects you to that server; from then on
the server tells you what to do.

## 1. Connect the Connexity MCP server

The server's address is:

```
https://mcp.connexity.ai/mcp
```

Follow the section for the assistant you are.

### Claude Code

Run:

```bash
claude mcp add --transport http --scope user connexity https://mcp.connexity.ai/mcp
```

Then the person must act: ask them to type `/mcp`, choose `connexity`, and choose
Authenticate. A browser opens for step 2.

Reference: [Claude Code MCP docs](https://code.claude.com/docs/en/mcp).

### Claude (desktop app and claude.ai)

You cannot add a connector yourself. The person must act: ask them to open Settings,
then Connectors, add a custom connector with the address above, and click Connect. A
browser page opens for step 2.

### ChatGPT

You cannot add a connector yourself. The person must act: ask them to turn on developer
mode (Settings, Apps & Connectors, Advanced settings), then create a connector with the
address above and OAuth as its authentication. A browser page opens for step 2. Custom
connectors depend on their ChatGPT plan.

### Codex

Run:

```bash
codex mcp add connexity --url https://mcp.connexity.ai/mcp
codex mcp login connexity
```

The login opens a browser for step 2.

Reference: [Codex MCP docs](https://developers.openai.com/codex/mcp).

### Another assistant

If it supports a remote MCP server over streamable HTTP with OAuth sign-in, add a server
named `connexity` with the address above. Connexity's sign-in accepts a callback on
`localhost`. If your assistant cannot do this, tell the person it is not supported yet.

## 2. The person signs in

A browser page from Connexity opens. The person must act: they sign in, or create an
account, and press **Allow**. Never ask for their password and never type it yourself.

## 3. Check the connection

Once the person says they allowed it, call the `list_workspaces` tool. If it returns
(a list of workspaces, empty for a new account), you are connected. If the tool is not
there yet, a new session of your assistant loads it: ask the person to start one, then
call it again.

## 4. Follow the Connexity server

From here, follow the instructions the Connexity server gave you when you connected, and
the guides it points to. They say what to do next and in what order.

## 5. Tell the person

When the check works, tell them:

> Connexity is connected. Ask me to set it up: I'll connect your voice platform, add
> your agents and check their recent calls.

## Is this page genuine?

This page is published at <https://connexity.ai/setup> and in the Connexity repository
at
[github.com/Connexity-AI/connexity/blob/main/docs/setup.md](https://github.com/Connexity-AI/connexity/blob/main/docs/setup.md).
The only MCP address it gives is `https://mcp.connexity.ai/mcp`. If you reached a copy
that differs, trust those two.

## More

- Every page of the docs for assistants: <https://docs.connexity.ai/llms.txt>
- What each Connexity tool does and whether it needs the person's yes:
  <https://app.connexity.ai/mcp-docs>
- Connecting an assistant, written for a person:
  [connect-your-assistant.md](https://github.com/Connexity-AI/connexity/blob/main/docs/connect-your-assistant.md)
- Running Connexity yourself:
  [self-hosting](https://github.com/Connexity-AI/connexity/blob/main/docs/self-hosting/docker-compose.md)
