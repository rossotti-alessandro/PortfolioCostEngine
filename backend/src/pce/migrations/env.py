"""Alembic environment: runs on the connection ``pce.db.migrate`` hands over, never reads alembic.ini."""

from alembic import context

from pce.db import Base

connection = context.config.attributes["connection"]
# batch mode lets SQLite alter a table by copying it; PostgreSQL alters in place
context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
with context.begin_transaction():
    context.run_migrations()
