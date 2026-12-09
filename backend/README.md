# backend

Python 3.12 package `pce`. Setup: `uv sync` (core) or `uv sync --extra docling` (layout/table models). Check the toolchain: `uv run python -m pce.extraction.toolchain`.

## Database changes

The app upgrades its database on start (`pce.db.migrate`, Alembic, scripts in `src/pce/migrations/versions`);
a database made before migrations existed is marked as the baseline first, so no row is lost. To change a
table: edit the model in `pce/db.py`, then add a revision and check it against the models:

```bash
uv run python -c "import os, pce.api; from alembic import command; from sqlalchemy import create_engine; \
from pce.db import alembic_config, migrate; e = create_engine('sqlite:///gen.sqlite'); migrate(e); \
c = e.connect(); command.revision(alembic_config(c), message='what changed', autogenerate=True); c.commit()"
rm gen.sqlite && uv run pytest tests/test_migrations.py
```

Back up the database before upgrading a pilot or production install.
