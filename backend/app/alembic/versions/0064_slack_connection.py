"""An agency's Slack connections, the workspaces that may use each, and connect attempts

Plan: plans/2026-12-02-slack-connection.md. New tables only; nothing existing changes.

Revision ID: 0064_slack_connection
Revises: 0063_token_first_used
Create Date: 2026-12-02 11:40:26.997411

"""
from alembic import op
import sqlalchemy as sa
import sqlmodel.sql.sqltypes


# revision identifiers, used by Alembic.
revision = '0064_slack_connection'
down_revision = '0063_token_first_used'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('slack_connect_state',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('state_hash', sqlmodel.sql.sqltypes.AutoString(length=64), nullable=False),
    sa.Column('user_id', sa.Uuid(), nullable=False),
    sa.Column('agency_id', sa.Uuid(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['agency_id'], ['agency.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['user_id'], ['user.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('state_hash')
    )
    op.create_index(op.f('ix_slack_connect_state_agency_id'), 'slack_connect_state', ['agency_id'], unique=False)
    op.create_index(op.f('ix_slack_connect_state_user_id'), 'slack_connect_state', ['user_id'], unique=False)
    op.create_table('slack_connection',
    sa.Column('id', sa.Uuid(), nullable=False),
    sa.Column('agency_id', sa.Uuid(), nullable=False),
    sa.Column('team_id', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=False),
    sa.Column('team_name', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=False),
    sa.Column('bot_user_id', sqlmodel.sql.sqltypes.AutoString(length=32), nullable=True),
    sa.Column('encrypted_token', sa.Text(), nullable=True),
    sa.Column('scopes', sqlmodel.sql.sqltypes.AutoString(length=1024), nullable=False),
    sa.Column('connected_by_user_id', sa.Uuid(), nullable=True),
    sa.Column('connected_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('state', sa.Enum('connected', 'needs_reconnecting', 'disconnected', name='slackconnectionstate', native_enum=False, length=32), nullable=False),
    sa.Column('state_reason', sqlmodel.sql.sqltypes.AutoString(length=255), nullable=True),
    sa.Column('state_changed_at', sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(['agency_id'], ['agency.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['connected_by_user_id'], ['user.id'], ondelete='SET NULL'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('agency_id', 'team_id')
    )
    op.create_index(op.f('ix_slack_connection_agency_id'), 'slack_connection', ['agency_id'], unique=False)
    op.create_table('slack_connection_workspace',
    sa.Column('connection_id', sa.Uuid(), nullable=False),
    sa.Column('company_id', sa.Uuid(), nullable=False),
    sa.Column('added_by_user_id', sa.Uuid(), nullable=True),
    sa.Column('added_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['added_by_user_id'], ['user.id'], ondelete='SET NULL'),
    sa.ForeignKeyConstraint(['company_id'], ['company.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['connection_id'], ['slack_connection.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('connection_id', 'company_id')
    )
    op.create_index(op.f('ix_slack_connection_workspace_company_id'), 'slack_connection_workspace', ['company_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_slack_connection_workspace_company_id'), table_name='slack_connection_workspace')
    op.drop_table('slack_connection_workspace')
    op.drop_index(op.f('ix_slack_connection_agency_id'), table_name='slack_connection')
    op.drop_table('slack_connection')
    op.drop_index(op.f('ix_slack_connect_state_user_id'), table_name='slack_connect_state')
    op.drop_index(op.f('ix_slack_connect_state_agency_id'), table_name='slack_connect_state')
    op.drop_table('slack_connect_state')
