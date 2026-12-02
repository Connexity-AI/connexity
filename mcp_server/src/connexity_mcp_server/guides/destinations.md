# Where alerts are sent: Slack

Connexity will send alerts about a workspace's agents to Slack channels. Slack is the
only kind of destination for now.

## Who sets it up

An agency Admin connects Slack on the web, in Agency settings › Slack, and chooses
which of the agency's workspaces may use each Slack. An agency may connect more than one
Slack. You cannot connect Slack or switch a workspace on: hand the person the
`connect_url`, or, when they are not an Admin, name the Admins to ask.

A workspace sees only the Slack connections it was given. One client never sees the
channel names of another.

## Reading

`list_destinations` answers the Slack connections this workspace may use, each with its
state:

- `connected`: Connexity can post there.
- `needs_reconnecting`: Slack refused Connexity (access removed, the app uninstalled, or
  a permission missing). `state_reason` says which. An Admin reconnects it at the
  `connect_url`; until then nothing is delivered there.

With a `connection_id`, it answers that Slack's channels, one page at a time, sorted by
name; pass `next_cursor` as `cursor` for the next page. Public channels need no invite.
A private channel appears only after someone invites Connexity to it in Slack
(`/invite @Connexity` in the channel).

## A test

`send_test_message` posts one short message to a channel, saying it is a test from
Connexity and naming your person. Send it only when the person asks. If it fails, the
error says why in a sentence for the person: the channel was archived, Connexity needs
inviting, Slack asked to wait, or Slack did not respond.

## What is never sent

No call content leaves Connexity: no transcript text, caller names or phone numbers.
