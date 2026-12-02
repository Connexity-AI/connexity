"""Slack's Web API, as far as Connexity uses it: install, list channels, post, revoke.

Every Slack error becomes a `SlackError` with a sentence a person understands and
whether the connection needs reconnecting. Nothing from a call is ever put in a message.
Plan: `plans/2026-12-02-slack-connection.md`.
"""

import enum
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlencode

import httpx

from app.core.config import settings

API_URL = "https://slack.com/api"
AUTHORIZE_URL = "https://slack.com/oauth/v2/authorize"
# Post, edit its own messages (chat.update needs no more), post to public channels
# without an invite, and list public and private channels.
BOT_SCOPES = ("chat:write", "chat:write.public", "channels:read", "groups:read")
TIMEOUT_SECONDS = 10.0
# Slack answers up to 200 channels a request, about 20 requests a minute.
CHANNEL_PAGE = 200
# The web picker reads up to 5 pages (1,000 channels); MCP reads one page a call.
PICKER_PAGES = 5

ACCESS_REMOVED = "Slack access was removed. Alerts can't be delivered."
NEEDS_SCOPE = "Connexity needs new permissions in Slack. Reconnect."
ARCHIVED = "This channel was archived."
NOT_IN_CHANNEL = "Invite Connexity to this channel in Slack first."
UNREACHABLE = "Slack didn't respond. Try again in a minute."
PRIVATE_NOTE = (
    "Private channels appear only after Connexity is invited to them in Slack "
    "(/invite @Connexity in the channel)."
)

_ACCESS_REMOVED_CODES = {
    "invalid_auth",
    "account_inactive",
    "token_revoked",
    "token_expired",
    "not_authed",
    "team_access_not_granted",
}


class SlackProblem(str, enum.Enum):
    access_removed = "access_removed"
    missing_scope = "missing_scope"
    channel_archived = "channel_archived"
    not_in_channel = "not_in_channel"
    rate_limited = "rate_limited"
    unreachable = "unreachable"
    refused = "refused"


class SlackError(Exception):
    """Slack did not do it. `message` is the sentence for the person."""

    def __init__(
        self, problem: SlackProblem, message: str, retry_after: int | None = None
    ) -> None:
        super().__init__(message)
        self.problem = problem
        self.message = message
        self.retry_after = retry_after

    @property
    def needs_reconnecting(self) -> bool:
        return self.problem in (SlackProblem.access_removed, SlackProblem.missing_scope)


@dataclass(frozen=True)
class SlackInstall:
    team_id: str
    team_name: str
    bot_user_id: str | None
    token: str
    scopes: str


@dataclass(frozen=True)
class Channel:
    id: str
    name: str
    private: bool


def authorize_url(*, state: str, team_id: str | None = None) -> str:
    """Slack's page where an Admin allows Connexity in their Slack workspace."""
    query = {
        "client_id": settings.SLACK_CLIENT_ID or "",
        "scope": ",".join(BOT_SCOPES),
        "redirect_uri": settings.slack_redirect_uri,
        "state": state,
    }
    if team_id:
        query["team"] = team_id
    return f"{AUTHORIZE_URL}?{urlencode(query)}"


def _error_for(code: str) -> SlackError:
    if code in _ACCESS_REMOVED_CODES:
        return SlackError(SlackProblem.access_removed, ACCESS_REMOVED)
    if code == "missing_scope":
        return SlackError(SlackProblem.missing_scope, NEEDS_SCOPE)
    if code in ("is_archived", "is_inactive"):
        return SlackError(SlackProblem.channel_archived, ARCHIVED)
    if code in ("not_in_channel", "channel_not_found", "no_permission"):
        return SlackError(SlackProblem.not_in_channel, NOT_IN_CHANNEL)
    if code in ("ratelimited", "rate_limited"):
        return _rate_limited(None)
    return SlackError(SlackProblem.refused, f"Slack refused it ({code[:64]}).")


def _rate_limited(retry_after: int | None) -> SlackError:
    wait = retry_after if retry_after and retry_after > 0 else 60
    return SlackError(
        SlackProblem.rate_limited,
        f"Slack asked us to wait {wait} seconds. Try again then.",
        retry_after=wait,
    )


def _retry_after(response: httpx.Response) -> int | None:
    try:
        return int(response.headers.get("Retry-After", ""))
    except ValueError:
        return None


