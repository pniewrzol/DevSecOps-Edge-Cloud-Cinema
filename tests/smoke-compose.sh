#!/usr/bin/env bash
# Run from the repository root against an image in the local Docker engine.
set -euo pipefail

export CINEMA_IMAGE="${1:-cinema:ci}"
export POSTGRES_PASSWORD=ci_disposable_password
export CINEMA_CLOUD_URL=http://cloud-api:5000
export CINEMA_CADDY_BIND=127.0.0.1
export CINEMA_WIREGUARD_BIND=127.0.0.2
export CINEMA_EDGE_BIND=127.0.0.1
export CINEMA_EDGE_WIREGUARD_BIND=127.0.0.2
export METRICS_TOKEN
METRICS_TOKEN=$(python -c 'import secrets; print(secrets.token_urlsafe(24))')
cloud=(docker compose --project-name "cinema-test-cloud-$$" -f deploy/compose.cloud.yaml)
edge=(docker compose --project-name "cinema-test-edge-$$" -f deploy/compose.edge.yaml)
edge_network="cinema-test-edge-$$_default"

cleanup() {
  result=$?
  if (( result != 0 )); then
    "${cloud[@]}" logs --no-color || true
    "${edge[@]}" logs --no-color || true
  fi
  "${cloud[@]}" down -v || true
  "${edge[@]}" down -v || true
}
trap cleanup EXIT

"${cloud[@]}" up -d --wait --wait-timeout 120
"${edge[@]}" up -d --wait --wait-timeout 120
cloud_container=$("${cloud[@]}" ps -q app)
[[ $(docker inspect --format '{{.Image}}' "$cloud_container") == \
   "$(docker inspect --format '{{.Image}}' "$("${edge[@]}" ps -q app)")" ]]
docker network connect --alias cloud-api "$edge_network" "$cloud_container"

python - <<'PY'
import json
from concurrent.futures import ThreadPoolExecutor
from urllib.error import HTTPError
from urllib.request import Request, urlopen

path = "/api/showings/puls-1730/reservations"
urls = (f"http://127.0.0.1:5000{path}", f"http://127.0.0.1:5001{path}")


def reserve(url):
    request = Request(url, b'{"seats":["A11"]}', {"Content-Type": "application/json"})
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.load(response)
    except HTTPError as error:
        with error:
            return error.code, json.load(error)


with urlopen("http://127.0.0.1:5001/api/repertoire", timeout=10) as response:
    repertoire = json.load(response)
    assert repertoire["online"] and repertoire["shows"], repertoire

with ThreadPoolExecutor(max_workers=2) as executor:
    results = sorted(executor.map(reserve, urls))
assert [status for status, _ in results] == [201, 409], results
assert len(results[0][1]["code"]) == 16, results
assert results[1][1]["occupied"] == ["A11"], results
PY

for metrics_url in http://127.0.0.1:5000/metrics http://127.0.0.2:5001/metrics; do
  unauth_status=$(curl -sS -o /dev/null -w '%{http_code}' "$metrics_url")
  [[ $unauth_status == 401 ]]
  metrics_body=$(curl -fsS -H "Authorization: Bearer $METRICS_TOKEN" "$metrics_url")
  grep -q 'cinema_build_info{' <<< "$metrics_body"
  grep -q 'cinema_http_requests_total{' <<< "$metrics_body"
done

docker network disconnect "$edge_network" "$cloud_container"
"${edge[@]}" rm --stop --force app
"${edge[@]}" up -d --wait --wait-timeout 120
curl -fsS http://127.0.0.1:5001/api/repertoire |
  python -c 'import json,sys; data=json.load(sys.stdin); assert not data["online"] and data["shows"], data'
offline_status=$(curl -sS -o /dev/null -w '%{http_code}' \
  -H 'Content-Type: application/json' --data '{"seats":["A12"]}' \
  http://127.0.0.1:5001/api/showings/puls-1730/reservations)
[[ $offline_status == 503 ]]
curl -fsS -H 'Content-Type: application/json' --data '{"seats":["A13"]}' \
  http://127.0.0.1:5000/api/showings/puls-1730/reservations |
  python -c 'import json,sys; assert len(json.load(sys.stdin)["code"]) == 16'

"${cloud[@]}" down
"${cloud[@]}" up -d --wait --wait-timeout 120
cloud_container=$("${cloud[@]}" ps -q app)
docker network connect --alias cloud-api "$edge_network" "$cloud_container"
curl -fsS http://127.0.0.1:5001/api/showings/puls-1730/seats |
  python -c 'import json,sys; assert json.load(sys.stdin)["occupied"] == ["A11", "A13"]'
curl -fsS -H 'Content-Type: application/json' --data '{"seats":["A12"]}' \
  http://127.0.0.1:5001/api/showings/puls-1730/reservations |
  python -c 'import json,sys; assert len(json.load(sys.stdin)["code"]) == 16'
