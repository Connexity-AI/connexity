"""tasks held now keep their holder: the assistant's product name

An assistant that signed in is now known by its product name ("Claude Code"), where it
was known by the name its client registered ("Claude Code (connexity)"). A task is its
holder's by that name, so the tasks held now take it too. Names that came from a personal
access token are the person's own and stay.

Revision ID: 0062_product_names
Revises: 0061_first_scan_minutes
Create Date: 2026-12-01

"""

from alembic import op

revision = "0062_product_names"
down_revision = "0061_first_scan_minutes"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # As `app/core/assistant_names.py`: a name in brackets at the end goes, unless it is
    # all there is.
    op.execute(
        r"""
        UPDATE assistant_task
        SET assistant_name = btrim(regexp_replace(assistant_name, '\([^()]*\)$', ''))
        WHERE state = 'in_progress'
          AND assistant_name ~ '[^[:space:]].*\([^()]*\)$'
          AND btrim(regexp_replace(assistant_name, '\([^()]*\)$', '')) <> ''
          AND assistant_name IN (
            SELECT btrim(client_name) FROM oauth_client WHERE client_name IS NOT NULL
          )
          AND assistant_name NOT IN (SELECT name FROM personal_access_token)
        """
    )


def downgrade() -> None:
    # The registered names are not kept on the tasks, and nothing needs them back.
    pass
