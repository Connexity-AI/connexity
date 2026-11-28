"""The first scan's limit in observed minutes: the minutes an agent's scan reads

Revision ID: 0061_first_scan_minutes
Revises: 0060_latency_parts
Create Date: 2026-11-28 00:00:00.000000

Plan: plans/2026-11-28-first-scan-minutes.md.
"""
import sqlalchemy as sa
from alembic import op


# revision identifiers, used by Alembic.
revision = '0061_first_scan_minutes'
down_revision = '0060_latency_parts'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('agent', sa.Column('scan_minutes', sa.Integer(), nullable=True))
    op.add_column('agent', sa.Column('scan_window_minutes', sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column('agent', 'scan_window_minutes')
    op.drop_column('agent', 'scan_minutes')
