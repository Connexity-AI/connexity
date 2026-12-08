"""The MCP contract: what each tool is for, in words a person reads.

The public page `/mcp-docs` is built from `GET /manifest`, which joins this registry
with what the running server really has (each tool's annotations and input schema). A
test fails when a tool has no entry here, an entry names no tool, or an input has no
description, so the page cannot fall behind the tools.

Every change to a tool (added, removed, renamed, new inputs or behaviour) updates its
entry here and describes every input (Dmytro, 2026-11-18, CLAUDE.md rule 10).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from mcp.types import ToolAnnotations

from connexity_mcp_server.guides import GUIDE_URI_PREFIX

Effect = Literal["reads", "writes", "reads_platform", "talks_to_agent", "sends"]


@dataclass(frozen=True)
class Group:
    key: str
    name: str
    purpose: str


GROUPS = (
    Group(
        "start",
        "Start and the task list",
        "Pick a workspace, see what is missing, and work the task list in order.",
    ),
    Group(
        "connect",
        "Connect",
        "Link the voice platform, then bring in agents and their calls.",
    ),
    Group(
        "calls_and_issues",
        "Calls and issues",
        "Read calls, see what went wrong, and close issues once they are fixed.",
    ),
    Group(
        "agents_and_spec",
        "Agents and the spec",
        "Write down what each agent must do, and ask you when it is unclear.",
    ),
    Group(
        "testing",
        "Testing",
        "Write scenarios and run them as simulated calls against your agent.",
    ),
    Group(
        "alerts",
        "Alerts",
        "Say which issue events reach which Slack channels, preview them, and mute an "
        "issue.",
    ),
    Group(
        "destinations",
        "Slack",
        "See the Slack channels this workspace may send to, and send a test. An Admin "
        "connects Slack on the web.",
    ),
    Group(
        "people",
        "People",
        "See who is in your agency and what each person reaches; invite, change and "
        "remove people when you are an Admin.",
    ),
    Group(
        "usage",
        "Usage",
        "See what was counted and what it comes to at list price. Nothing is billed.",
    ),
    Group(
        "feedback",
        "Feedback",
        "Tell the Connexity team about a bug in Connexity or something it cannot do.",
    ),
)


@dataclass(frozen=True)
class ToolEntry:
    group: str
    # One plain line for a person, not the assistant's instructions.
    line: str
    guide: str
    # The assistant calls it only after the person says yes (Dmytro, 2026-11-18).
    needs_yes: bool = False
    # The assistant calls it only when the person asks for it.
    only_when_asked: bool = False
    # What it does when its annotations cannot tell: both a simulated call and a Slack
    # message reach outside Connexity and are not idempotent. Only for tools that
    # reach outside (`openWorldHint`); a test checks it.
    effect: Effect | None = None


TOOLS: dict[str, ToolEntry] = {
    # Start and the task list
    "list_workspaces": ToolEntry(
        "start",
        "Lists the workspaces you can reach, one per client, with their score, "
        "their agency and your role in it.",
        "workspaces",
    ),
    "create_workspace": ToolEntry(
        "start",
        "Creates a workspace for a new client in your agency, if you are an Admin.",
        "workspaces",
    ),
    "get_readiness": ToolEntry(
        "start",
        "Shows each setup step, whether it is done, and what is next.",
        "readiness",
    ),
    "get_next_task": ToolEntry(
        "start",
        "Takes the single most important task, with its facts, rules and steps. What "
        "a scan finds is not a task until the scan is done.",
        "getting-started",
    ),
    "list_tasks": ToolEntry(
        "start",
        "Lists every task in order, with what waits on you and who is working on what.",
        "getting-started",
    ),
    "move_task": ToolEntry(
        "start",
        "Reorders To do when the person asks, or puts a task you hold back in To do.",
        "getting-started",
        # Reordering only when the person asks; putting back your own task is yours.
        only_when_asked=True,
    ),
    # Connect
    "connect_voice_platform": ToolEntry(
        "connect",
        "Links the workspace to your voice platform with your API key, and moves your "
        "assistant on to the next setup step.",
        "connect",
    ),
    "add_agents": ToolEntry(
        "connect",
        "Adds the client's agents, linked to their Retell agents, and moves your "
        "assistant on to the scan.",
        "connect",
    ),
    "scan_calls": ToolEntry(
        "connect",
        "Brings the added agents' last 30 days of calls in, and checks each one; Work "
        "shows your assistant on the scan while it runs; "
        "included for an agency with no subscription, up to a limit in observed "
        "minutes.",
        "calls",
    ),
    # Calls and issues
    "list_calls": ToolEntry(
        "calls_and_issues",
        "Lists calls, newest first, with their result and what the checks found, "
        "and with an issue its findings with their ids. A call where the agent said "
        "fewer than 10 words is not graded.",
        "calls",
    ),
    "read_calls": ToolEntry(
        "calls_and_issues",
        "Many calls in full at once, to analyse a period's calls or a test run's "
        "simulated calls: what was said and every tool call with its arguments and "
        "result.",
        "calls",
    ),
    "get_call": ToolEntry(
        "calls_and_issues",
        "One call in full: every turn and tool call in order, where the wait before "
        "each agent answer went, what was found (a slow response with its wait part "
        "by part; a broken spec rule with its probability, or an LLM's moment and "
        "reason), and whether it is graded. A simulated call shows its scenario and "
        "verdicts, each pointing at its turns.",
        "calls",
    ),
    "get_dashboard": ToolEntry(
        "calls_and_issues",
        "Where the workspace stands: score, failed calls, latency and every area.",
        "issues",
    ),
    "list_issues": ToolEntry(
        "calls_and_issues",
        "Lists issues, worst first, with how many calls each one touched.",
        "issues",
    ),
    "get_issue": ToolEntry(
        "calls_and_issues",
        "Everything about one issue: the check behind it, its size, versions and history, and whether it stopped since a version went live. A broken spec rule carries the rule's clarifications and how it was found. It counts what it does not count, and lists it on request.",
        "issues",
    ),
    "mark_issue_fixed": ToolEntry(
        "calls_and_issues",
        "Marks an issue fixed in a version; it reopens if it happens again.",
        "issues",
    ),
    "mark_false_positives": ToolEntry(
        "calls_and_issues",
        "Marks an issue's findings as false positives, many at once, so they count nowhere; the person approves unless a clarification covers them.",
        "issues",
    ),
    "undo_mark_false_positives": ToolEntry(
        "calls_and_issues",
        "Counts marked findings again, and brings back flags the model dismissed.",
        "issues",
    ),
    "archive_issue": ToolEntry(
        "calls_and_issues",
        "Hides an issue nobody will fix.",
        "issues",
        needs_yes=True,
    ),
    "unarchive_issue": ToolEntry(
        "calls_and_issues",
        "Brings an archived issue back.",
        "issues",
        needs_yes=True,
    ),
    "list_categories": ToolEntry(
        "calls_and_issues",
        "Lists the fixed categories every issue and spec rule belongs to.",
        "categories",
    ),
    # Agents and the spec
    "list_agents": ToolEntry(
        "agents_and_spec",
        "Lists the workspace's agents with calls, spec state, score and critical issues.",
        "spec",
    ),
    "get_agent": ToolEntry(
        "agents_and_spec",
        "One agent at a glance: version, calls, latency, score by day and open issues.",
        "spec",
    ),
    "get_spec": ToolEntry(
        "agents_and_spec",
        "The agent's spec: what it must do, as plain rules from its prompt, each with "
        "your clarifications, how it is checked on real calls (by the classifier, "
        "confirmed by an LLM, or by an LLM) and the call inputs it needs. Says when "
        "the agent's newest draft has moved on from the spec's prompt.",
        "spec",
    ),
    "write_spec": ToolEntry(
        "agents_and_spec",
        "Writes the agent's spec from its prompt as a new version, with how each rule "
        "is checked; earlier versions and your clarifications are kept. Checked against "
        "the prompt the voice platform holds now: the newest draft, or a version you "
        "name.",
        "spec",
    ),
    "mark_critical_rules": ToolEntry(
        "agents_and_spec",
        "Marks which rules stop a release when they fail.",
        "spec",
    ),
    "raise_clarifications": ToolEntry(
        "agents_and_spec",
        "Asks you where a rule's boundary lies, or about behaviour the prompt does not "
        "cover yet.",
        "spec",
    ),
    "list_clarifications": ToolEntry(
        "agents_and_spec",
        "Lists open, answered and parked questions, and the prompt gaps waiting for a "
        "prompt change.",
        "spec",
    ),
    "answer_clarifications": ToolEntry(
        "agents_and_spec",
        "Records your answers: a clarification on a rule, or what the prompt should "
        "say.",
        "spec",
        needs_yes=True,
    ),
    # Testing
    "write_scenarios": ToolEntry(
        "testing",
        "Writes scenarios: a caller, their goal and the rules each one tests.",
        "scenarios",
    ),
    "list_scenarios": ToolEntry(
        "testing", "Lists the agent's scenarios, their rules and sets.", "scenarios"
    ),
    "write_scenario_set": ToolEntry(
        "testing", "Groups scenarios into a named set to run together.", "scenarios"
    ),
    "run_scenarios": ToolEntry(
        "testing",
        "Runs scenarios as text calls against your agent, every tool faked, or "
        "stops a run.",
        "scenarios",
    ),
    "get_test_runs": ToolEntry(
        "testing",
        "A tested version's results, rule by rule, and each run's simulated calls.",
        "scenarios",
    ),
    # Alerts
    "list_alerts": ToolEntry(
        "alerts",
        "Lists your alerts in plain sentences, what each sent and why one cannot "
        "deliver, and the muted issues.",
        "alerts",
    ),
    "write_alert": ToolEntry(
        "alerts",
        "Creates or changes an alert, with a 30-day preview of what it would send. "
        "Narrowing, turning off and deleting need your yes.",
        "alerts",
        # It reads channel names from Slack, and it is not a simulated call.
        effect="writes",
    ),
    "mute_issue": ToolEntry(
        "alerts",
        "Mutes an issue for alerts for a day, a week or until unmuted, or unmutes it.",
        "alerts",
        needs_yes=True,
    ),
    # Slack
    "list_destinations": ToolEntry(
        "destinations",
        "Lists the Slack connections this workspace may send alerts to, and their "
        "channels. It cannot connect Slack: it gives the link where an Admin does.",
        "destinations",
        effect="reads_platform",
    ),
    "send_test_message": ToolEntry(
        "destinations",
        "Sends a message marked as a test to one Slack channel, or an alert's own "
        "message to its channels, naming you. No call content.",
        "destinations",
        only_when_asked=True,
        effect="sends",
    ),
    # Feedback
    "list_people": ToolEntry(
        "people",
        "Lists who is in your agency: their role, the workspaces they reach, whether "
        "they can approve, and the invites waiting.",
        "people",
    ),
    "prepare_workspace_deletion": ToolEntry(
        "people",
        "Says what deleting a workspace would remove and who can delete it. It "
        "deletes nothing: only a person deletes a workspace, on the web.",
        "people",
    ),
    "invite_people": ToolEntry(
        "people",
        "Invites people to your agency by email, if you are an Admin.",
        "people",
        needs_yes=True,
    ),
    "update_person": ToolEntry(
        "people",
        "Changes a person's role, workspaces or whether they can approve.",
        "people",
        needs_yes=True,
    ),
    "remove_person": ToolEntry(
        "people",
        "Removes a person from your agency, or cancels an invite.",
        "people",
        needs_yes=True,
    ),
    "get_usage": ToolEntry(
        "usage",
        "Shows a period's observed minutes and simulated caller messages, with their "
        "list-price cost per agent and per run, your agency's subscription, what it "
        "has left before Connexity pauses, and, for an Admin, usage per client "
        "workspace to bill from, the latest invoices and the auto top-up setting.",
        "usage",
    ),
    "send_feedback": ToolEntry(
        "feedback",
        "Reports a bug in Connexity, or something it cannot do, to the Connexity team.",
        "feedback",
    ),
}


def effect_of(
    annotations: ToolAnnotations | None, entry: ToolEntry | None = None
) -> Effect:
    """What a tool may do, read from its annotations so it cannot disagree with them:
    read only; reaches out (`openWorldHint`) to run the agent (not idempotent) or to
    read the platform; or writes inside Connexity. A tool that reaches outside may
    name what it does in its entry (`ToolEntry.effect`)."""
    if entry is not None and entry.effect is not None:
        if annotations is None or not annotations.openWorldHint:
            msg = "only a tool that reaches outside Connexity names its effect"
            raise ValueError(msg)
        return entry.effect
    if annotations is None:
        return "writes"
    if annotations.readOnlyHint:
        return "reads"
    if annotations.openWorldHint:
        return "reads_platform" if annotations.idempotentHint else "talks_to_agent"
    return "writes"


def guide_uri(name: str) -> str:
    return f"{GUIDE_URI_PREFIX}{name}"
