"""personal access tokens: when they were first used

Tokens used before get their creation time, which is what was shown as the time their
assistant connected; when they were first used is not known. Tokens never used have none.

Revision ID: 0063_token_first_used
Revises: 0062_product_names
Create Date: 2026-12-01

"""

import sqlalchemy as sa
from alembic import op

revision = "0063_token_first_used"
down_revision = "0062_product_names"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "personal_access_token",
        sa.Column("first_used_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute(
        "UPDATE personal_access_token SET first_used_at = created_at "
        "WHERE last_used_at IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_column("personal_access_token", "first_used_at")
