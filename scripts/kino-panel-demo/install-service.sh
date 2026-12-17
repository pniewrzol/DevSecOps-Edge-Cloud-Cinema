#!/usr/bin/env bash
# Uruchom jako użytkownik panelu na VM Runner.
set -euo pipefail

panel_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)
service_dir="$HOME/kino-panel-demo"
service=kino-panel-demo.service

test -f "$panel_dir/panel.py"
if [[ ! -e "$service_dir" && ! -L "$service_dir" ]]; then
    ln -sT -- "$panel_dir" "$service_dir"
fi
if [[ ! "$panel_dir" -ef "$service_dir" ]]; then
    printf '%s wskazuje na inny katalog. Sprawdź tę ścieżkę przed instalacją.\n' "$service_dir" >&2
    exit 1
fi

install -Dm644 "$panel_dir/$service" "$HOME/.config/systemd/user/$service"
sudo loginctl enable-linger "$(id -un)"
systemctl --user daemon-reload
systemctl --user enable "$service"
systemctl --user restart "$service"
