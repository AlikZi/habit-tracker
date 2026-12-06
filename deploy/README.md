# Streak Keeper deployment

The page is still a single static file. These files add an optional loopback server that stores habits on disk. The installer does not use sudo and does not change any other service.

The server has no login of its own. It listens on `127.0.0.1` only. To open it on your other devices, publish that loopback port with Tailscale Serve or put it behind a reverse proxy you control.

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

By default the store is `data/` inside the checkout (`data/data.json`). Set `STREAK_KEEPER_DATA_DIR` to keep it somewhere else. The directory is mode `700` and the file is mode `600`. Each successful write also leaves the previous file as `data.json.bak` in that directory.

## Backups

By default archives go to `~/.local/share/streak-keeper/backups/YYYY-MM-DD.json.gz`. Set `STREAK_KEEPER_BACKUP_DIR` to use another directory. The timer runs once a day and keeps 30 daily files. Older files are deleted. The directory is mode `700` and each archive is mode `600`.

## Restore

Stop the service, copy one dated snapshot over `data.json`, then start the service. The paths below are the defaults.

```sh
systemctl --user stop streak-keeper.service
gzip -dc ~/.local/share/streak-keeper/backups/YYYY-MM-DD.json.gz > data/data.json
chmod 600 data/data.json
systemctl --user start streak-keeper.service
```

Replace `YYYY-MM-DD` with the snapshot to restore. Run the commands from the checkout, or use your `STREAK_KEEPER_DATA_DIR` and `STREAK_KEEPER_BACKUP_DIR` if you set them.
