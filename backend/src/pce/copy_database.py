"""Copy a whole FeeLens database into an empty one: SQLite to PostgreSQL, or back for a backup (SC-11.41).

    python -m pce.copy_database --to postgresql://user:password@host/feelens
    python -m pce.copy_database --to sqlite:////backup/feelens.sqlite

The source is ``PCE_DATABASE_URL`` (else the SQLite file) and its rows are only read. Everything lands in one
transaction and every row is read back and compared: any difference, and nothing is copied. Stored documents
are files in the data folder and are not part of this. To move for good, stop FeeLens first.
"""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Iterator
from itertools import batched

from sqlalchemy import Connection, String, Table, func, insert, select, text

from .crm import models as _crm  # noqa: F401  (registers the CRM tables on Base)
from .db import Base, database_url, make_engine, migrate
from .errors import PceError

ROWS = 500  # per statement: well under PostgreSQL's 65,535 parameters


class CopyError(PceError):
    """The copy was refused or did not match; the target holds no rows from it."""


def _rows(conn: Connection, table: Table) -> Iterator[tuple]:
    # Byte order for text, as in SQLite: a PostgreSQL server sorts by its language, and rows are paired.
    pg = conn.dialect.name == "postgresql"
    keys = [k.collate("C") if pg and isinstance(k.type, String) else k for k in table.primary_key.columns]
    query = select(table).order_by(*keys).execution_options(yield_per=ROWS)
    return batched(conn.execute(query).mappings(), ROWS)


def _continue_ids(conn: Connection, table: Table) -> None:
    """Rows arrive with their ids, which PostgreSQL's counters do not notice: the next id must be free."""
    if conn.dialect.name == "postgresql" and "id" in table.c:
        conn.execute(
            text(
                f"SELECT setval(pg_get_serial_sequence('\"{table.name}\"', 'id'),"  # noqa: S608
                f' coalesce(max(id), 0) + 1, false) FROM "{table.name}"'
            )
        )


def copy(source_url: str, target_url: str) -> dict[str, int]:
    """Rows copied per table."""
    source, target = make_engine(source_url), make_engine(target_url)
    if source.url == target.url:
        raise CopyError("source and target are the same database")
    migrate(source)
    migrate(target)
    counts: dict[str, int] = {}
    # One snapshot of the source, also while people work in it.
    level = {"isolation_level": "REPEATABLE READ"} if source.dialect.name == "postgresql" else {}
    with source.connect().execution_options(**level) as src, target.begin() as dst:
        if source.dialect.name == "sqlite":
            src.exec_driver_sql("BEGIN")  # Python's driver opens no transaction for reads by itself
        tables = Base.metadata.sorted_tables  # a row's parents first
        filled = [t.name for t in tables if dst.scalar(select(func.count()).select_from(t))]
        if filled:
            raise CopyError(f"the target already holds data ({', '.join(filled)}): use an empty database")
        for table in tables:
            counts[table.name] = 0
            for chunk in _rows(src, table):
                dst.execute(insert(table).values([dict(r) for r in chunk]))
                counts[table.name] += len(chunk)
            _continue_ids(dst, table)
        for table in tables:
            for want, got in zip(_rows(src, table), _rows(dst, table), strict=True):
                if [dict(r) for r in want] != [dict(r) for r in got]:
                    raise CopyError(f"table {table.name} does not match its source")
    source.dispose()
    target.dispose()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Copy the FeeLens database into an empty one.")
    parser.add_argument("--to", default=os.environ.get("PCE_COPY_TO"), help="address of the empty database")
    to = parser.parse_args().to
    if not to:
        parser.error("--to or PCE_COPY_TO is required")
    try:
        counts = copy(database_url().render_as_string(hide_password=False), to)
    except CopyError as exc:
        sys.exit(f"not copied: {exc}")
    print(f"copied and compared: {sum(counts.values())} rows in {len(counts)} tables")


if __name__ == "__main__":
    main()
