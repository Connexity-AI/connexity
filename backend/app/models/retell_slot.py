"""Open Retell playground requests per connection
(`plans/2026-12-09-retell-open-requests-cap.md`)."""

from datetime import datetime

from sqlalchemy import DateTime
from sqlmodel import Field, SQLModel


class RetellRequestSlot(SQLModel, table=True):
    """One of the N requests a Retell connection may have open at once (Dmytro,
    2026-12-09). Shared by every run, workspace and backend instance on the key, so it
    carries no `company_id`: a connection is its API key, and only the key's hash is
    stored. A slot is free when `held_until` is empty or past."""

    __tablename__ = "retell_request_slot"

    key_hash: str = Field(max_length=64, primary_key=True)
    slot: int = Field(primary_key=True)
    held_until: datetime | None = Field(
        default=None,
        sa_type=DateTime(timezone=True),  # type: ignore[call-overload]
    )
    holder: str | None = Field(default=None, max_length=64)
