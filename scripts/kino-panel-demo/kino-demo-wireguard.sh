#!/usr/bin/env bash
# Sterowanie tunelem tylko na VM Edge.
set -euo pipefail

action=${1:-status}
edge_ip=${2:-10.77.10.10}
cloud_peer=${3:-}
unit=wg-quick@wg0.service
if ! ip -o -4 addr show | awk -v edge_ip="$edge_ip" '{ split($4, a, "/"); if (a[1] == edge_ip) edge=1 } END { exit !edge }'; then
    printf 'Nie znaleziono oczekiwanego adresu VM Edge (%s).\n' "$edge_ip" >&2
    exit 1
fi

case "$action" in
    start|stop) sudo -n /usr/bin/systemctl "$action" "$unit" ;;
    status|probe) ;;
    *) exit 2 ;;
esac

state=$(systemctl is-active "$unit" || true)
link=$(ip -o link show dev wg0 2>/dev/null || true)
if [[ $link =~ \<([^\>]+)\> && ,${BASH_REMATCH[1]}, == *,UP,* ]]; then
    interface=up
else
    interface=down
fi
peer=unknown
if [[ $action == probe && $interface == up && -n $cloud_peer ]] && command -v ping >/dev/null; then
    if ping -n -I wg0 -c 1 -W 1 "$cloud_peer" >/dev/null 2>&1; then
        peer=reachable
    else
        peer=no-reply
    fi
fi
printf 'WireGuard: state=%s interface=%s peer=%s\n' "$state" "$interface" "$peer"
