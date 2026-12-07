"""A spec rule as every check reads it: its text with the person's clarifications in
force, its check type, and only the call inputs it names (plans
`plans/2026-11-26-clarification-on-rule.md`, `plans/2026-11-26-rule-data-and-check.md`).

The judge of simulated calls reads rules this way now; the spec check (roadmap 105.15)
reads them the same way, and keys any stored model answer on ``fingerprint``, so a new
clarification, check type or input name makes an earlier answer stale. A check is
given only the inputs its rule names: the classifier step the short ones, the LLM step
all of them.
"""

import hashlib
import json
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from app.crud.clarification import chosen_sentence, clarifications_in_force
from app.crud.spec import KnownInput, known_inputs
from app.models.enums import SpecCheckType
from app.models.spec import SpecRule

NOT_SET = "not set"
# The inputs a rule may name: those the agent's calls carried in this many days. One
# whose longest value is over LONG_INPUT_CHARS is long and goes only to the LLM step
# (Decided, Dmytro 2026-11-26: "Measured, over 200 chars").
INPUT_DAYS = 30
LONG_INPUT_CHARS = 200


def long_inputs(
    *, session: Session, agent_id: uuid.UUID
) -> tuple[dict[str, KnownInput], set[str]]:
    """The agent's known inputs by name, and the names of the long ones."""
    known = {
        k.name: k
        for k in known_inputs(
            session=session,
            agent_id=agent_id,
            since=datetime.now(UTC) - timedelta(days=INPUT_DAYS),
        )
    }
    return known, {k.name for k in known.values() if k.longest > LONG_INPUT_CHARS}


# Retell's own call variables: Retell fills them in on every call, and calls do not carry
# them as inputs (https://docs.retellai.com/build/dynamic-variables, read 2026-12-07).
# Contact fields (first_name and the like) are left out of this list: a caller may pass
# them itself.
RETELL_CALL_VARIABLES = frozenset(
    {
        "current_agent_state",
        "previous_agent_state",
        "current_node",
        "previous_node",
        "system_timezone",
        "current_time",
        "current_time_ms",
        "current_hour",
        "current_calendar",
        "session_type",
        "session_duration",
        "session_duration_ms",
        "call_id",
        "call_type",
        "direction",
        "user_number",
        "agent_number",
        "chat_id",
        "call_summary",
        "call_successful",
        "user_sentiment",
        "disconnection_reason",
        "call_status",
        "chat_summary",
        "chat_successful",
        "chat_status",
    }
)
# The same variables in another time zone, such as current_time_Australia/Sydney.
_RETELL_ZONED = ("current_time_", "current_hour_", "current_calendar_")
_PLACEHOLDER = re.compile(r"\{\{\s*([^{}\s]+)\s*\}\}")


def _is_retell_variable(name: str) -> bool:
    return name in RETELL_CALL_VARIABLES or name.startswith(_RETELL_ZONED)


def prompt_inputs(prompt: object) -> tuple[dict[str, KnownInput], set[str]]:
    """The inputs a Retell prompt or flow names, by name, and the names of the long
    ones: its ``{{placeholders}}`` and its default dynamic variables, without Retell's
    own call variables. For an agent with no calls (102.5747). Long means a default
    value over ``LONG_INPUT_CHARS``; ``calls`` is 0."""
    longest: dict[str, int] = {}

    def walk(node: object) -> None:
        if isinstance(node, str):
            for name in _PLACEHOLDER.findall(node):
                longest.setdefault(name, 0)
        elif isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            for key, value in node.items():
                if key == "default_dynamic_variables" and isinstance(value, dict):
                    for name, default in value.items():
                        if isinstance(name, str) and name:
                            size = len(default) if isinstance(default, str) else 0
                            longest[name] = max(longest.get(name, 0), size)
                else:
                    walk(value)

    walk(prompt)
    known = {
        name: KnownInput(name, 0, size)
        for name, size in sorted(longest.items())
        if not _is_retell_variable(name)
    }
    return known, {k.name for k in known.values() if k.longest > LONG_INPUT_CHARS}


@dataclass(frozen=True)
class Clarified:
    id: uuid.UUID
    sentence: str


@dataclass(frozen=True)
class RuleWithClarifications:
    key: str
    text: str
    clarifications: tuple[Clarified, ...] = ()
    check: SpecCheckType = SpecCheckType.CLASSIFIER
    inputs: tuple[str, ...] = ()
    # Of ``inputs``, those long enough to go only to the LLM step.
    long_inputs: frozenset[str] = frozenset()

    @property
    def fingerprint(self) -> str:
        """Changes when the rule's text, a clarification in force, its check type, the
        names of its inputs, or which of them are long change."""
        payload = json.dumps(
            [
                self.text,
                [c.sentence for c in self.clarifications],
                self.check.value,
                list(self.inputs),
                sorted(self.long_inputs),
            ],
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode()).hexdigest()

    def given(
        self, values: Mapping[str, object] | None, *, llm: bool
    ) -> dict[str, str]:
        """The values of this rule's inputs on one call, and nothing else: for the
        classifier step (``llm`` false) only the short ones, for the LLM step all. An
        input the call lacks is "not set"."""
        values = values or {}
        return {
            name: str(values[name]) if values.get(name) is not None else NOT_SET
            for name in self.inputs
            if llm or name not in self.long_inputs
        }

    @property
    def clarification_ids(self) -> list[str]:
        return [str(c.id) for c in self.clarifications]


def rules_with_clarifications(
    *,
    session: Session,
    agent_id: uuid.UUID,
    rules: Sequence[SpecRule],
    at: datetime | None = None,
    long: set[str] | None = None,
) -> dict[str, RuleWithClarifications]:
    """``rules`` by key, each with the clarifications in force at ``at`` (now when not
    given), oldest first. ``long``: the agent's long input names, measured on its calls
    when not given."""
    in_force = clarifications_in_force(session=session, agent_id=agent_id, at=at)
    if long is None:
        _, long = long_inputs(session=session, agent_id=agent_id)
    return {
        rule.key: RuleWithClarifications(
            key=rule.key,
            text=rule.text,
            clarifications=tuple(
                Clarified(id=c.id, sentence=chosen_sentence(c))
                for c in in_force.get(rule.key, [])
            ),
            check=rule.check,
            inputs=tuple(rule.inputs),
            long_inputs=frozenset(i for i in rule.inputs if i in long),
        )
        for rule in rules
    }
