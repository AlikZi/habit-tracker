# Streak Keeper deployment

The page is still a single static file. These files add an optional loopback server that stores habits on disk. The installer does not use sudo and does not change any other service.

The server has no login of its own. It listens on `127.0.0.1` only. To open it on your other devices, publish that loopback port with Tailscale Serve or put it behind a reverse proxy you control.

A browser that has never reached the server keeps its own storage when the server is not running. Once a browser has used the server it will not silently switch stores when the server is unreachable; it asks to reconnect instead. A connection that drops during a visit keeps the unsaved changes queued and retries them.

## Layout

| Path | Role |
| --- | --- |
| `deploy/streak-keeper-serve.py` | App and `/api` server |
| `deploy/streak-keeper-backup.sh` | Daily gzip of the habit store |
| `deploy/streak-keeper.service` | User service unit |
| `deploy/streak-keeper-backup.service` | Oneshot backup unit |
| `deploy/streak-keeper-backup.timer` | Daily timer (`OnCalendar=daily`, `Persistent=true`) |
| `deploy/install.sh` | Fills in this checkout path and installs the user units |

## Install

From the checkout:

```sh
./deploy/install.sh
```

The script is safe to run again. It substitutes this checkout for `__REPO__` in the unit files, installs them mode `0644` into `~/.config/systemd/user`, runs `systemctl --user daemon-reload`, enables and restarts `streak-keeper.service`, and enables `streak-keeper-backup.timer`.

The app then listens on `127.0.0.1:8787`. Override the bind with `STREAK_KEEPER_HOST` and `STREAK_KEEPER_PORT` in the unit if you need a different loopback port.

Optional Tailscale Serve, tailnet only:

```sh
tailscale serve --bg --https=8444 http://127.0.0.1:8787
```

## Uninstall

This stops the app and the backup timer. It leaves the habit store and the backup files in place.

```sh
systemctl --user disable --now streak-keeper.service streak-keeper-backup.timer
rm -f ~/.config/systemd/user/streak-keeper.service \
  ~/.config/systemd/user/streak-keeper-backup.service \
  ~/.config/systemd/user/streak-keeper-backup.timer
systemctl --user daemon-reload
```

## Data

The store lives outside the checkout, so `git clean`, a re-clone, or deleting the checkout does not destroy habits. The default directory is `${XDG_DATA_HOME:-~/.local/share}/streak-keeper/data` (`data.json`, mode `600`, directory mode `700`). Set `STREAK_KEEPER_DATA_DIR` to use another directory. Each successful write also leaves the previous file as `data.json.bak` beside it.

## Backups

By default archives go to `${XDG_DATA_HOME:-~/.local/share}/streak-keeper/backups/YYYY-MM-DD.json.gz`. Set `STREAK_KEEPER_BACKUP_DIR` to use another directory. The timer runs once a day and keeps 30 daily files. Older files are deleted. If there is no store yet, the backup exits without failing. The directory is mode `700` and each archive is mode `600`.

## Restore

Stop the service, copy one dated snapshot over `data.json`, then start the service. The paths below are the defaults when `XDG_DATA_HOME` is unset.

```sh
systemctl --user stop streak-keeper.service
gzip -dc ~/.local/share/streak-keeper/backups/YYYY-MM-DD.json.gz > ~/.local/share/streak-keeper/data/data.json
chmod 600 ~/.local/share/streak-keeper/data/data.json
systemctl --user start streak-keeper.service
```

Replace `YYYY-MM-DD` with the snapshot to restore. If `XDG_DATA_HOME`, `STREAK_KEEPER_DATA_DIR`, or `STREAK_KEEPER_BACKUP_DIR` is set, use those directories instead.
