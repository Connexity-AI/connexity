"""How an assistant's registered name is shown to a person."""

import re

# Claude Code registers as "Claude Code (connexity)": its own name for this server.
_SERVER_NAME = re.compile(r"\s*\([^()]*\)\s*$")
_MAX_LENGTH = 120


def product_name(registered: str | None) -> str:
    """The assistant's product name, without the server name some add in brackets."""
    name = (registered or "").strip()
    name = _SERVER_NAME.sub("", name).strip() or name
    return name[:_MAX_LENGTH] or "Your assistant"
