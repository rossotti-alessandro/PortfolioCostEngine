"""One cost review's own report sections and note, SC-8.45 (revision 0004)."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"


def upgrade() -> None:
    op.create_table(
        "report_config",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("tenant_id", sa.String(length=64), nullable=False),
        sa.Column("prospect_id", sa.Integer(), nullable=False),
        sa.Column("values", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(length=120), nullable=False),
        sa.Column("updated_at", sa.String(length=32), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("tenant_id", "prospect_id"),
    )
    op.create_index("ix_report_config_tenant_id", "report_config", ["tenant_id"])
    op.create_index("ix_report_config_prospect_id", "report_config", ["prospect_id"])


def downgrade() -> None:
    op.drop_table("report_config")
