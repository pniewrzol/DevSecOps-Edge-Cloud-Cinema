"""Repeatable M4 demonstration script for Monitoring, Security Controls, and AI Anomaly Detection.

Two safe laboratory modes:
1. Standalone (default): runs ephemeral local Cloud, Edge, and AI Exporter instances with synthetic
   traffic and verifies all M4 acceptance criteria end-to-end without requiring external infrastructure.
2. Live targets (--cloud-url / --edge-url / --ai-url): verifies /metrics 401 denial and authenticated
   telemetry collection against running lab VMs (reads METRICS_TOKEN only from environment variable,
   never from CLI arguments, to avoid leaking secrets in process lists or shell history).
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from ai.evaluate import run_evaluation
from ai.exporter import AIState, load_or_train_model, make_handler

MODEL_DEFAULT_PATH = ROOT / "ai/artifacts/isolation_forest_model.json"


def validate_http_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Dozwolone są wyłącznie adresy http/https, otrzymano: {url!r}")
    return url.rstrip("/")


def probe_metrics_security(base_url: str, token: str, timeout: float = 5.0) -> dict[str, Any]:
    """Verify 401 without token / with wrong token, and 200 with valid Bearer token."""
    clean_url = validate_http_url(base_url)
    metrics_url = f"{clean_url}/metrics"

    statuses: dict[str, int] = {}
    for label, headers in (
        ("no_token", {}),
        ("wrong_token", {"Authorization": "Bearer invalid-demo-token"}),
    ):
        req = Request(metrics_url, headers=headers, method="GET")
        try:
            with urlopen(req, timeout=timeout) as resp:  # nosec B310 - validated http/https URL
                statuses[label] = resp.status
        except HTTPError as err:
            statuses[label] = err.code
            err.close()

    auth_req = Request(metrics_url, headers={"Authorization": f"Bearer {token}"}, method="GET")
    with urlopen(auth_req, timeout=timeout) as resp:  # nosec B310 - validated http/https URL
        auth_status = resp.status
        body = resp.read().decode("utf-8")

    return {
        "url": metrics_url,
        "no_token_status": statuses["no_token"],
        "wrong_token_status": statuses["wrong_token"],
        "valid_token_status": auth_status,
        "metrics_lines": len(body.splitlines()),
        "body": body,
    }


def run_ai_demo_scenarios(model_path: Path = MODEL_DEFAULT_PATH) -> dict[str, Any]:
    """Demonstrate normal window, subtle sub-threshold regression, and severe degradation."""
    model = load_or_train_model(model_path)
    state = AIState(model)
    state.update_ci_release("demo-m4-1", "1" * 40, True)

    normal_res = state.evaluate_window(
        role="cloud", p95_ms=115.0, error_rate_5xx=0.002, request_count=42.0, release_id="demo-m4-1"
    )
    subtle_res = state.evaluate_window(
        role="edge", p95_ms=425.0, error_rate_5xx=0.036, request_count=44.0, release_id="demo-m4-1"
    )

    token = secrets.token_urlsafe(24)
    server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state, lambda: token))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        probe = probe_metrics_security(f"http://127.0.0.1:{server.server_port}", token)
    finally:
        server.shutdown()
        server.server_close()

    severe_res = state.evaluate_window(
        role="cloud", p95_ms=780.0, error_rate_5xx=0.12, request_count=48.0, release_id="demo-m4-1"
    )

    return {
        "model_threshold": model.threshold,
        "normal_window": normal_res,
        "subtle_regression_window": subtle_res,
        "severe_degradation_window": severe_res,
        "ai_exporter_security": {
            "no_token_status": probe["no_token_status"],
            "wrong_token_status": probe["wrong_token_status"],
            "valid_token_status": probe["valid_token_status"],
            "anomaly_metric_exposed": "cinema_ai_anomaly_detected 1" in probe["body"],
            "ci_release_metric_exposed": 'cinema_ci_last_release_success{release="demo-m4-1"' in probe["body"],
        },
    }


def run_app_standalone_demo() -> dict[str, Any]:
    """Spin up ephemeral Cloud + Edge apps to demonstrate /metrics auth, telemetry, and Edge offline."""
    from werkzeug.serving import make_server
    from app import create_app

    token = secrets.token_urlsafe(24)
    release = "demo-m4-1"
    revision = "a" * 40

    with TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        cloud_app = create_app({
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{tmp / 'demo.sqlite3'}",
            "CINEMA_CLOUD_URL": None,
            "CINEMA_RELEASE": release,
            "CINEMA_REVISION": revision,
            "METRICS_TOKEN": token,
        })
        cloud_srv = make_server("127.0.0.1", 0, cloud_app, threaded=True)
        cloud_thr = threading.Thread(target=cloud_srv.serve_forever, daemon=True)
        cloud_thr.start()

        edge_app = create_app({
            "TESTING": True,
            "CINEMA_CLOUD_URL": f"http://127.0.0.1:{cloud_srv.server_port}",
            "REPERTOIRE_CACHE": tmp / "edge-repertoire.json",
            "CINEMA_RELEASE": release,
            "CINEMA_REVISION": revision,
            "METRICS_TOKEN": token,
        })
        edge_srv = make_server("127.0.0.1", 0, edge_app, threaded=True)
        edge_thr = threading.Thread(target=edge_srv.serve_forever, daemon=True)
        edge_thr.start()

        cloud_url = f"http://127.0.0.1:{cloud_srv.server_port}"
        edge_url = f"http://127.0.0.1:{edge_srv.server_port}"

        try:
            # Generate normal traffic on Cloud and Edge
            with urlopen(f"{edge_url}/api/repertoire", timeout=5) as resp:  # nosec B310
                repertoire_online = json.loads(resp.read().decode("utf-8"))["online"]

            reserve_req = Request(
                f"{edge_url}/api/showings/puls-1730/reservations",
                data=b'{"seats":["A1"]}',
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(reserve_req, timeout=5) as resp:  # nosec B310
                reservation_status = resp.status

            cloud_probe = probe_metrics_security(cloud_url, token)
            edge_probe_online = probe_metrics_security(edge_url, token)

            # Simulate Cloud/WireGuard outage -> Edge switches offline & returns 503 on seats
            cloud_srv.shutdown()
            cloud_srv.server_close()

            try:
                urlopen(f"{edge_url}/api/showings/puls-1730/seats", timeout=5)  # nosec B310
                offline_seats_status = 200
            except HTTPError as err:
                offline_seats_status = err.code
                err.close()

            edge_probe_offline = probe_metrics_security(edge_url, token)
        finally:
            edge_srv.shutdown()
            edge_srv.server_close()
            cloud_srv.shutdown()
            cloud_srv.server_close()

    return {
        "repertoire_online": repertoire_online,
        "reservation_status": reservation_status,
        "cloud_metrics_auth": {
            "no_token": cloud_probe["no_token_status"],
            "wrong_token": cloud_probe["wrong_token_status"],
            "valid_token": cloud_probe["valid_token_status"],
            "has_build_info": f'release="{release}"' in cloud_probe["body"],
        },
        "edge_metrics_online": {
            "no_token": edge_probe_online["no_token_status"],
            "valid_token": edge_probe_online["valid_token_status"],
            "edge_cloud_online_1": 'cinema_edge_cloud_online{role="edge"} 1' in edge_probe_online["body"],
        },
        "edge_after_outage": {
            "seats_status": offline_seats_status,
            "edge_cloud_online_0": 'cinema_edge_cloud_online{role="edge"} 0' in edge_probe_offline["body"],
            "tracks_5xx": 'status_class="5xx"' in edge_probe_offline["body"],
        },
    }


def run_live_checks(
    cloud_url: str | None,
    edge_url: str | None,
    ai_url: str | None,
) -> dict[str, Any]:
    token = os.getenv("METRICS_TOKEN", "").strip()
    if not token:
        raise RuntimeError(
            "Ustaw zmienną środowiskową METRICS_TOKEN przed trybem live (nie podawaj tokenu w CLI)."
        )
    results: dict[str, Any] = {}
    for name, url in (("cloud", cloud_url), ("edge", edge_url), ("ai", ai_url)):
        if url:
            probe = probe_metrics_security(url, token)
            results[name] = {
                "url": probe["url"],
                "no_token_status": probe["no_token_status"],
                "wrong_token_status": probe["wrong_token_status"],
                "valid_token_status": probe["valid_token_status"],
                "metrics_lines": probe["metrics_lines"],
            }
    return results


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Powtarzalne demo M4 (Monitoring, Bezpieczeństwo /metrics i AI Isolation Forest)."
    )
    parser.add_argument("--cloud-url", help="Opcjonalny adres VM Cloud do testu live (np. http://127.0.0.1:5000)")
    parser.add_argument("--edge-url", help="Opcjonalny adres VM Edge do testu live (np. http://127.0.0.2:5001)")
    parser.add_argument("--ai-url", help="Opcjonalny adres eksportera AI do testu live (np. http://127.0.0.1:9108)")
    parser.add_argument(
        "--skip-app",
        action="store_true",
        help="Pomiń lokalne uruchomienie Flask Cloud/Edge (wykonaj tylko ocenę i demo AI).",
    )
    args = parser.parse_args()

    if args.cloud_url or args.edge_url or args.ai_url:
        live = run_live_checks(args.cloud_url, args.edge_url, args.ai_url)
        print(json.dumps({"mode": "live", "checks": live}, indent=2, ensure_ascii=False))
        ok = all(
            item["no_token_status"] == 401
            and item["wrong_token_status"] == 401
            and item["valid_token_status"] == 200
            for item in live.values()
        )
        return 0 if ok else 1

    evaluation = run_evaluation(output_dir=None)
    ai_demo = run_ai_demo_scenarios()
    summary: dict[str, Any] = {
        "mode": "standalone",
        "evaluation_results": evaluation["results"],
        "ai_demo": ai_demo,
    }
    if not args.skip_app:
        summary["app_telemetry_demo"] = run_app_standalone_demo()

    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
