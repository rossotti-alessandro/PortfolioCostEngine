"""Backup checks of the pilot kit: dbcheck.py, verify-backup.sh, install-schedule.sh (SC-11.22). SYNTHETIC."""

import shutil
import sqlite3
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

KIT = Path(__file__).resolve().parents[2] / "deployment" / "local"
needs_age = pytest.mark.skipif(not shutil.which("age"), reason="age not installed")


def make_data(root: Path, missing_file: bool = False) -> Path:
    """A FeeLens-like data folder: backup.sqlite with the main tables and one stored document."""
    root.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(root / "backup.sqlite")
    for t in ("prospect", "fact", "audit_event"):
        con.execute(f"CREATE TABLE {t} (id INTEGER PRIMARY KEY)")
    con.execute("CREATE TABLE document (id INTEGER PRIMARY KEY, storage_path TEXT)")
    con.execute("INSERT INTO prospect VALUES (1)")
    con.execute("INSERT INTO document VALUES (1, '/app/var/storage/demo-firm/abc.pdf')")
    con.execute("INSERT INTO document VALUES (2, '')")  # a value typed by hand has no file
    con.commit()
    con.close()
    (root / "storage" / "demo-firm").mkdir(parents=True)
    if not missing_file:
        (root / "storage" / "demo-firm" / "abc.pdf").write_bytes(b"%PDF-1.4 SYNTHETIC")
    return root


def run(*args: str | Path, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(a) for a in args], capture_output=True, text=True, check=False, **kw)


def test_dbcheck_passes_a_good_copy_and_fails_a_damaged_one(tmp_path):
    d = make_data(tmp_path / "ok")
    r = run("python3", KIT / "dbcheck.py", d / "backup.sqlite", d / "storage")
    assert r.returncode == 0 and "prospect 1" in r.stdout and "documents: 1 files present" in r.stdout
    raw = bytearray((d / "backup.sqlite").read_bytes())
    raw[100:4096] = b"\xff" * (4096 - 100)  # trash the schema page
    (d / "backup.sqlite").write_bytes(bytes(raw))
    r = run("python3", KIT / "dbcheck.py", d / "backup.sqlite")
    assert r.returncode == 1 and "FAIL" in r.stdout


def test_dbcheck_fails_when_a_document_file_is_missing(tmp_path):
    d = make_data(tmp_path / "m", missing_file=True)
    r = run("python3", KIT / "dbcheck.py", d / "backup.sqlite", d / "storage")
    assert r.returncode == 1 and "1 of 1 document files missing" in r.stdout


