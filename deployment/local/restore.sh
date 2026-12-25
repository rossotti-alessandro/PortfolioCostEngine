#!/usr/bin/env bash
# Restore a backup made by backup.sh. Decrypts and checks it first, while FeeLens keeps running; only a good
# copy replaces ./data. Then deletes again every client erased after the backup was made.
#   ./restore.sh feelens-20261113T020000Z.tar.age /path/to/age-private-key.txt
# With PostgreSQL, first point PCE_DATABASE_URL in .env at an EMPTY database: the old one is never touched.
# Test a backup every quarter with verify-backup.sh: a backup that was never restored is not a backup.
set -euo pipefail
cd "$(dirname "$0")"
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
# This machine's list of deletions, else the copy kept next to the backups.
for ledger in data/erased.jsonl "$(dirname "$file")/feelens-erased.jsonl"; do
  if [ -f "$ledger" ]; then cp "$ledger" "$new/erased.jsonl"; break; fi
done
docker compose stop feelens
if grep -qsE '^PCE_DATABASE_URL="?postgres' .env; then
  # Every row is compared; a database that already holds data is refused and FeeLens comes back as it was.
  docker compose run --rm -T -e PCE_DATA_DIR=/restore -v "$PWD/$new:/restore" feelens sh -c \
    'cd backend && export PCE_COPY_TO="$PCE_DATABASE_URL" PCE_DATABASE_URL=sqlite:////restore/backup.sqlite &&
     exec .venv/bin/python -m pce.copy_database' || { docker compose up -d feelens; exit 1; }
  rm -f "$new"/backup.sqlite*
else
  mv "$new/backup.sqlite" "$new/pce.sqlite"
fi
[ ! -d data ] || mv data "$old"
mv "$new" data
# Before anyone can sign in. A failure here stops the script with FeeLens still off.
[ ! -f data/erased.jsonl ] || docker compose run --rm -T feelens sh -c \
  'cd backend && exec .venv/bin/python -m pce.erasure --replay /app/var/erased.jsonl'
docker compose up -d feelens
echo "restored. Previous data kept in $old: delete it once you have checked the restore."
