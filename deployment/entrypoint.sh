#!/bin/sh
# Start FeeLens as the unprivileged user "feelens". A data folder made by root (Docker creates bind mounts so,
# and installs before SC-11.34 wrote as root) is handed over once.
set -e
[ "$(id -u)" = 0 ] || exec "$@"
mkdir -p "$PCE_DATA_DIR"
[ "$(stat -c %u "$PCE_DATA_DIR")" = 10001 ] || chown -R 10001:10001 "$PCE_DATA_DIR"
export HOME=/tmp
exec setpriv --reuid=10001 --regid=10001 --clear-groups --no-new-privs "$@"
