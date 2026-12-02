"""Issue events, alerts and their destinations, muted issues, and calls that arrived live

Plan: plans/2026-12-02-alerts.md. Calls stored before this are not live, so nothing
already stored can alert. A decision record may have no agent (an alert's).

Revision ID: 0065_alerts
Revises: 0064_slack_connection
Create Date: 2026-12-02 12:35:49.355791

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = '0065_alerts'
down_revision = '0064_slack_connection'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('alert',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('enabled', sa.Boolean(), nullable=False),
    sa.Column('events', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('spike_calls', sa.Integer(), nullable=False),
    sa.Column('spike_share', sa.Integer(), nullable=True),
    sa.Column('spike_hours', sa.Integer(), nullable=False),
    sa.Column('spike_every', sa.Enum('hour', 'day', 'week', name='spikeevery', native_enum=False, length=32), nullable=False),
    sa.Column('severities', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('agent_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('kinds', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('issue_ids', postgresql.JSONB(astext_type=sa.Text()), nullable=False),
    sa.Column('created_by_user_id', sa.Uuid(), nullable=True),
    sa.Column('created_via', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ),
    sa.ForeignKeyConstraint(['created_by_user_id'], ['user.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_alert_company_id'), 'alert', ['company_id'], unique=False)
    op.create_table('destination',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Enum('slack', name='destinationkind', native_enum=False, length=32), nullable=False),
    sa.Column('slack_connection_id', sa.Uuid(), nullable=False),
    sa.Column('channel_id', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
    sa.Column('channel_name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ),
    sa.ForeignKeyConstraint(['slack_connection_id'], ['slack_connection.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('company_id', 'slack_connection_id', 'channel_id')
    )
    op.create_index(op.f('ix_destination_company_id'), 'destination', ['company_id'], unique=False)
    op.create_table('alert_destination',
    sa.Column('alert_id', sa.Uuid(), nullable=False),
    sa.Column('destination_id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.ForeignKeyConstraint(['alert_id'], ['alert.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ),
    sa.ForeignKeyConstraint(['destination_id'], ['destination.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('alert_id', 'destination_id')
    )
    op.create_index(op.f('ix_alert_destination_company_id'), 'alert_destination', ['company_id'], unique=False)
    op.create_index(op.f('ix_alert_destination_destination_id'), 'alert_destination', ['destination_id'], unique=False)
    op.create_table('alert_spike_state',
    sa.Column('alert_id', sa.Uuid(), nullable=False),
    sa.Column('issue_id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('above', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('fired_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['alert_id'], ['alert.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ),
    sa.ForeignKeyConstraint(['issue_id'], ['issue.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('alert_id', 'issue_id')
    )
    op.create_index(op.f('ix_alert_spike_state_company_id'), 'alert_spike_state', ['company_id'], unique=False)
    op.create_table('issue_event',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('issue_id', sa.Uuid(), nullable=False),
    sa.Column('agent_id', sa.Uuid(), nullable=False),
    sa.Column('kind', sa.Enum('new', 'reopened', 'spiking', 'fixed', name='issueeventkind', native_enum=False, length=32), nullable=False),
    sa.Column('alert_id', sa.Uuid(), nullable=True),
    sa.Column('call_id', sa.Uuid(), nullable=True),
    sa.Column('live', sa.Boolean(), nullable=False),
    sa.Column('reason', sa.Text(), nullable=True),
    sa.Column('detail', postgresql.JSONB(none_as_null=True, astext_type=sa.Text()), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['agent_id'], ['agent.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['alert_id'], ['alert.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['call_id'], ['call.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ),
    sa.ForeignKeyConstraint(['issue_id'], ['issue.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_issue_event_company_created', 'issue_event', ['company_id', 'created_at'], unique=False)
    op.create_index(op.f('ix_issue_event_issue_id'), 'issue_event', ['issue_id'], unique=False)
    op.add_column('call', sa.Column('arrived_live', sa.Boolean(), server_default=sa.text('false'), nullable=False))
    op.alter_column('decision_record', 'agent_id',
               existing_type=sa.UUID(),
               nullable=True)
    op.add_column('issue', sa.Column('muted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('issue', sa.Column('muted_until', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.execute("DELETE FROM decision_record WHERE agent_id IS NULL")
    op.drop_column('issue', 'muted_until')
    op.drop_column('issue', 'muted_at')
    op.alter_column('decision_record', 'agent_id',
               existing_type=sa.UUID(),
               nullable=False)
    op.drop_column('call', 'arrived_live')
    op.drop_index(op.f('ix_issue_event_issue_id'), table_name='issue_event')
    op.drop_index('ix_issue_event_company_created', table_name='issue_event')
    op.drop_table('issue_event')
    op.drop_index(op.f('ix_alert_spike_state_company_id'), table_name='alert_spike_state')
    op.drop_table('alert_spike_state')
    op.drop_index(op.f('ix_alert_destination_destination_id'), table_name='alert_destination')
    op.drop_index(op.f('ix_alert_destination_company_id'), table_name='alert_destination')
    op.drop_table('alert_destination')
    op.drop_index(op.f('ix_destination_company_id'), table_name='destination')
    op.drop_table('destination')
    op.drop_index(op.f('ix_alert_company_id'), table_name='alert')
    op.drop_table('alert')
