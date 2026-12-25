"""Who may open which client, SC-11.42 (revision 0005). Whoever started a review is assigned to it."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"


def upgrade() -> None:
    op.create_table(
        "client_access",
        sa.Column("prospect_id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(["prospect_id"], ["prospect.id"]),
        sa.PrimaryKeyConstraint("prospect_id", "username"),
    )
    op.create_index("ix_client_access_username", "client_access", ["username"])
    op.execute(
        "INSERT INTO client_access (prospect_id, username, tenant_id)"
        ' SELECT DISTINCT e.prospect_id, e."user", p.tenant_id FROM audit_event e'
        " JOIN prospect p ON p.id = e.prospect_id AND p.tenant_id = e.tenant_id"
        " WHERE e.action = 'prospect.created'"
    )


def downgrade() -> None:
    op.drop_table("client_access")
