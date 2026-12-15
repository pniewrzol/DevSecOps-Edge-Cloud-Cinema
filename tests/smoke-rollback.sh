#!/usr/bin/env bash
# Simulate a failed /health deployment on Cloud and verify rollback to the healthy image
# preserves PostgreSQL reservations and restores Cloud + Edge availability.
set -euo pipefail

healthy_image="${1:-cinema:ci}"
broken_image="cinema:ci-broken-health-$$"
export POSTGRES_PASSWORD=ci_disposable_password
export CINEMA_CLOUD_URL=http://cloud-api:5000
export CINEMA_CADDY_BIND=127.0.0.1
export CINEMA_WIREGUARD_BIND=127.0.0.2
export CINEMA_EDGE_BIND=127.0.0.1
export CINEMA_EDGE_WIREGUARD_BIND=127.0.0.2
export METRICS_TOKEN
METRICS_TOKEN=$(python -c 'import secrets; print(secrets.token_urlsafe(24))')

cloud_project="cinema-rb-cloud-$$"
edge_project="cinema-rb-edge-$$"
cloud=(docker compose --project-name "$cloud_project" -f deploy/compose.cloud.yaml)
edge=(docker compose --project-name "$edge_project" -f deploy/compose.edge.yaml)
edge_network="${edge_project}_default"
build_dir=$(mktemp -d)

cleanup() {
  result=$?
  if (( result != 0 )); then
    "${cloud[@]}" logs --no-color || true
    "${edge[@]}" logs --no-color || true
  fi
  "${cloud[@]}" down -v || true
  "${edge[@]}" down -v || true
  docker image rm -f "$broken_image" >/dev/null 2>&1 || true
  rm -rf -- "$build_dir"
}
trap cleanup EXIT

cat > "$build_dir/Dockerfile" <<EOF
FROM $healthy_image
CMD ["python", "-c", "from http.server import BaseHTTPRequestHandler, HTTPServer\nclass H(BaseHTTPRequestHandler):\n def do_GET(s): s.send_response(500); s.end_headers(); s.wfile.write(b'{\"status\":\"error\"}')\nHTTPServer(('0.0.0.0', 5000), H).serve_forever()"]
EOF
docker build --tag "$broken_image" "$build_dir" >/dev/null

# 1. Initial healthy deployment (v1) on Cloud and Edge
export CINEMA_IMAGE="$healthy_image" CINEMA_RELEASE="98-1"
"${cloud[@]}" up -d --wait --wait-timeout 120
"${edge[@]}" up -d --wait --wait-timeout 120
cloud_container=$("${cloud[@]}" ps -q app)
docker network connect --alias cloud-api "$edge_network" "$cloud_container"

curl -fsS http://127.0.0.1:5001/api/repertoire |
  python -c 'import json,sys; data=json.load(sys.stdin); assert data["online"] and data["shows"], data'
curl -fsS -H 'Content-Type: application/json' --data '{"seats":["A14"]}' \
  http://127.0.0.1:5000/api/showings/puls-1730/reservations |
  python -c 'import json,sys; assert len(json.load(sys.stdin)["code"]) == 16'

# 2. Attempt faulty deployment (v2) with failing /health; Compose must fail healthcheck
export CINEMA_IMAGE="$broken_image" CINEMA_RELEASE="99-1"
if "${cloud[@]}" up -d --wait --wait-timeout 15; then
  echo "Broken health image unexpectedly passed Compose healthcheck." >&2
  exit 1
fi

# 3. Roll back Cloud to the previous healthy release (v1) and verify continuity
export CINEMA_IMAGE="$healthy_image" CINEMA_RELEASE="98-1"
"${cloud[@]}" up -d --wait --wait-timeout 120
cloud_container=$("${cloud[@]}" ps -q app)
[[ $(docker inspect --format '{{.Config.Image}}' "$cloud_container") == "$healthy_image" ]]
docker network connect --alias cloud-api "$edge_network" "$cloud_container"

curl -fsS http://127.0.0.1:5000/health |
  python -c 'import json,sys; assert json.load(sys.stdin) == {"status": "ok", "role": "cloud"}'
curl -fsS http://127.0.0.1:5001/health |
  python -c 'import json,sys; assert json.load(sys.stdin) == {"status": "ok", "role": "edge"}'
curl -fsS http://127.0.0.1:5001/api/showings/puls-1730/seats |
  python -c 'import json,sys; assert json.load(sys.stdin)["occupied"] == ["A14"]'
curl -fsS -H 'Content-Type: application/json' --data '{"seats":["B1"]}' \
  http://127.0.0.1:5001/api/showings/puls-1730/reservations |
  python -c 'import json,sys; assert len(json.load(sys.stdin)["code"]) == 16'
