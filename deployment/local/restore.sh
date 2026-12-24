#!/usr/bin/env bash
# Restore a backup made by backup.sh. Decrypts and checks it first, while FeeLens keeps running; only a good
# copy replaces ./data. Then deletes again every client erased after the backup was made.
#   ./restore.sh feelens-20261113T020000Z.tar.age /path/to/age-private-key.txt
# Test a backup every quarter with verify-backup.sh: a backup that was never restored is not a backup.
set -euo pipefail
cd "$(dirname "$0")"
if grep -qsE '^PCE_DATABASE_URL="?postgres' .env; then
  echo "this script handles the SQLite file only: for PostgreSQL see docs/app/OPERATIONS.md" >&2
  exit 1
fi
file=${1:?"usage: restore.sh <backup.tar.age> <age identity file>"}
key=${2:?"usage: restore.sh <backup.tar.age> <age identity file>"}
stamp=$(date -u +%Y%m%dT%H%M%SZ)
new="data.restoring-$stamp"
old="data.before-restore-$stamp"
mkdir "$new"
chmod 700 "$new"
trap 'rm -rf "$new"' EXIT  # a wrong key or a damaged file: nothing decrypted stays, ./data is untouched
age -d -i "$key" "$file" | tar -C "$new" -xf -
mkdir -p "$new/storage"
python3 dbcheck.py "$new/backup.sqlite" "$new/storage"
mv "$new/backup.sqlite" "$new/pce.sqlite"
# This machine's list of deletions, else the copy kept next to the backups.
for ledger in data/erased.jsonl "$(dirname "$file")/feelens-erased.jsonl"; do
  if [ -f "$ledger" ]; then cp "$ledger" "$new/erased.jsonl"; break; fi
done
docker compose stop feelens
[ ! -d data ] || mv data "$old"
mv "$new" data
# Before anyone can sign in. A failure here stops the script with FeeLens still off.
[ ! -f data/erased.jsonl ] || docker compose run --rm -T feelens sh -c \
  'cd backend && exec .venv/bin/python -m pce.erasure --replay /app/var/erased.jsonl'
docker compose up -d feelens
echo "restored. Previous data kept in $old: delete it once you have checked the restore."
