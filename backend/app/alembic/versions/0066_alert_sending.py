"""Notifications, issue threads, and when each issue event was matched

Plan: plans/2026-12-02-alert-sending.md. Events recorded before this are marked matched,
so nothing already recorded is sent.

Revision ID: 0066_alert_sending
Revises: 0065_alerts
Create Date: 2026-12-02 13:28:13.835843

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0066_alert_sending'
down_revision = '0065_alerts'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('issue_thread',
    sa.Column('destination_id', sa.Uuid(), nullable=False),
    sa.Column('issue_id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('root_ts', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ),
    sa.ForeignKeyConstraint(['destination_id'], ['destination.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['issue_id'], ['issue.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('destination_id', 'issue_id')
    )
    op.create_index(op.f('ix_issue_thread_company_id'), 'issue_thread', ['company_id'], unique=False)
    op.create_index(op.f('ix_issue_thread_issue_id'), 'issue_thread', ['issue_id'], unique=False)
    op.create_table('notification',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('destination_id', sa.Uuid(), nullable=False),
    sa.Column('issue_id', sa.Uuid(), nullable=True),
    sa.Column('kind', sa.Enum('event', 'burst', name='notificationkind', native_enum=False, length=32), nullable=False),
    sa.Column('event_kind', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
    sa.Column('event_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('alert_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('state', sa.Enum('waiting', 'held', 'sent', 'failed', 'dropped', name='notificationstate', native_enum=False, length=32), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('tries', sa.Integer(), nullable=False),
    sa.Column('next_try_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('held_until', sa.DateTime(timezone=True), nullable=True),
    sa.Column('slack_ts', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ),
    sa.ForeignKeyConstraint(['destination_id'], ['destination.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['issue_id'], ['issue.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_notification_company_id'), 'notification', ['company_id'], unique=False)
    op.create_index('ix_notification_destination_issue', 'notification', ['destination_id', 'issue_id'], unique=False)
    op.create_index('ix_notification_state_next', 'notification', ['state', 'next_try_at'], unique=False)
    op.add_column('issue_event', sa.Column('matched_at', sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE issue_event SET matched_at = now()")


def downgrade() -> None:
    op.drop_column('issue_event', 'matched_at')
    op.drop_index('ix_notification_state_next', table_name='notification')
    op.drop_index('ix_notification_destination_issue', table_name='notification')
    op.drop_index(op.f('ix_notification_company_id'), table_name='notification')
    op.drop_table('notification')
    op.drop_index(op.f('ix_issue_thread_issue_id'), table_name='issue_thread')
    op.drop_index(op.f('ix_issue_thread_company_id'), table_name='issue_thread')
    op.drop_table('issue_thread')
