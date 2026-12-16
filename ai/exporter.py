"""Authenticated Prometheus exporter for local AI anomaly detection.

Security properties:
- Fail-closed Bearer authentication on /metrics using constant-time comparison.
- Binds to 127.0.0.1 by default (internal Cloud VM only, never public).
- Loads trained model exclusively from safe JSON (no pickle / CWE-502).
- Optional OpenRouter explanation strictly disabled unless OPENROUTER_API_KEY is set at runtime;
  local detection never depends on external API availability.
"""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import threading
import time
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

from ai.dataset import baseline_predict
from ai.evaluate import run_evaluation
from ai.isolation_forest import IsolationForest

SAFE_LABEL_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
DEPLOY_EVENT_RE = re.compile(
    r"([0-9]{10}) (deploy_started|rollback_completed) ([0-9]+-[0-9]+) ([0-9]+) ([0-9]+)"
)
ALLOWED_OPENROUTER_HOST = "openrouter.ai"
DEFAULT_OPENROUTER_MODEL = "deepseek/deepseek-v4-flash"
OPENROUTER_SUMMARY_INTERVAL_SECONDS = 15 * 60

logger = logging.getLogger("cinema.ai")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    logger.addHandler(_handler)
logger.setLevel(logging.INFO)


def _safe_label(value: Any, default: str = "unknown") -> str:
    if isinstance(value, str) and SAFE_LABEL_RE.fullmatch(value):
        return value
    return default


def deploy_event_metrics(path: Path) -> list[str]:
    try:
        with path.open(encoding="utf-8", errors="replace") as events:
            recent = deque(events, maxlen=128)
    except FileNotFoundError:
        return []
    except OSError as exc:
        _emit_log(logging.WARNING, "deploy_events_unavailable", reason=type(exc).__name__)
        return []

    timestamps = {}
    for line in recent:
        match = DEPLOY_EVENT_RE.fullmatch(line.rstrip("\n"))
        if match:
            timestamp, event, release, run, attempt = match.groups()
            timestamps[event, release, run, attempt] = timestamp
    return [
        f'cinema_deploy_event_timestamp_seconds{{event="{event}",release="{release}",'
        f'run_id="{run}",attempt="{attempt}"}} {timestamp}'
        for (event, release, run, attempt), timestamp in timestamps.items()
    ]


def _emit_log(level: int, event: str, **fields: Any) -> None:
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "event": event,
        **fields,
    }
    logger.log(level, json.dumps(payload, separators=(",", ":"), sort_keys=True))


def optional_openrouter_summary(
    role: str,
    release_id: str,
    p95_ms: float,
    error_rate_5xx: float,
    request_count: float,
    score: float,
    api_key: str | None = None,
    model_name: str = DEFAULT_OPENROUTER_MODEL,
    timeout: float = 4.0,
) -> str | None:
    """Optional alert summary via OpenRouter using ONLY aggregated metrics (no PII/secrets).

    Always fails gracefully to None so local anomaly detection keeps working offline.
    """
    token = api_key if api_key is not None else os.getenv("OPENROUTER_API_KEY")
    if not token:
        return None

    endpoint = "https://openrouter.ai/api/v1/chat/completions"
    parsed = urlparse(endpoint)
    if parsed.scheme != "https" or parsed.hostname != ALLOWED_OPENROUTER_HOST:
        return None

    prompt = (
        f"Krótki opis alertu DevSecOps (max 2 zdania, po polsku): "
        f"węzeł={_safe_label(role)}, wydanie={_safe_label(release_id)}, "
        f"p95={p95_ms:.1f}ms, 5xx={error_rate_5xx * 100:.2f}%, "
        f"żądania={request_count:.0f}/min, anomaly_score={score:.3f}."
    )
    payload: dict[str, Any] = {
        "model": model_name,
        "max_tokens": 120,
        "messages": [{"role": "user", "content": prompt}],
    }
    if model_name == DEFAULT_OPENROUTER_MODEL:
        payload["reasoning"] = {"enabled": False}
    req = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(req, timeout=timeout) as resp:  # nosec B310 - fixed HTTPS allowlisted URL
            data = json.loads(resp.read().decode("utf-8"))
        content = data["choices"][0]["message"]["content"]
        if isinstance(content, str):
            plain_text = " ".join(content.split())
            return "".join(char for char in plain_text if char.isprintable())[:400] or None
        return None
    except (URLError, HTTPError, TimeoutError, KeyError, IndexError, ValueError, OSError):
        _emit_log(logging.WARNING, "openrouter_unavailable", role=_safe_label(role))
        return None


