"""An agent answer's latency parts and the agent component's turn-taking settings

Revision ID: 0060_latency_parts
Revises: 0059_finding_false_positive
Create Date: 2026-11-28 00:00:00.000000

Plan: plans/2026-11-27-latency-breakdown.md.
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision = '0060_latency_parts'
down_revision = '0059_finding_false_positive'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        'call_event',
        sa.Column('latency', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        'call_component',
        sa.Column('turn_taking', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    # Which stored calls were tried for their latency parts: each once (105.07).
    op.add_column(
        'call', sa.Column('latency_read_at', sa.DateTime(), nullable=True)
    )
    op.create_index(
        'ix_call_latency_unread', 'call', ['agent_id', 'started_at'],
        unique=False, postgresql_where=sa.text('latency_read_at IS NULL'),
    )


def downgrade() -> None:
    op.drop_index('ix_call_latency_unread', table_name='call')
    op.drop_column('call', 'latency_read_at')
    op.drop_column('call_component', 'turn_taking')
    op.drop_column('call_event', 'latency')
