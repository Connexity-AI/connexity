from enum import StrEnum


class TestCaseStatus(StrEnum):
    DRAFT = "draft"
    ACTIVE = "active"
    ARCHIVED = "archived"


class RunStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class RunScope(StrEnum):
    """What a run of scenarios covers."""

    SET = "set"
    PICK = "pick"
    ALL = "all"


class RuleOutcome(StrEnum):
    """A spec rule's verdict in one simulated call."""

    PASSED = "passed"
    FAILED = "failed"
    # The conversation never reached what the rule is about. Not counted.
    DID_NOT_COME_UP = "did_not_come_up"


class VerdictMark(StrEnum):
    """Why a rule verdict is not evidence. A marked verdict counts in no column."""

    # A tool the scenario did not fake had answered with the default fake by the turns
    # the verdict rests on.
    DEFAULT_FAKE = "default_fake"


class VersionVerdict(StrEnum):
    """What a version's latest full run of scenarios says about it (Dmytro,
    2026-11-19)."""

    FAILED = "failed"
    VERIFIED = "verified"
    PARTIAL = "partial"
    NOT_VERIFIED = "not_verified"


class AgentMode(StrEnum):
    ENDPOINT = "endpoint"
    PLATFORM = "platform"


class FirstTurn(StrEnum):
    AGENT = "agent"
    USER = "user"


class SimulatorMode(StrEnum):
    LLM = "llm"
    SCRIPTED = "scripted"


class TurnRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"
    TOOL = "tool"


class Platform(StrEnum):
    RETELL = "retell"
    VAPI = "vapi"
    ELEVENLABS = "elevenlabs"
    WEBHOOK = "webhook"


class RunMode(StrEnum):
    TEXT = "text"
    VOICE = "voice"


class TextRuntimeKind(StrEnum):
    RETELL = "retell"


class IntegrationProvider(StrEnum):
    RETELL = "retell"
    VAPI = "vapi"
    ELEVENLABS = "elevenlabs"
    N8N = "n8n"


class CallLabel(StrEnum):
    GOOD = "good"
    BAD = "bad"


class TraceSource(StrEnum):
    PRODUCTION = "production"
    TEST_CALL = "test_call"
    SIMULATION = "simulation"


class UsageMeter(StrEnum):
    """What Connexity counts towards a workspace's usage."""

    OBSERVED_MINUTES = "observed_minutes"
    SIMULATED_CALLER_MESSAGES = "simulated_caller_messages"
    VOICE_SIMULATION_MINUTES = "voice_simulation_minutes"


class CallChannel(StrEnum):
    PHONE = "phone"
    WEB = "web"
    TEXT = "text"


class CallDirection(StrEnum):
    INBOUND = "inbound"
    OUTBOUND = "outbound"


class CallEndReason(StrEnum):
    CALLER_HANGUP = "caller_hangup"
    AGENT_HANGUP = "agent_hangup"
    TRANSFER = "transfer"
    VOICEMAIL = "voicemail"
    NO_ANSWER = "no_answer"
    ERROR = "error"
    LIMIT = "limit"
    UNKNOWN = "unknown"


class ExecutionStatus(StrEnum):
    OK = "ok"
    ERROR = "error"
    RUNNING = "running"
    CANCELED = "canceled"
    UNKNOWN = "unknown"


class ExecutionMatch(StrEnum):
    # The execution's trigger carried this call's id, the tool's name and its arguments.
    EXACT = "exact"
    # No call id in the trigger: matched on arguments and start time only.
    GUESS = "guess"


class CallEventType(StrEnum):
    UTTERANCE = "utterance"
    TOOL_CALL = "tool_call"
    MARKER = "marker"


class Speaker(StrEnum):
    AGENT = "agent"
    CALLER = "caller"
    # Neither the agent nor the caller, e.g. the person a call was transferred to.
    OTHER = "other"


class ToolCallStatus(StrEnum):
    OK = "ok"
    ERROR = "error"
    TIMEOUT = "timeout"
    NO_RESULT = "no_result"


class LatencyPartKind(StrEnum):
    """Where part of the wait before an agent answer went (105.07)."""

    SPEECH_TO_TEXT = "speech_to_text"
    MODEL = "model"
    TOOL = "tool"
    # The agent talking inside the wait, e.g. "let me check" while a tool runs.
    AGENT_SPEECH = "agent_speech"
    # Text to the agent's first sound.
    VOICE = "voice"
    # Time no other part accounts for.
    UNEXPLAINED = "unexplained"


class TraceCapability(StrEnum):
    TOOL_CALLS = "tool_calls"
    TOOL_RESULTS = "tool_results"
    TIMING = "timing"
    INPUTS = "inputs"
    COMPONENTS = "components"
    RECORDING = "recording"
    OUTPUTS = "outputs"
    # At least one agent answer says where its wait went (105.07).
    LATENCY_PARTS = "latency_parts"


class CategoryKind(StrEnum):
    # How the agent behaves: what its spec describes.
    BEHAVIOUR = "behaviour"
    # Problems any agent can have, whatever its spec says.
    TECHNICAL = "technical"


