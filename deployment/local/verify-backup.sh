#!/usr/bin/env bash
# Prove a backup restores, without touching the running FeeLens or ./data (SC-11.22). Run every quarter, on
# any machine with age and python3, with the offline private key:
#   ./verify-backup.sh /mnt/backup/feelens/feelens-20261113T020000Z.tar.age /path/to/age-private-key.txt
# Decrypts into a private temporary folder, checks the database and that every stored document is there,
# prints counts, then deletes the folder. Record the date and the result in your operations log.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
file=${1:?"usage: verify-backup.sh <backup.tar.age> <age identity file>"}
key=${2:?"usage: verify-backup.sh <backup.tar.age> <age identity file>"}
tmp=$(mktemp -d)
chmod 700 "$tmp"
trap 'rm -rf "$tmp"' EXIT
age -d -i "$key" "$file" | tar -C "$tmp" -xf -
mkdir -p "$tmp/storage"  # a backup taken before the first upload has no storage folder
echo "backup: $(basename "$file")"
python3 "$here/dbcheck.py" "$tmp/backup.sqlite" "$tmp/storage"
