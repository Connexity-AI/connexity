"""The row in progress follows the assistant through onboarding (Dmytro, 2026-12-01;
plan `plans/2026-12-01-work-shows-onboarding.md`).

An assistant holds the step it asked for, and then goes on to the next ones without
asking. When its own call finishes the step its session holds, the next one goes in
progress for that session; its scan calls put the scan in progress. Only the steps
Readiness shows follow: the specs and the questions are handed out by `get_next_task`.
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from app.crud import work as crud_work
from app.models import ReadinessStepKey, User
from app.models.assistant_task import AssistantTask
from app.models.enums import AssistantTaskState, TaskKind
from app.services.work import (
    FIRST_SCAN_STEP,
    NO_ASSISTANT,
    Task,
    _aware,
    scan_result,
    work_list,
)

_FOLLOWED = {f"onboarding:{key.value}" for key in ReadinessStepKey}


def follow_onboarding(
    *,
    session: Session,
    company_id: uuid.UUID,
    person: User,
    assistant_name: str | None,
    scanning: bool = False,
) -> None:
    """Catch the caller's onboarding step up with what its call just did.

    Args:
        scanning: the call is part of the first scan, so the caller is on that step.
    """
    assistant = assistant_name or NO_ASSISTANT
    tasks = work_list(session=session, company_id=company_id, assistant_asking=True)
    live = {task.key: task for task in tasks}
    held = crud_work.open_tasks(session=session, company_id=company_id)
    mine = [
        row
        for row in held
        if row.taken_by == person.id and row.assistant_name == assistant
    ]
    open_keys = {row.task_key for row in held}
    for row in mine:
        if row.task_key not in _FOLLOWED or row.task_key in live:
            continue
        if row.task_key == FIRST_SCAN_STEP:
            row.title += " · " + scan_result(
                session=session, company_id=company_id, since=_aware(row.taken_at)
            )
        crud_work.end_tasks(session=session, rows=[row], state=AssistantTaskState.DONE)
        after = next(
            (
                task
                for task in tasks
                if task.key in _FOLLOWED and _free(task) and task.key not in open_keys
            ),
            None,
        )
        if after is not None:
            open_keys.add(after.key)
            _take(session, company_id, after, person, assistant, row.session_name)
    if scanning:
        scan = live.get(FIRST_SCAN_STEP)
        for row in mine:
            if row.task_key == FIRST_SCAN_STEP and scan is not None:
                row.last_seen_at = datetime.now(UTC)  # scanning is activity
                session.add(row)
        if scan is not None and _free(scan) and scan.key not in open_keys:
            # The call names no session: it is the caller's only one, or unknown.
            names = {row.session_name for row in mine}
            label = names.pop() if len(names) == 1 else ""
            _take(session, company_id, scan, person, assistant, label)
    session.commit()


def _free(task: Task) -> bool:
    return not task.for_person and not task.blocked_by


def _take(
    session: Session,
    company_id: uuid.UUID,
    task: Task,
    person: User,
    assistant: str,
    session_name: str,
) -> None:
    now = datetime.now(UTC)
    try:
        with session.begin_nested():
            session.add(
                AssistantTask(
                    company_id=company_id,
                    task_key=task.key,
                    kind=TaskKind.ONBOARDING,
                    title=task.title,
                    taken_by=person.id,
                    taken_by_email=person.email,
                    assistant_name=assistant,
                    session_name=session_name,
                    taken_at=now,
                    # Seen: it tells a step Connexity placed from one handed out.
                    last_seen_at=now,
                )
            )
    except IntegrityError:
        pass  # another session took it at the same moment; it keeps it