def _query_prometheus(prometheus_url: str, promql: str, timeout: float = 3.0) -> list[dict[str, Any]]:
    parsed = urlparse(prometheus_url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Invalid PROMETHEUS_URL.")
    url = f"{prometheus_url.rstrip('/')}/api/v1/query?{urlencode({'query': promql})}"
    req = Request(url, method="GET")
    with urlopen(req, timeout=timeout) as resp:  # nosec B310 - operator-configured internal Prometheus URL
        payload = json.loads(resp.read().decode("utf-8"))
    if payload.get("status") != "success":
        return []
    return list(payload.get("data", {}).get("result", []))


class AIState:
    def __init__(self, model: IsolationForest) -> None:
        self._lock = threading.Lock()
        self.model = model
        self.roles: dict[str, dict[str, Any]] = {
            "cloud": self._default_role_state(),
            "edge": self._default_role_state(),
        }
        self.openrouter_model = os.getenv("OPENROUTER_MODEL", "").strip() or DEFAULT_OPENROUTER_MODEL
        self._last_summary_attempt: dict[str, float] = {}
        self._latest_summaries: dict[str, tuple[str, float]] = {}
        self.auth_failures = 0
        self.last_evaluated_ts = 0.0
        events_path = os.getenv("CINEMA_DEPLOY_EVENTS_FILE")
        self.deploy_events_file = Path(events_path) if events_path else None

    @staticmethod
    def _default_role_state() -> dict[str, Any]:
        return {
            "p95_ms": 0.0,
            "error_rate_5xx": 0.0,
            "request_count": 0.0,
            "score": 0.0,
            "anomaly": 0,
            "baseline_alert": 0,
            "summary": None,
        }

    def evaluate_window(
        self,
        role: str,
        p95_ms: float,
        error_rate_5xx: float,
        request_count: float,
        release_id: str | None = None,
    ) -> dict[str, Any]:
        safe_role = _safe_label(role, "cloud")
        if request_count <= 0:
            score = 0.0
            anomaly = 0
            baseline = 0
        else:
            score = self.model.score_point((p95_ms, error_rate_5xx, request_count))
            anomaly = 1 if score >= self.model.threshold else 0
            baseline = baseline_predict(p95_ms, error_rate_5xx)

        summary = None
        if anomaly == 1:
            if self._can_request_summary(safe_role):
                summary = optional_openrouter_summary(
                    role=safe_role,
                    release_id=release_id or "local",
                    p95_ms=p95_ms,
                    error_rate_5xx=error_rate_5xx,
                    request_count=request_count,
                    score=score,
                    model_name=self.openrouter_model,
                )
            _emit_log(
                logging.WARNING,
                "ai_anomaly_detected",
                role=safe_role,
                release=_safe_label(release_id or "local", "local"),
                p95_ms=round(p95_ms, 2),
                error_rate_5xx=round(error_rate_5xx, 4),
                request_count=round(request_count, 2),
                anomaly_score=score,
                baseline_alert=baseline,
            )

        state = {
            "p95_ms": round(p95_ms, 2),
            "error_rate_5xx": round(error_rate_5xx, 4),
            "request_count": round(request_count, 2),
            "score": score,
            "anomaly": anomaly,
            "baseline_alert": baseline,
            "summary": summary,
        }
        with self._lock:
            self.roles[safe_role] = state
            self.last_evaluated_ts = time.time()
            if summary:
                self._latest_summaries[safe_role] = (summary, self.last_evaluated_ts)
        return state

    def _can_request_summary(self, role: str) -> bool:
        if role not in ("cloud", "edge") or not os.getenv("OPENROUTER_API_KEY", "").strip():
            return False
        now = time.monotonic()
        with self._lock:
            last_attempt = self._last_summary_attempt.get(role)
            if last_attempt is not None and now - last_attempt < OPENROUTER_SUMMARY_INTERVAL_SECONDS:
                return False
            self._last_summary_attempt[role] = now
            return True

    def record_auth_failure(self) -> None:
        with self._lock:
            self.auth_failures += 1

    def render_prometheus(self) -> str:
        with self._lock:
            roles_snapshot = {k: dict(v) for k, v in self.roles.items()}
            auth_failures = self.auth_failures
            threshold = self.model.threshold
            last_ts = self.last_evaluated_ts
            summaries = self._latest_summaries.copy()

        overall_anomaly = 1 if any(r["anomaly"] == 1 for r in roles_snapshot.values()) else 0
        overall_score = max((r["score"] for r in roles_snapshot.values()), default=0.0)

        lines = [
            "# HELP cinema_ai_model_info Active Isolation Forest model configuration.",
            "# TYPE cinema_ai_model_info gauge",
            f'cinema_ai_model_info{{algorithm="isolation_forest",threshold="{threshold:.6f}"}} 1',
            "# HELP cinema_ai_anomaly_detected Overall Isolation Forest anomaly flag (1=anomaly, 0=normal).",
            "# TYPE cinema_ai_anomaly_detected gauge",
            f"cinema_ai_anomaly_detected {overall_anomaly}",
            "# HELP cinema_ai_anomaly_score Maximum Isolation Forest anomaly score across nodes.",
            "# TYPE cinema_ai_anomaly_score gauge",
            f"cinema_ai_anomaly_score {overall_score:.6f}",
            "# HELP cinema_ai_node_anomaly_detected Per-node Isolation Forest anomaly flag.",
            "# TYPE cinema_ai_node_anomaly_detected gauge",
        ]
        for role_name, data in sorted(roles_snapshot.items()):
            lines.append(f'cinema_ai_node_anomaly_detected{{target_role="{role_name}"}} {data["anomaly"]}')

        lines.extend([
            "# HELP cinema_ai_node_anomaly_score Per-node Isolation Forest anomaly score.",
            "# TYPE cinema_ai_node_anomaly_score gauge",
        ])
        for role_name, data in sorted(roles_snapshot.items()):
            lines.append(f'cinema_ai_node_anomaly_score{{target_role="{role_name}"}} {data["score"]:.6f}')

        lines.extend([
            "# HELP cinema_ai_baseline_alert Per-node frozen baseline rule alert (p95>500ms or 5xx>5%).",
            "# TYPE cinema_ai_baseline_alert gauge",
        ])
        for role_name, data in sorted(roles_snapshot.items()):
            lines.append(f'cinema_ai_baseline_alert{{target_role="{role_name}"}} {data["baseline_alert"]}')

        lines.extend([
            "# HELP cinema_ai_last_evaluation_timestamp_seconds Unix timestamp of last AI evaluation cycle.",
            "# TYPE cinema_ai_last_evaluation_timestamp_seconds gauge",
            f"cinema_ai_last_evaluation_timestamp_seconds {last_ts:.3f}",
            "# HELP cinema_ai_metrics_auth_failures_total Unauthorized attempts to read AI /metrics.",
            "# TYPE cinema_ai_metrics_auth_failures_total counter",
            f"cinema_ai_metrics_auth_failures_total {auth_failures}",
        ])
        if summaries:
            lines.extend([
                "# HELP cinema_ai_latest_summary_timestamp_seconds Time of the last generated summary per node.",
                "# TYPE cinema_ai_latest_summary_timestamp_seconds gauge",
            ])
            model_label = json.dumps(self.openrouter_model, ensure_ascii=False)
            for role, (summary, timestamp) in sorted(summaries.items()):
                summary_label = json.dumps(summary, ensure_ascii=False)
                lines.append(
                    f'cinema_ai_latest_summary_timestamp_seconds{{target_role="{role}",'
                    f'model={model_label},summary={summary_label}}} {timestamp:.3f}'
                )
        if self.deploy_events_file is not None:
            lines.extend([
                "# HELP cinema_deploy_event_timestamp_seconds Time of a CI deployment or verified rollback.",
                "# TYPE cinema_deploy_event_timestamp_seconds gauge",
                *deploy_event_metrics(self.deploy_events_file),
            ])
        return "\n".join(lines) + "\n"


def _load_metrics_token() -> str | None:
    token_file = os.getenv("METRICS_TOKEN_FILE")
    if token_file and Path(token_file).is_file():
        return Path(token_file).read_text(encoding="utf-8").strip()
    token = os.getenv("METRICS_TOKEN")
    return token.strip() if token else None


def _is_authorized(auth_header: str, expected_token: str | None) -> bool:
    if not expected_token or not auth_header.startswith("Bearer "):
        return False
    provided = auth_header[7:]
    if not provided:
        return False
    return secrets.compare_digest(provided, expected_token)


def poll_prometheus_once(prometheus_url: str, state: AIState) -> None:
    """Fetch live 2-minute window features from Prometheus and score Cloud & Edge."""
    p95_res = _query_prometheus(
        prometheus_url,
        "1000 * histogram_quantile(0.95, sum by (role, le) (rate(cinema_http_request_duration_seconds_bucket[2m])))",
    )
    err_res = _query_prometheus(
        prometheus_url,
        'sum by (role) (rate(cinema_http_requests_total{status_class="5xx"}[2m])) / '
        'clamp_min(sum by (role) (rate(cinema_http_requests_total[2m])), 1e-9)',
    )
    cnt_res = _query_prometheus(
        prometheus_url,
        "sum by (role) (increase(cinema_http_requests_total[1m]))",
    )
    build_res = _query_prometheus(prometheus_url, "cinema_build_info")

    def _to_role_map(rows: list[dict[str, Any]]) -> dict[str, float]:
        out: dict[str, float] = {}
        for item in rows:
            role = item.get("metric", {}).get("role")
            try:
                val = float(item["value"][1])
            except (KeyError, IndexError, ValueError, TypeError):
                continue
            if role and val == val:  # ignore NaN
                out[role] = val
        return out

    p95_map = _to_role_map(p95_res)
    err_map = _to_role_map(err_res)
    cnt_map = _to_role_map(cnt_res)

    releases = {
        row["metric"]["role"]: row["metric"]["release"]
        for row in build_res
        if row.get("metric", {}).get("role") and row["metric"].get("release")
    }

    for role in ("cloud", "edge"):
        state.evaluate_window(
            role=role,
            p95_ms=p95_map.get(role, 0.0),
            error_rate_5xx=err_map.get(role, 0.0),
            request_count=cnt_map.get(role, 0.0),
            release_id=releases.get(role),
        )


def make_handler(state: AIState, token_provider=None):
    get_token = token_provider or _load_metrics_token

    class MetricsHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(self, status: int, payload: dict[str, Any], headers: dict[str, str] | None = None) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Length", str(len(body)))
            if headers:
                for k, v in headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            path = urlparse(self.path).path
            if path == "/health":
                self._send_json(200, {"status": "ok", "role": "ai"})
                return

            if path == "/metrics":
                if not _is_authorized(self.headers.get("Authorization", ""), get_token()):
                    state.record_auth_failure()
                    _emit_log(
                        logging.WARNING,
                        "ai_metrics_auth_denied",
                        route="/metrics",
                        status_code=401,
                    )
                    self._send_json(401, {"error": "Brak autoryzacji."}, {"WWW-Authenticate": "Bearer"})
                    return
                payload = state.render_prometheus().encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return

            self._send_json(404, {"error": "Not found"})

    return MetricsHandler


def load_or_train_model(model_path: Path) -> IsolationForest:
    if model_path.is_file():
        return IsolationForest.load_json(model_path)
    run_evaluation(output_dir=model_path.parent)
    return IsolationForest.load_json(model_path)


def main() -> None:
    bind_host = os.getenv("AI_EXPORTER_BIND", "127.0.0.1")
    bind_port = int(os.getenv("AI_EXPORTER_PORT", "9108"))
    prometheus_url = os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090")
    poll_interval = max(5, int(os.getenv("AI_POLL_INTERVAL_SECONDS", "15")))
    model_path = Path(os.getenv("AI_MODEL_PATH", "ai/artifacts/isolation_forest_model.json"))

    model = load_or_train_model(model_path)
    state = AIState(model)

    def poll_loop() -> None:
        while True:
            try:
                poll_prometheus_once(prometheus_url, state)
            except (URLError, HTTPError, TimeoutError, ValueError, OSError) as exc:
                _emit_log(logging.WARNING, "prometheus_poll_failed", reason=type(exc).__name__)
            time.sleep(poll_interval)

    worker = threading.Thread(target=poll_loop, daemon=True)
    worker.start()

    server = ThreadingHTTPServer((bind_host, bind_port), make_handler(state))
    _emit_log(logging.INFO, "ai_exporter_started", bind=f"{bind_host}:{bind_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
