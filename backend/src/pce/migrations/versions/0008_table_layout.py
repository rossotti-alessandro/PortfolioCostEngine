"""The holdings columns a person confirmed on a page, SC-5.80 (revision 0008)."""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"


def upgrade() -> None:
    op.create_table(
        "table_layout",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("prospect_id", sa.Integer(), nullable=False),
        sa.Column("document_id", sa.Integer(), nullable=False),
        sa.Column("page", sa.Integer(), nullable=False),
        sa.Column("columns", sa.JSON(), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "document_id", "page"),
    )
    op.create_index("ix_table_layout_tenant_id", "table_layout", ["tenant_id"])
    op.create_index("ix_table_layout_prospect_id", "table_layout", ["prospect_id"])


def downgrade() -> None:
    op.drop_table("table_layout")
