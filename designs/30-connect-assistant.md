# Prompt for Claude Design: connect an assistant at any time

Paste everything below the line into the existing Connexity project in Claude Design. It
redesigns the "connect" screen of `Connexity Sign in`, and adds one control to `Connexity
Work` and one to `Connexity Account`, for roadmap 102.572, "Connect another assistant at
any time". Plan: `plans/2026-11-30-connect-another-assistant.md`. Its "connect" screen
replaces Screen 3 of `designs/13-sign-in-and-workspaces.md`.

---

Design three things in dark and light, with the Connexity Design System as it is.

## Context

Connexity is where a team checks on its conversational AI agents. A person connects their
own AI assistant (Claude Code, Claude.ai, ChatGPT) to Connexity, and the assistant does
the work. One person may connect several, for example Claude Code on two machines.

There are two ways to connect:

- **Claude Code with a setup prompt:** the person copies a prompt from Connexity and
  pastes it into Claude Code. The prompt carries a token. The token is never shown.
- **Any assistant with a sign-in:** the assistant opens a Connexity page in the browser,
  and the person approves it there.

## 1. The page an assistant opens (`Connexity Sign in`, "connect")

This page is now part of the web app. A person who uses Connexity is usually already
signed in, and only has to say yes. People arrive from another app and did not expect
this page, so it must answer at a glance: who is asking, what they get, who I am here.

What is wrong with today's version (Dmytro: "its ugly"): a narrow, left-aligned column on
a wide empty page; a large heading that repeats "Claude Code (connexity)"; a long
paragraph; a low-contrast line with the account; a plain orange square in place of the
logo. Use the real logo. The name is just "Claude Code".

**Signed in.** It says:

- **Claude Code** wants to connect to Connexity;
- what that means: it will see and work in the workspaces you can reach, on your behalf,
  and everything it does is recorded as done by your assistant;
- who the person is: Alex Morgan, alex@example.com;
- **Allow** and **Cancel**;
- "Not you? **Switch account**".

**Not signed in.** The same page asks the person to sign in first, with who is asking
still in view, and they can press Cancel. It has what `Connexity Sign in` has: Continue
with Google, email and password, Forgot password?, and a way to "Create an account" (Name, Work email,
Password). Once signed in, the page shows the approval above.

**A request that no longer works.** "This connection request no longer works" and "Start
again from your assistant." Nothing to press.

Show also:

- the approval while it is being sent, and when it could not be: "That did not go through.
  Try again.";
- signing in: "That email and password don't match." (also for an account that is inactive
  or reaches no workspace), and "Google sign-in didn't finish. Try again or use your
  email.";
- creating an account, with who is asking still in view: "An account already uses this
  email. Sign in instead.", "Use at least 8 characters.", "Enter a valid email address.";
- a deployment with neither Google nor Forgot password?;
- a long assistant name, and a person with no name, only an email;
- phone width.

## 2. Work: "Connect assistant" (`Connexity Work`)

Add **Connect assistant** at the top of the page, with the line that says who is working.
It is always there. "Updated 2 min ago" and the refresh button stay on that page bar. It is
not what the page is about and must not compete with the task list. The onboarding task
"Connect your AI assistant" keeps its "Show how".

Show it with each text of that line: "No assistant connected", "No assistant working", "2
sessions working", "1 session working, 1 quiet", "2 quiet".

It opens the side panel that "Show how" opens today, with its two tabs, "Claude Code" and
"Claude.ai or ChatGPT". The words in the panel differ:

- **A person with no assistant connected:** as today, unchanged.
- **A person who has connected one before:** the same two tabs, without the numbered steps
  and the closing line, which are about setup. Under Claude Code: "Already connected on that machine? The prompt replaces that connection."
- **No MCP address on the deployment:** "The MCP address is not configured on this
  deployment, so there is no way to connect an assistant yet."

## 3. Account › Assistant access: "Create token" (`Connexity Account`)

Today this section lists the person's tokens with Revoke. Add **Create token**. It asks for
one thing, then hands over the setup prompt:

- the title "Create token"; a Name, filled in with "Claude Code" (or "Claude Code 2" when
  that is taken), and a hint: "So you can tell your tokens apart, for example Claude Code,
  work laptop"; **Create and copy setup prompt** and **Cancel**;
- then: "Copied. Paste it into Claude Code, in the app or the terminal.", with **Copy
  again** and **Done**.

States: an empty name cannot be created; "Use 60 characters or fewer."; "You already have
a token with this name."; "Could not create the token. Try again."; "Could not copy. Try
again."; no MCP address on the deployment (the same sentence as on Work). Show the section
with no tokens, which needs a line of its own, with one, and with three that have
different names.

## Avoid

- Showing the token itself anywhere.
- Small lines under a token such as "created by you, last used 2 days ago".
