"""Open Retell playground requests per connection

Plan: plans/2026-12-09-retell-open-requests-cap.md. A row per API key hash and slot;
shared by every workspace and backend instance on the key.

Revision ID: 0067_retell_request_slots
Revises: 0066_alert_sending
Create Date: 2026-12-09 11:44:26.386048

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '0067_retell_request_slots'
down_revision = '0066_alert_sending'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('retell_request_slot',
    sa.Column('key_hash', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
    sa.Column('slot', sa.Integer(), nullable=False),
    sa.Column('held_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('holder', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=True),
    sa.PrimaryKeyConstraint('key_hash', 'slot')
    )


def downgrade() -> None:
    op.drop_table('retell_request_slot')
