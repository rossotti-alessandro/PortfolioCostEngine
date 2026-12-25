"""A senior's decision, SC-8.58 (revision 0006): approved or sent back, with the score and cost it was on."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"

NEW = ("score", "band", "verdict", "cost_known")


def upgrade() -> None:
    # every decision before this one was an approval; its score was not recorded and stays unknown
    op.add_column(
        "approval", sa.Column("decision", sa.String(length=20), nullable=False, server_default="approved")
    )
    op.add_column("approval", sa.Column("score", sa.Integer(), nullable=True))
    op.add_column("approval", sa.Column("band", sa.String(length=20), nullable=True))
    op.add_column("approval", sa.Column("verdict", sa.String(length=20), nullable=True))
    op.add_column("approval", sa.Column("cost_known", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.execute("DELETE FROM approval WHERE decision <> 'approved'")
    with op.batch_alter_table("approval") as t:
        for name in ("decision", *NEW):
            t.drop_column(name)