async def _call(
    method: str,
    *,
    token: str | None = None,
    form: dict[str, str] | None = None,
    params: dict[str, str] | None = None,
    json: dict[str, Any] | None = None,
    timeout: float = TIMEOUT_SECONDS,
) -> dict[str, Any]:
    """One Web API call; the answer when Slack says `ok`, else a `SlackError`."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            if json is not None:
                response = await client.post(
                    f"{API_URL}/{method}", headers=headers, json=json
                )
            elif form is not None:
                response = await client.post(
                    f"{API_URL}/{method}", headers=headers, data=form
                )
            else:
                response = await client.get(
                    f"{API_URL}/{method}", headers=headers, params=params
                )
    except httpx.HTTPError as exc:
        raise SlackError(SlackProblem.unreachable, UNREACHABLE) from exc

    if response.status_code == 429:
        raise _rate_limited(_retry_after(response))
    if response.status_code != 200:
        raise SlackError(SlackProblem.unreachable, UNREACHABLE)
    try:
        body = response.json()
    except ValueError as exc:
        raise SlackError(SlackProblem.unreachable, UNREACHABLE) from exc
    if not isinstance(body, dict):
        raise SlackError(SlackProblem.unreachable, UNREACHABLE)
    if body.get("ok") is not True:
        code = body.get("error")
        if not isinstance(code, str) or not code:
            raise SlackError(SlackProblem.unreachable, UNREACHABLE)
        raise _error_for(code)
    return body


def _text(value: object) -> str | None:
    return value if isinstance(value, str) and value else None


async def exchange_code(code: str) -> SlackInstall:
    """Trade the code Slack sent back for the bot token and the Slack workspace."""
    body = await _call(
        "oauth.v2.access",
        form={
            "client_id": settings.SLACK_CLIENT_ID or "",
            "client_secret": settings.SLACK_CLIENT_SECRET or "",
            "code": code,
            "redirect_uri": settings.slack_redirect_uri,
        },
    )
    team = body.get("team")
    token = _text(body.get("access_token"))
    team_id = _text(team.get("id")) if isinstance(team, dict) else None
    team_name = _text(team.get("name")) if isinstance(team, dict) else None
    if body.get("token_type") != "bot" or not token or not team_id or not team_name:
        raise SlackError(SlackProblem.unreachable, UNREACHABLE)
    return SlackInstall(
        team_id=team_id[:32],
        team_name=team_name[:255],
        bot_user_id=(_text(body.get("bot_user_id")) or "")[:32] or None,
        token=token,
        scopes=(_text(body.get("scope")) or "")[:1024],
    )


async def list_channels(
    token: str, *, cursor: str | None = None, pages: int = PICKER_PAGES
) -> tuple[list[Channel], str | None]:
    """Public channels and the private ones Connexity was invited to, archived ones
    left out, from `cursor` on, for up to `pages` of Slack's pages. Answers the
    channels sorted by name and Slack's cursor for the rest (None when there is no
    more)."""
    channels: list[Channel] = []
    next_cursor = cursor
    for _ in range(max(1, pages)):
        params = {
            "types": "public_channel,private_channel",
            "exclude_archived": "true",
            "limit": str(CHANNEL_PAGE),
        }
        if next_cursor:
            params["cursor"] = next_cursor
        body = await _call("conversations.list", token=token, params=params)
        found = body.get("channels")
        if not isinstance(found, list):
            raise SlackError(SlackProblem.unreachable, UNREACHABLE)
        for item in found:
            if not isinstance(item, dict):
                continue
            channel_id, name = _text(item.get("id")), _text(item.get("name"))
            if channel_id and name and item.get("is_archived") is not True:
                channels.append(
                    Channel(
                        id=channel_id, name=name, private=item.get("is_private") is True
                    )
                )
        meta = body.get("response_metadata")
        next_cursor = _text(meta.get("next_cursor")) if isinstance(meta, dict) else None
        if not next_cursor:
            break
    return sorted(channels, key=lambda c: c.name), next_cursor


async def channel_info(token: str, *, channel_id: str) -> Channel:
    """One channel, to name a destination. A private channel Connexity is not in is
    not found."""
    body = await _call(
        "conversations.info", token=token, params={"channel": channel_id}
    )
    item = body.get("channel")
    if not isinstance(item, dict):
        raise SlackError(SlackProblem.unreachable, UNREACHABLE)
    found_id, name = _text(item.get("id")), _text(item.get("name"))
    if not found_id or not name:
        raise SlackError(SlackProblem.unreachable, UNREACHABLE)
    if item.get("is_archived") is True:
        raise SlackError(SlackProblem.channel_archived, ARCHIVED)
    return Channel(id=found_id, name=name, private=item.get("is_private") is True)


def message_for_test(sent_by: str) -> str:
    return (
        f"Test from Connexity, sent by {sent_by}. This channel can now receive "
        "Connexity alerts. Nothing needs doing."
    )


async def post_test(token: str, *, channel_id: str, sent_by: str) -> None:
    await _call(
        "chat.postMessage",
        token=token,
        json={"channel": channel_id, "text": message_for_test(sent_by)},
    )


# The scheduled run's calls: a slow Slack must not hold up the minute.
SEND_TIMEOUT_SECONDS = 5.0


async def post_message(
    token: str,
    *,
    channel_id: str,
    text: str,
    thread_ts: str | None = None,
    broadcast: bool = False,
) -> str:
    """Post ``text`` (Slack mrkdwn) to a channel, or as a reply in a thread, also
    shown in the channel when ``broadcast``. Answers the message's id (``ts``)."""
    body: dict[str, Any] = {
        "channel": channel_id,
        "text": text,
        "unfurl_links": False,
        "unfurl_media": False,
    }
    if thread_ts:
        body["thread_ts"] = thread_ts
        if broadcast:
            body["reply_broadcast"] = True
    answer = await _call(
        "chat.postMessage", token=token, json=body, timeout=SEND_TIMEOUT_SECONDS
    )
    ts = _text(answer.get("ts"))
    if ts is None:
        raise SlackError(SlackProblem.unreachable, UNREACHABLE)
    return ts


async def update_message(token: str, *, channel_id: str, ts: str, text: str) -> None:
    """Edit a message Connexity posted."""
    await _call(
        "chat.update",
        token=token,
        json={"channel": channel_id, "ts": ts, "text": text},
        timeout=SEND_TIMEOUT_SECONDS,
    )


async def revoke(token: str) -> None:
    await _call("auth.revoke", token=token, form={})
