#!/usr/bin/env bash
# Wybiera tylko kontener app z projektu Compose kina na bieżącej VM.
set -euo pipefail

if (( $# < 1 || $# > 2 )); then
    printf 'Użycie: %s cloud|edge [status|stop|start|anomaly-window|traffic|repertoire-online|verify-401]\n' "$0" >&2
    exit 2
fi
case "$1" in
    cloud|edge) project="cinema-$1" ;;
    *) printf 'Wybierz cloud albo edge.\n' >&2; exit 2 ;;
esac
case "${2:-status}" in
    status|stop|start|anomaly-window|traffic|repertoire-online|verify-401) action=${2:-status} ;;
    *) printf 'Nieznana akcja demonstracyjna.\n' >&2; exit 2 ;;
esac

# Ten sam plik blokady, którego używa deploy/release.sh.
if [[ "$action" == start || "$action" == stop || "$action" == anomaly-window ]]; then
    exec 9>/opt/cinema/.deploy.lock
    flock -n 9 || { printf 'Trwa wdrożenie lub inna operacja na VM.\n' >&2; exit 1; }
fi

ids=$(docker ps -aq \
    --filter "label=com.docker.compose.project=$project" \
    --filter 'label=com.docker.compose.service=app')

if [[ ! "$ids" =~ ^[0-9a-f]{12,64}$ ]]; then
    printf 'Oczekiwano jednego kontenera app dla %s na tej VM. Sprawdź docker ps -a.\n' "$project" >&2
    exit 1
fi

case "$action" in
    repertoire-online|traffic|verify-401)
        if [[ "$action" == verify-401 ]]; then
            [[ "$project" == cinema-cloud ]] || exit 2
        else
            [[ "$project" == cinema-edge ]] || exit 2
        fi
        # The app listens on 5000 inside both containers, independently of VM ports.
        docker exec -i "$ids" python - "$action" <<'PYCODE'
import json
import re
import sys
import time
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


opener = build_opener(ProxyHandler({}), NoRedirect())


def get(path, read_json=False):
    try:
        try:
            response = opener.open("http://127.0.0.1:5000" + path, timeout=4)
        except HTTPError as error:
            response = error
        with response:
            data = json.loads(response.read(65536)) if read_json and response.code == 200 else {}
            return response.code, data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return None, {}


action = sys.argv[1]
if action == "verify-401":
    code, _ = get("/metrics")
    if code != 401:
        raise SystemExit(f"Cloud /metrics: {code or 'brak odpowiedzi'}. Oczekiwano HTTP 401.")
    print("Cloud /metrics zwróciło 401 bez tokenu. Licznik w Grafanie odświeży się po kolejnym odczycie metryk.")
    raise SystemExit(0)

code, data = get("/api/repertoire", read_json=True)
shows = data.get("shows")
if code != 200 or not isinstance(shows, list):
    raise SystemExit("Nie udało się odczytać repertuaru kiosku.")

if action == "repertoire-online":
    if data.get("online") is not True:
        raise SystemExit("Kiosk nie potwierdził dostępu do repertuaru Cloud.")
    print("Kiosk pobiera repertuar z Cloud (online: true).")
    raise SystemExit(0)

show_id = next((
    show["id"] for show in shows
    if isinstance(show, dict) and isinstance(show.get("id"), str)
    and re.fullmatch(r"[a-z0-9][a-z0-9-]{0,31}", show["id"])
), None)
if show_id is None:
    raise SystemExit("Brak seansu w repertuarze kiosku. Odśwież go przed próbą.")

count = 0
deadline = time.monotonic() + 45
while time.monotonic() < deadline:
    status, _ = get(f"/api/showings/{show_id}/seats")
    if status == 503:
        count += 1
    time.sleep(1)
print(f"Seans testowy: {show_id}.")
print(f"Odpowiedzi 503 z kiosku: {count}.")
raise SystemExit(0 if count else 1)
PYCODE
        exit 0
        ;;
    anomaly-window)
        [[ "$project" == cinema-cloud ]] || exit 2
        [[ $(docker inspect --format '{{.State.Health.Status}}' "$ids") == healthy ]] ||
            { printf 'Cloud musi być zdrowy przed próbą.\n' >&2; exit 1; }
        [[ $(loginctl show-user "$(id -un)" -p Linger --value) == yes ]] ||
            { printf 'Włącz linger konta na Cloud, aby timer przeżył rozłączenie SSH.\n' >&2; exit 1; }
        timer="cinema-demo-recovery-$$"
        systemd-run --user --quiet --unit="$timer" --on-active=100s \
            --timer-property=AccuracySec=1s /usr/bin/docker start "$ids"
        restore() {
            local result=$?
            trap - EXIT
            if docker start "$ids" >/dev/null; then
                systemctl --user stop "$timer.timer" 2>/dev/null || true
                printf 'Cloud został uruchomiony ponownie.\n'
            else
                printf 'Nie udało się uruchomić Cloud. Sprawdź timer awaryjny i stan kontenera.\n' >&2
                return 1
            fi
            return "$result"
        }
        trap restore EXIT
        trap 'exit 130' INT
        trap 'exit 143' TERM
        trap 'exit 129' HUP
        docker stop --time 5 "$ids" >/dev/null
        sleep 65
        ;;
    stop)
        printf 'Zatrzymuję tylko aplikację %s. Aby wrócić: bash %s %s start\n' "$project" "$0" "$1"
        docker stop "$ids" >/dev/null
        ;;
    start)
        docker start "$ids" >/dev/null
        ;;
esac

docker inspect --format '{{.Name}} | stan={{.State.Status}}{{if .State.Health}} | health={{.State.Health.Status}}{{end}} | obraz={{.Config.Image}}' "$ids"
