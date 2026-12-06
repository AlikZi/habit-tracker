#!/bin/sh
# Install Streak Keeper user units from this checkout. Safe to run again.
set -eu
here=$(CDPATH= cd -- "$(dirname "$0")" && pwd)
repo=$(CDPATH= cd -- "$here/.." && pwd)
unit_dir=${HOME}/.config/systemd/user
esc_repo=$(printf '%s' "$repo" | sed 's/[\\&#]/\\&/g')
mkdir -p "$unit_dir"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
for name in streak-keeper.service streak-keeper-backup.service streak-keeper-backup.timer; do
  sed "s#__REPO__#${esc_repo}#g" "$here/$name" > "$tmp/$name"
  install -m 0644 "$tmp/$name" "$unit_dir/$name"
done
chmod 755 "$here/streak-keeper-serve.py" "$here/streak-keeper-backup.sh"
systemctl --user daemon-reload
systemctl --user enable streak-keeper.service
systemctl --user restart streak-keeper.service
systemctl --user enable --now streak-keeper-backup.timer
echo "streak-keeper.service $(systemctl --user is-active streak-keeper.service) $(systemctl --user is-enabled streak-keeper.service)"
echo "streak-keeper-backup.timer $(systemctl --user is-active streak-keeper-backup.timer) $(systemctl --user is-enabled streak-keeper-backup.timer)"
