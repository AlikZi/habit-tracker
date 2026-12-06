#!/bin/sh
# Snapshot the habit store. Keeps 30 daily files.
set -eu
umask 077
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
repo=$(CDPATH= cd -- "$here/.." && pwd)
src_dir=${STREAK_KEEPER_DATA_DIR:-$repo/data}
dest=${STREAK_KEEPER_BACKUP_DIR:-$HOME/.local/share/streak-keeper/backups}
src=$src_dir/data.json
day=$(date +%Y-%m-%d)
mkdir -p "$dest"
chmod 700 "$dest"
gzip -c "$src" > "$dest/$day.json.gz"
chmod 600 "$dest/$day.json.gz"
find "$dest" -maxdepth 1 -type f -name '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].json.gz' | sort | awk '
  { files[++n] = $0 }
  END {
    if (n > 30) for (i = 1; i <= n - 30; i++) print files[i]
  }
' | while IFS= read -r old; do
  rm -f "$old"
done
