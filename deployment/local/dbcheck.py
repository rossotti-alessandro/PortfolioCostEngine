"""Check a FeeLens SQLite copy before it is encrypted or after it is restored (SC-11.22).

    python3 dbcheck.py <database> [<storage folder>]

Prints row counts; exits 1 if SQLite's integrity check fails, a main table is missing, or (with a storage
folder) a stored document file is missing. Standard library only: runs inside the container and on the host.
Prints counts and file names of the hash-named store only, never document contents or client names.
"""

import sqlite3
import sys
from pathlib import Path

TABLES = ("prospect", "document", "fact", "audit_event")


def main(db: str, storage: str | None = None) -> int:
    if not Path(db).is_file():
        print(f"FAIL: no database at {db}")
        return 1
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        status = con.execute("PRAGMA integrity_check").fetchone()[0]
        if status != "ok":
            print(f"FAIL: integrity check: {status}")
            return 1
        counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}  # noqa: S608
        # values typed by hand hang on a document without a file
        paths = [r[0] for r in con.execute("SELECT storage_path FROM document WHERE storage_path <> ''")]
    except sqlite3.DatabaseError as exc:
        print(f"FAIL: {exc}")
        return 1
    finally:
        con.close()
    print("rows: " + ", ".join(f"{t} {n}" for t, n in counts.items()))
    if storage is not None:
        # Stored paths are absolute inside the container (/app/var/storage/<firm>/<sha>.pdf): keep what follows
        # "storage/" and look for it in the given folder.
        missing = [p for p in paths if not (Path(storage) / p.split("storage/", 1)[-1]).is_file()]
        if missing:
            print(f"FAIL: {len(missing)} of {len(paths)} document files missing, first: {Path(missing[0]).name}")
            return 1
        print(f"documents: {len(paths)} files present")
    print("OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3):
        sys.exit("usage: dbcheck.py <database> [<storage folder>]")
    sys.exit(main(*sys.argv[1:]))
