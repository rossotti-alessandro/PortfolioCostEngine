#!/usr/bin/env bash
# Move the demo to the latest main and rebuild. Data, users and the password stay.
set -euo pipefail
cd "$(dirname "$0")"
git -C ../.. pull -q --ff-only
docker compose up -d --build
docker image prune -f >/dev/null
echo "Updated to $(git -C ../.. log -1 --format='%h %s')"