@needs_age
def test_verify_backup_decrypts_checks_and_cleans_up(tmp_path):
    key = tmp_path / "key.txt"
    run("age-keygen", "-o", key)
    recipient = next(x.split(": ")[1] for x in key.read_text().splitlines() if x.startswith("# public key"))
    d = make_data(tmp_path / "data")
    backup = tmp_path / "feelens-SYNTHETIC.tar.age"
    tar = subprocess.Popen(["tar", "-C", d, "-cf", "-", "backup.sqlite", "storage"], stdout=subprocess.PIPE)  # noqa: S607
    subprocess.run(["age", "-r", recipient, "-o", backup], stdin=tar.stdout, check=True)  # noqa: S607
    tar.wait()
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    env = {"PATH": "/usr/local/bin:/usr/bin:/bin", "TMPDIR": str(scratch)}
    r = run(KIT / "verify-backup.sh", backup, key, env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "OK" in r.stdout and "documents: 1 files present" in r.stdout
    assert not any(scratch.iterdir())  # decrypted copy removed
    run("age-keygen", "-o", tmp_path / "other.txt")
    assert run(KIT / "verify-backup.sh", backup, tmp_path / "other.txt").returncode != 0


@needs_age
def test_restore_keeps_live_data_when_the_backup_cannot_be_read(tmp_path):
    kit = tmp_path / "kit"
    shutil.copytree(KIT, kit)
    (kit / "data").mkdir()
    (kit / "data" / "pce.sqlite").write_text("live")
    (kit / "data" / "erased.jsonl").write_text("{}\n")
    calls = tmp_path / "calls"
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(f'#!/bin/sh\necho "$@" >> {calls}\n')
    docker.chmod(0o755)
    env = {"PATH": f"{docker.parent}:/usr/local/bin:/usr/bin:/bin"}
    for name in ("key", "other"):
        run("age-keygen", "-o", tmp_path / name)
    recipient = run("age-keygen", "-y", tmp_path / "key").stdout.strip()
    d = make_data(tmp_path / "src")
    backup = tmp_path / "b.tar.age"
    with subprocess.Popen(
        ["tar", "-C", d, "-cf", "-", "backup.sqlite", "storage"],  # noqa: S607
        stdout=subprocess.PIPE,
    ) as tar:
        subprocess.run(["age", "-r", recipient, "-o", backup], stdin=tar.stdout, check=True)  # noqa: S607

    assert run(kit / "restore.sh", backup, tmp_path / "other", env=env).returncode != 0
    assert (kit / "data" / "pce.sqlite").read_text() == "live" and not calls.exists()  # never stopped
    assert not list(kit.glob("data.*"))

    r = run(kit / "restore.sh", backup, tmp_path / "key", env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert sqlite3.connect(kit / "data" / "pce.sqlite").execute(
        "SELECT count(*) FROM prospect"
    ).fetchone() == (1,)
    did = calls.read_text().splitlines()
    assert "stop" in did[0] and "--replay" in did[1] and "up" in did[2]  # deletions first, then open
    assert next(kit.glob("data.before-restore-*")).joinpath("pce.sqlite").read_text() == "live"

    # PostgreSQL: copied into the empty database before the data folder changes; a refusal changes nothing
    (kit / ".env").write_text("PCE_DATABASE_URL=postgresql://u@db/feelens\n")
    calls.unlink()
    docker.write_text(f'#!/bin/sh\necho "$@" >> {calls}\ncase "$*" in *copy_database*) exit 1;; esac\n')
    before = sorted(x.name for x in kit.iterdir())
    assert run(kit / "restore.sh", backup, tmp_path / "key", env=env).returncode == 1
    did = calls.read_text()
    assert did.startswith("compose stop") and did.rstrip().endswith("up -d feelens")
    assert sorted(x.name for x in kit.iterdir()) == before
    docker.write_text(f'#!/bin/sh\necho "$@" >> {calls}\n')
    calls.unlink()
    assert run(kit / "restore.sh", backup, tmp_path / "key", env=env).returncode == 0
    did = calls.read_text()
    assert did.index("copy_database") < did.index("--replay") < did.index("up -d")
    assert not list((kit / "data").glob("*.sqlite")) and (kit / "data" / "storage").is_dir()


def test_install_schedule_is_idempotent(tmp_path):
    store = tmp_path / "crontab.txt"
    store.write_text("15 4 * * * /usr/bin/other-job\n")
    fake = tmp_path / "crontab"
    fake.write_text(f'#!/bin/sh\nif [ "$1" = "-l" ]; then cat {store}; else cat > {store}; fi\n')
    fake.chmod(0o755)
    for _ in range(2):
        env = {"CRONTAB": str(fake), "PATH": "/usr/bin:/bin"}
        r = run(KIT / "install-schedule.sh", "/mnt/backup/feelens", env=env)
        assert r.returncode == 0, r.stderr
    lines = store.read_text().splitlines()
    assert lines.count(next(x for x in lines if x.endswith("# feelens-backup"))) == 1
    assert sum(x.endswith("# feelens-retention") for x in lines) == 1
    assert "15 4 * * * /usr/bin/other-job" in lines


@needs_age
def test_backup_time_is_written_only_after_a_good_backup(tmp_path):
    kit = tmp_path / "kit"
    shutil.copytree(KIT, kit)
    make_data(kit / "data")
    copy = tmp_path / "copy.sqlite"
    (kit / "data" / "backup.sqlite").rename(copy)
    run("age-keygen", "-o", tmp_path / "key")
    recipient = run("age-keygen", "-y", tmp_path / "key").stdout.strip()
    (kit / ".env").write_text(f"BACKUP_RECIPIENT={recipient}\n")
    docker = tmp_path / "bin" / "docker"
    docker.parent.mkdir()
    docker.write_text(  # runs the container's command here, with the data folder in place of /app/var
        "#!/bin/sh\n"
        f'case "$*" in *sqlite3*) cp {copy} {kit}/data/backup.sqlite;;\n'
        f'*last-backup*) for c; do :; done; sh -c "$(echo "$c" | sed "s#/app/var#{kit}/data#")";; esac\n'
    )
    docker.chmod(0o755)
    env = {"PATH": f"{docker.parent}:/usr/local/bin:/usr/bin:/bin"}
    mark = kit / "data" / "last-backup"

    stored = kit / "data" / "storage" / "demo-firm" / "abc.pdf"
    stored.rename(tmp_path / "abc.pdf")
    assert run(kit / "backup.sh", tmp_path / "out", env=env).returncode == 1 and not mark.exists()
    (tmp_path / "abc.pdf").rename(stored)
    r = run(kit / "backup.sh", tmp_path / "out", env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    assert datetime.now(UTC) - datetime.fromisoformat(mark.read_text().strip()) < timedelta(minutes=1)
