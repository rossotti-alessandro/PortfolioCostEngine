#!/usr/bin/env bash
# Move the pilot to the latest version, or stay on the old one if the new one does not start (SC-11.34).
#   sudo ./update.sh /mnt/backup/feelens
# Backup, build while FeeLens keeps running, swap, wait until healthy. Any failure puts the previous version
# and the previous database back.
set -euo pipefail
cd "$(dirname "$0")"
if grep -qsE '^PCE_DATABASE_URL="?postgres' .env; then
  echo "this script handles the SQLite file only: for PostgreSQL see docs/app/OPERATIONS.md" >&2
  exit 1
fi
main() {  # a function, so bash has read it all before git replaces this file
  dest=${1:?"usage: update.sh <backup folder>"}
  before=$(git rev-parse HEAD)
  image=$(docker inspect -f '{{.Config.Image}}' "$(docker compose ps -q feelens)")
  ./backup.sh "$dest"
  docker tag "$image" feelens:previous
  git pull -q --ff-only
  if ! docker compose build --pull feelens; then
    git reset -q --keep "$before"
    echo "update FAILED while building; FeeLens still runs the previous version" >&2
    exit 1
  fi
  docker compose stop feelens
  cp -p data/pce.sqlite data/before-update.sqlite  # the new version may change the database layout
  if docker compose up -d --wait --wait-timeout 300; then
    rm -f data/before-update.sqlite
    docker image prune -f >/dev/null
    echo "updated to $(git log -1 --format='%h %s'). Previous version kept as image feelens:previous"
    return
  fi
  docker compose stop feelens
  mv data/before-update.sqlite data/pce.sqlite
  git reset -q --keep "$before"
  docker tag feelens:previous "$image"
  docker compose up -d --no-build --wait --wait-timeout 300
  echo "update FAILED: the new version did not start. The previous version and its data are back" >&2
  exit 1
}
main "$@"
exit
