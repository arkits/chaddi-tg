#!/bin/bash
# backup-db.sh - dump the prod chaddi_tg database over ssh to this machine.
#
# Usage: scripts/backup-db.sh [backup-dir]
#
#   BACKUP_HOST  ssh target           (default: arkits@agnee)
#   BACKUP_DIR   where dumps are kept (default: ~/backups/chaddi-tg, or $1)
#   BACKUP_KEEP  dumps to keep        (default: 7)
#
# The dump is pg_dump's custom format, streamed straight over ssh (nothing is
# written on the server). Restore with:
#   pg_restore --no-owner -d <db> <file>.dump

set -euo pipefail

BACKUP_HOST="${BACKUP_HOST:-arkits@agnee}"
BACKUP_DIR="${1:-${BACKUP_DIR:-$HOME/backups/chaddi-tg}}"
BACKUP_KEEP="${BACKUP_KEEP:-7}"
REMOTE_APP_DIR="/opt/software/chaddi-tg"

mkdir -p "$BACKUP_DIR"

timestamp="$(date +%Y%m%d-%H%M%S)"
target="$BACKUP_DIR/chaddi_tg-$timestamp.dump"
partial="$target.partial"
trap 'rm -f "$partial"' EXIT

echo ">>> dumping chaddi_tg from $BACKUP_HOST to $target"
start=$SECONDS

# The DB credentials live in the app's config on the server - read them there
# so the password never crosses the wire or lands in shell history.
# shellcheck disable=SC2016
ssh -o ServerAliveInterval=30 -o ServerAliveCountMax=10 "$BACKUP_HOST" '
    set -euo pipefail
    cd '"$REMOTE_APP_DIR"'
    eval "$(.venv/bin/python - <<"PY"
import configparser, shlex
c = configparser.ConfigParser()
c.read("src/config/dev.ini")
db = c["DB"]
print("export PGUSER=%s PGPASSWORD=%s PGHOST=%s" % tuple(
    shlex.quote(db[k]) for k in ("USER", "PASSWORD", "HOST")))
PY
)"
    exec pg_dump --format=custom --compress=6 --no-owner chaddi_tg
' >"$partial"

# A truncated stream fails here rather than leaving a broken "backup" behind
pg_restore --list "$partial" >/dev/null

mv "$partial" "$target"
trap - EXIT

size="$(du -h "$target" | cut -f1)"
echo ">>> done in $((SECONDS - start))s - $target ($size)"

# Keep the newest $BACKUP_KEEP dumps
ls -1t "$BACKUP_DIR"/chaddi_tg-*.dump 2>/dev/null | tail -n +"$((BACKUP_KEEP + 1))" | while read -r old; do
    echo ">>> removing old backup $old"
    rm -f "$old"
done
