#!/usr/bin/env bash
# Install the nightly backup and retention runs in root's crontab, once (SC-11.22). Safe to run again.
#   sudo ./install-schedule.sh /mnt/backup/feelens
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
dest=${1:?"usage: install-schedule.sh <backup folder>"}
CRONTAB=${CRONTAB:-crontab}  # tests point this at a fake
lines="0 2 * * * $here/backup.sh $dest >> /var/log/feelens-backup.log 2>&1 # feelens-backup
0 3 * * * $here/feelens.sh retention >> /var/log/feelens-retention.log 2>&1 # feelens-retention"
current=$($CRONTAB -l 2>/dev/null | grep -v -e '# feelens-backup$' -e '# feelens-retention$' || true)
printf '%s\n%s\n' "$current" "$lines" | sed '/^$/d' | $CRONTAB -
echo "installed:"
$CRONTAB -l | grep -e '# feelens-'
