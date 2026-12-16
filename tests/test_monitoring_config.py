import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class MonitoringConfigSecurityTest(unittest.TestCase):
    def test_prometheus_uses_secret_file_not_inline_token(self):
        config = (ROOT / "monitoring/prometheus/prometheus.yml").read_text(encoding="utf-8")
        self.assertIn("credentials_file: /run/secrets/metrics_token", config)
        self.assertNotIn("credentials:", config)
        self.assertIn("job_name: cinema-cloud", config)
        self.assertIn("job_name: cinema-edge", config)
        self.assertIn("job_name: cinema-ai", config)
        self.assertIn("ai-exporter:9108", config)

    def test_alert_rules_cover_availability_baseline_security_and_ai(self):
        alerts = (ROOT / "monitoring/prometheus/alerts.yml").read_text(encoding="utf-8")
        for rule_name in (
            "EdgeMetricsUnavailable",
            "EdgeCloudApiOffline",
            "CloudMetricsUnavailable",
            "BaselineHighLatencyP95",
            "BaselineHighErrorRate5xx",
            "MetricsUnauthorizedAccessAttempt",
            "ReleaseVersionMismatch",
            "AIAnomalyDetected",
        ):
            with self.subTest(rule=rule_name):
                self.assertIn(f"alert: {rule_name}", alerts)
        self.assertIn("> 0.5", alerts)
        self.assertIn("> 0.05", alerts)

    def test_monitoring_compose_is_hardened_and_pinned(self):
        compose = (ROOT / "deploy/compose.monitoring.yaml").read_text(encoding="utf-8")
        self.assertNotIn(":latest", compose)
        self.assertNotIn("--web.enable-lifecycle", compose)
        self.assertNotIn("--web.enable-admin-api", compose)
        self.assertEqual(len(re.findall(r"^    read_only: true$", compose, re.MULTILINE)), 4)
        self.assertEqual(compose.count("no-new-privileges:true"), 4)
        self.assertEqual(compose.count("- ALL"), 4)
        self.assertIn("ai-exporter:", compose)
        self.assertIn('GF_AUTH_ANONYMOUS_ENABLED: "false"', compose)
        self.assertIn('GF_USERS_ALLOW_SIGN_UP: "false"', compose)
        self.assertIn("${GRAFANA_ADMIN_PASSWORD:?Set GRAFANA_ADMIN_PASSWORD}", compose)
        self.assertIn("${MONITORING_PROMETHEUS_BIND:-127.0.0.1}:9090:9090", compose)
        self.assertIn("${MONITORING_AI_BIND:-127.0.0.1}:9108:9108", compose)
        self.assertIn("${MONITORING_GRAFANA_BIND:-127.0.0.1}:3000:3000", compose)

    def test_grafana_dashboard_json_and_datasource_uid(self):
        datasource = (
            ROOT / "monitoring/grafana/provisioning/datasources/prometheus.yml"
        ).read_text(encoding="utf-8")
        self.assertIn("uid: cinema-prometheus", datasource)

        dashboard_path = ROOT / "monitoring/grafana/dashboards/cinema-devsecops.json"
        dashboard = json.loads(dashboard_path.read_text(encoding="utf-8"))
        self.assertEqual(dashboard["uid"], "cinema-devsecops-m4")
        self.assertFalse(dashboard["editable"])

        def all_panels(panels):
            for panel in panels:
                yield panel
                yield from all_panels(panel.get("panels", []))

        panels = list(all_panels(dashboard["panels"]))
        panel_exprs = [
            target["expr"]
            for panel in panels
            for target in panel.get("targets", [])
            if "expr" in target
        ]
        joined = "\n".join(panel_exprs)
        self.assertIn("cinema_build_info", joined)
        self.assertIn("cinema_http_request_duration_seconds_bucket", joined)
        self.assertIn("cinema_http_requests_total", joined)
        self.assertIn("cinema_metrics_auth_failures_total", joined)
        self.assertIn("cinema_ai_anomaly_detected", joined)
        for panel in panels:
            if "datasource" in panel:
                self.assertEqual(panel["datasource"]["uid"], "cinema-prometheus")

    def test_monitoring_gitignore_blocks_secrets(self):
        gitignore = (ROOT / "monitoring/.gitignore").read_text(encoding="utf-8")
        self.assertIn("secrets/*", gitignore)
        self.assertIn("*.env", gitignore)
        self.assertIsNone(re.search(r"sk-[A-Za-z0-9]{16,}", gitignore))


if __name__ == "__main__":
    unittest.main()
