#!/usr/bin/env bash
# Encrypted backup of the database and stored documents. Run daily (cron or Task Scheduler).
#   ./backup.sh /path/to/backup/folder
# Needs: docker, python3, age (https://age-encryption.org, BSD-3-Clause) and BACKUP_RECIPIENT in .env.
# Schedule it with install-schedule.sh. A failed run posts to PCE_ALERT_WEBHOOK (if set in .env) and exits 1.
# Keeps 30 days of backups; erased prospects disappear from backups after that, as the DPIA states.
set -euo pipefail
cd "$(dirname "$0")"
dest=${1:?"usage: backup.sh <backup folder>"}
webhook=$(grep -E '^PCE_ALERT_WEBHOOK=' .env | cut -d= -f2- || true)
fail() {
  echo "backup FAILED: $1" >&2
  # The message names the step only: no paths, names or data.
  [ -n "$webhook" ] && curl -fsS -m 10 -H 'Content-Type: application/json' \
    -d "{\"text\": \"FeeLens backup failed: $1\"}" "$webhook" >/dev/null || true
  rm -f data/backup.sqlite "${out:-}.partial"
  exit 1
}
trap 'fail "unexpected error at line $LINENO"' ERR
recipient=$(grep -E '^BACKUP_RECIPIENT=' .env | cut -d= -f2-)
[ -n "$recipient" ] || { echo "set BACKUP_RECIPIENT in .env (age public key)" >&2; exit 1; }
mkdir -p "$dest"
stamp=$(date -u +%Y%m%dT%H%M%SZ)
# Consistent copy of the live database, then documents; nothing unencrypted touches the backup folder.
if grep -qE '^PCE_DATABASE_URL="?postgres' .env; then  # as a SQLite file, so every check below stays the same
  rm -f data/backup.sqlite
  docker compose exec -T -u 10001 feelens sh -c \
    'cd backend && .venv/bin/python -m pce.copy_database --to sqlite:////app/var/backup.sqlite'
else
docker compose exec -T -u 10001 feelens sh -c \
  'cd backend && .venv/bin/python -c "import sqlite3; s=sqlite3.connect(\"/app/var/pce.sqlite\"); d=sqlite3.connect(\"/app/var/backup.sqlite\"); s.backup(d); d.close()"'
fi
mkdir -p data/storage  # empty until the first upload
# SC-11.22: never encrypt and keep a damaged copy; a missing document file fails the run too.
python3 dbcheck.py data/backup.sqlite data/storage || fail "database or document check"
out="$dest/feelens-$stamp.tar.age"
tar -C data -cf - backup.sqlite storage | age -r "$recipient" -o "$out.partial"
mv "$out.partial" "$out"  # a failed run never leaves a file that looks like a good backup
rm -f data/backup.sqlite
# What was deleted since: restore.sh applies it again, also when this machine is lost. Row ids and dates only.
[ ! -f data/erased.jsonl ] || cp data/erased.jsonl "$dest/feelens-erased.jsonl"
find "$dest" -name 'feelens-*.tar.age' -mtime +30 -delete
# The Server page and the late-backup alert read this time.
docker compose exec -T -u 10001 feelens sh -c 'date -u +%Y-%m-%dT%H:%M:%S+00:00 > /app/var/last-backup'
echo "backup written: $out"
