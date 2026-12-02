# Slack

Connexity will send alerts about your agents to Slack channels. An Admin of your agency
connects Slack once and chooses which client workspaces may use it.

## Connect Slack

1. Open **Agency settings › Slack** and choose **Connect Slack**. Only Admins see this.
2. Slack asks you to allow Connexity in your Slack workspace. Allow it.
3. Back in Connexity, switch on the workspaces that may send alerts to this Slack. A
   workspace you add later starts switched off.

You can connect more than one Slack workspace, for example your own and a client's. Each
client workspace sees only the Slacks it was given, so one client never sees another
client's channel names.

## Channels

Connexity can post to any public channel without being invited. To use a private
channel, invite Connexity to it in Slack first: type `/invite @Connexity` in the
channel. Until then the channel does not appear in Connexity.

## Send a test

From the menu next to a Slack, choose **Send a test**, pick a channel and send. The
message says it is a test from Connexity and who sent it. If it fails, Connexity says
why: the channel was archived, Connexity needs inviting, Slack asked us to wait, or Slack
did not respond.

Your assistant can do the same through MCP: list the Slacks and channels a workspace
may use (`list_destinations`) and send a test (`send_test_message`). It cannot connect
Slack or switch workspaces on; it gives you the link instead.

## Reconnect or disconnect

If Slack removes Connexity's access (for example, someone removes the app in Slack), the
Slack shows **Slack access was removed** with **Reconnect**. Reconnecting keeps the
workspaces that use it.

**Disconnect** removes Connexity's access to that Slack. Connexity stops sending to it;
messages already in Slack stay. Connecting it again later starts with every workspace
switched off.

## What is sent

Connexity never sends call content to Slack: no transcript text, caller names or phone
numbers.

## Permissions Connexity asks for

| Permission | Why |
|---|---|
| `chat:write` | Post messages, and update its own |
| `chat:write.public` | Post to public channels without an invite |
| `channels:read` | List public channels |
| `groups:read` | List the private channels it was invited to |
