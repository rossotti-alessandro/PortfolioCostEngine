"""One index that answers "what changed last for each client", SC-11.44 (revision 0007)."""

from alembic import op

revision = "0007"
down_revision = "0006"


def upgrade() -> None:
    op.create_index("ix_audit_event_client", "audit_event", ["tenant_id", "prospect_id", "action", "id"])
    op.drop_index("ix_audit_event_tenant_id", "audit_event")  # the new one starts with the same column


def downgrade() -> None:
    op.create_index("ix_audit_event_tenant_id", "audit_event", ["tenant_id"])
    op.drop_index("ix_audit_event_client", "audit_event")
