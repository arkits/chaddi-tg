#!/bin/bash
# backup-db.sh - dump the prod chaddi_tg database over ssh to this machine.
#
# Usage: scripts/backup-db.sh [backup-dir]
#
#   BACKUP_HOST  ssh target           (default: arkits@agnee)
#   BACKUP_DIR   where dumps are kept (default: ~/backups/chaddi-tg, or $1)
#   BACKUP_KEEP  dumps to keep        (default: 7)
#   PG_RESTORE   pg_restore to verify the dump with (default: newest found).
#                It must be at least as new as the server's pg_dump.
#
# The dump is pg_dump's custom format, streamed straight over ssh (nothing is
# written on the server). Restore with:
#   pg_restore --no-owner -d <db> <file>.dump

set -euo pipefail

BACKUP_HOST="${BACKUP_HOST:-arkits@agnee}"
BACKUP_DIR="${1:-${BACKUP_DIR:-$HOME/backups/chaddi-tg}}"
BACKUP_KEEP="${BACKUP_KEEP:-7}"
REMOTE_APP_DIR="/opt/software/chaddi-tg"

# Pick the newest pg_restore around - an older one can't read newer dump headers
find_pg_restore() {
    local best="" best_version=0 candidate version
    for candidate in \
        "$(command -v pg_restore || true)" \
        /Applications/Postgres.app/Contents/Versions/*/bin/pg_restore \
        /opt/homebrew/opt/postgresql*/bin/pg_restore \
        /usr/lib/postgresql/*/bin/pg_restore; do
        [[ -x "$candidate" ]] || continue
        version="$("$candidate" --version | grep -oE '[0-9]+' | head -1)"
        if ((version > best_version)); then
            best="$candidate" best_version="$version"
        fi
    done
    echo "$best"
}

PG_RESTORE="${PG_RESTORE:-$(find_pg_restore)}"
if [[ -z "$PG_RESTORE" ]]; then
    echo "ERROR: pg_restore not found - needed to verify the dump (set PG_RESTORE)"
    exit 4
fi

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
if ! "$PG_RESTORE" --list "$partial" >/dev/null; then
    echo "ERROR: dump failed verification with $PG_RESTORE - not keeping it"
    exit 5
fi
tables="$("$PG_RESTORE" --list "$partial" | grep -c "TABLE DATA" || true)"

mv "$partial" "$target"
trap - EXIT

size="$(du -h "$target" | cut -f1)"
echo ">>> done in $((SECONDS - start))s - $target ($size, $tables tables)"

# Keep the newest $BACKUP_KEEP dumps
ls -1t "$BACKUP_DIR"/chaddi_tg-*.dump 2>/dev/null | tail -n +"$((BACKUP_KEEP + 1))" | while read -r old; do
    echo ">>> removing old backup $old"
    rm -f "$old"
done
