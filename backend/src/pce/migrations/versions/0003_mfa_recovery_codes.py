"""MFA recovery codes table, SC-11.24 (revision 0003)."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"


def upgrade() -> None:
    op.create_table(
        "user_mfa_recovery",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.String(length=32), nullable=False),
        sa.Column("used_at", sa.String(length=32), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_user_mfa_recovery_username"), "user_mfa_recovery", ["username"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_user_mfa_recovery_username"), table_name="user_mfa_recovery")
    op.drop_table("user_mfa_recovery")
