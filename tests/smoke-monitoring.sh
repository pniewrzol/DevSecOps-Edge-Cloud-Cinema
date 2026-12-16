#!/usr/bin/env bash
# Run from the repository root with ports 3000 and 9090 free.
set -euo pipefail

temp_dir=$(mktemp -d)
export METRICS_TOKEN_FILE="$temp_dir/metrics_token"
export CINEMA_DEPLOY_EVENTS_DIR="$temp_dir/events"
mkdir -m 0755 "$CINEMA_DEPLOY_EVENTS_DIR"
printf '%s deploy_started 42-1 42 1\n' "$(date -u +%s)" > "$CINEMA_DEPLOY_EVENTS_DIR/events"
chmod 0444 "$CINEMA_DEPLOY_EVENTS_DIR/events"
export GRAFANA_ADMIN_USER=cinema_test
export GRAFANA_ADMIN_PASSWORD
GRAFANA_ADMIN_PASSWORD=$(python -c 'import secrets; print(secrets.token_urlsafe(24))')
export MONITORING_PROMETHEUS_BIND=127.0.0.1 MONITORING_GRAFANA_BIND=127.0.0.1
# The exporter probes its own loopback in this isolated test project.
export MONITORING_EDGE_WG_HOST=127.0.0.1
python -c 'import secrets; print(secrets.token_urlsafe(24), end="")' > "$METRICS_TOKEN_FILE"
# Disposable fixture. The real deployment restricts reading to the service UID.
chmod 0444 "$METRICS_TOKEN_FILE"
monitoring=(docker compose --project-name "cinema-test-monitoring-$$" -f deploy/compose.monitoring.yaml)

cleanup() {
  result=$?
  if (( result != 0 )); then
    "${monitoring[@]}" logs --no-color || true
  fi
  "${monitoring[@]}" down -v || true
  rm -f -- "$METRICS_TOKEN_FILE"
  rm -f -- "$CINEMA_DEPLOY_EVENTS_DIR/events"
  rmdir -- "$CINEMA_DEPLOY_EVENTS_DIR"
  rmdir -- "$temp_dir"
}
trap cleanup EXIT

"${monitoring[@]}" up -d --build --wait --wait-timeout 120
"${monitoring[@]}" exec -T prometheus promtool check config /etc/prometheus/prometheus.yml
"${monitoring[@]}" exec -T prometheus sh -c 'cat >/tmp/alert-test.yml && promtool test rules /tmp/alert-test.yml' <<'YAML'
rule_files:
  - /etc/prometheus/alerts.yml
evaluation_interval: 15s
tests:
  - interval: 15s
    input_series:
      - series: 'up{job="cinema-edge",instance="edge"}'
        values: '1 0 0 0'
    alert_rule_test:
      - eval_time: 15s
        alertname: EdgeMetricsUnavailable
        exp_alerts: []
      - eval_time: 45s
        alertname: EdgeMetricsUnavailable
        exp_alerts:
          - exp_labels:
              instance: edge
              job: cinema-edge
              severity: critical
              category: availability
            exp_annotations:
              summary: "Brak odczytu metryk z kiosku Edge"
              description: "Prometheus na Cloud nie pobiera metryk z węzła Edge przez tunel WireGuard od co najmniej 30s."
YAML

# The sample can only appear after Prometheus authenticates to the running exporter.
"${monitoring[@]}" exec -T ai-exporter python - <<'PY'
import json
import time
from urllib.parse import urlencode
from urllib.request import urlopen

query = urlencode({"query": 'cinema_ai_model_info or probe_success{job="cinema-wireguard"} or cinema_deploy_event_timestamp_seconds'})
url = f"http://prometheus:9090/api/v1/query?{query}"
for _ in range(25):
    with urlopen(url, timeout=4) as response:
        rows = json.load(response)["data"]["result"]
    ai_ready = any(row["metric"].get("algorithm") == "isolation_forest" for row in rows)
    ping_ready = any(
        row["metric"].get("__name__") == "probe_success" and row["value"][1] == "1"
        for row in rows
    )
    event_ready = any(
        row["metric"].get("event") == "deploy_started" and row["metric"].get("run_id") == "42"
        for row in rows
    )
    if ai_ready and ping_ready and event_ready:
        break
    time.sleep(2)
else:
    raise SystemExit("Brak metryk modelu AI, zdarzenia wdrożenia lub udanego pomiaru ICMP.")
PY

curl -fsS --noproxy 127.0.0.1 --user "$GRAFANA_ADMIN_USER:$GRAFANA_ADMIN_PASSWORD" \
  http://127.0.0.1:3000/api/dashboards/uid/cinema-devsecops-m4 |
  python -c 'import json,sys; assert json.load(sys.stdin)["dashboard"]["uid"] == "cinema-devsecops-m4"'