class CheckKind(StrEnum):
    # Code over the trace, no model.
    CODE_BASED = "code_based"
    CLASSIFIER = "classifier"
    JUDGE = "judge"


class CheckMode(StrEnum):
    """What a check does for one agent. Ordered from loosest to strictest."""

    OFF = "off"
    FLAGS = "flags"
    FAILS = "fails"


class FindingEffect(StrEnum):
    FLAGS = "flags"
    FAILS = "fails"


class DecisionKind(StrEnum):
    CHECK_SETTING = "check_setting"
    ISSUE_STATE = "issue_state"
    CLARIFICATION_ANSWERED = "clarification_answered"
    CLARIFICATION_PARKED = "clarification_parked"
    CLARIFICATION_REOPENED = "clarification_reopened"
    # A spec written from a prompt that covers an answered prompt gap closed it.
    PROMPT_GAP_CLOSED = "prompt_gap_closed"
    # Findings of an issue marked as false positives, the mark undone, or a flag the
    # LLM step dismissed brought back (105.17). The subject is the issue's id.
    FINDINGS_COUNTED = "findings_counted"
    # An issue muted or unmuted for alerts. The subject is the issue's id.
    ISSUE_MUTED = "issue_muted"
    # An alert created, changed, turned off or on, or deleted. The subject is the
    # alert's id; the record has no agent.
    ALERT = "alert"


class CheckOutcome(StrEnum):
    """What one check did on one call."""

    RAN = "ran"
    # The call lacks something the check needs. Not a pass.
    SKIPPED = "skipped"
    BROKE = "broke"
    # The check was switched off for the agent when the call started.
    OFF = "off"
    # A model check waiting for its model's answer (or for tomorrow's budget).
    PENDING = "pending"


class ModelAnswerStatus(StrEnum):
    OK = "ok"
    # The model call failed; tried again until it has failed MODEL_CHECK_MAX_ATTEMPTS
    # times, then the check is recorded as broke on that call.
    FAILED = "failed"


class IssueState(StrEnum):
    OPEN = "open"
    RESOLVED = "resolved"
    # Found again on a call that started after it was resolved.
    REOPENED = "reopened"
    # Real, and nobody will fix it: it stops counting. A person decides, with a reason.
    ARCHIVED = "archived"


class CallCheckStatus(StrEnum):
    FAILED = "failed"
    DEGRADED = "degraded"
    CLEAN = "clean"
    # Checked and nothing found, but the agent spoke too few words to grade the call
    # (`app/services/grading.py`): it does not count in the score.
    NOT_GRADED = "not_graded"
    # No check ran on the call: never checked, or every check was skipped, broke or off.
    UNCHECKED = "unchecked"


class SpecOrigin(StrEnum):
    # Written by the assistant (or a person) for the agent version.
    WRITTEN = "written"
    # Copied by Connexity from the previous spec when the agent moved to a new version.
    ADOPTED = "adopted"
    # The previous spec plus the rules from answered clarifications.
    ANSWERED = "answered"
    # The previous spec's rules unchanged, with rules marked or cleared as critical.
    MARKED = "marked"


class SpecRuleSource(StrEnum):
    PROMPT = "prompt"
    CLARIFICATION = "clarification"


class ClarificationState(StrEnum):
    OPEN = "open"
    # Final: the answer is a spec rule. A changed answer is a new clarification.
    ANSWERED = "answered"
    # Not important now; it can still be answered.
    PARKED = "parked"


class SpecCheckType(StrEnum):
    """How a spec rule is checked (plan `plans/2026-11-26-rule-data-and-check.md`). Code
    checks are Connexity's own and not a choice."""

    CLASSIFIER = "classifier"
    # The classifier raises a flag; the LLM step confirms or dismisses it (105.16).
    CLASSIFIER_THEN_LLM = "classifier_then_llm"
    LLM = "llm"


class SpecRuleTouches(StrEnum):
    """What a rule protects, so it stands out: money, safety or compliance."""

    MONEY = "money"
    SAFETY = "safety"
    COMPLIANCE = "compliance"


class TaskKind(StrEnum):
    """The kinds of work Connexity hands an assistant (`docs-internal/work.md`), named
    as the Work page names its types."""

    INCIDENT = "incident"
    ISSUE_FIX = "issue_fix"
    ONBOARDING = "onboarding"
    SPEC = "spec"
    CLARIFICATIONS = "clarifications"
    # An answered prompt gap: the assistant proposes the prompt change.
    PROMPT_GAP = "prompt_gap"
    CALLS_TO_REVIEW = "calls_to_review"
    TESTS = "tests"


class AssistantTaskState(StrEnum):
    # An assistant took it and is working on it; other assistants skip it.
    IN_PROGRESS = "in_progress"
    # The assistant asked for its next task while this one's work was still there and
    # still its to do: it goes back to its place in the list.
    RETURNED = "returned"
    # Its work is done, or a review was handed out.
    DONE = "done"


class FeedbackKind(StrEnum):
    """What an assistant reports about Connexity itself."""

    BUG = "bug"
    FEATURE_REQUEST = "feature_request"
