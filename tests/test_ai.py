import json
import secrets
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ai.dataset import generate_synthetic_runs
from ai.evaluate import run_evaluation
from ai.exporter import AIState, make_handler, optional_openrouter_summary
from ai.isolation_forest import IsolationForest


class AIAnomalyDetectionTest(unittest.TestCase):
    def test_run_split_has_zero_leakage_and_normal_only_training(self):
        windows = generate_synthetic_runs()
        train = [w for w in windows if w.split == "train"]
        test = [w for w in windows if w.split == "test"]

        self.assertGreater(len(train), 100)
        self.assertGreater(len(test), 100)
        self.assertTrue(all(w.is_anomaly == 0 for w in train))
        self.assertEqual(
            {w.run_id for w in train}.intersection({w.run_id for w in test}),
            set(),
        )

    def test_isolation_forest_outperforms_static_baseline_on_synthetic_runs(self):
        with TemporaryDirectory() as tmpdir:
            report = run_evaluation(output_dir=tmpdir)
            if_metrics = report["results"]["isolation_forest"]
            bl_metrics = report["results"]["baseline"]

            self.assertEqual(report["dataset"]["run_overlap"], 0)
            self.assertGreaterEqual(if_metrics["precision"], 0.85)
            self.assertGreaterEqual(if_metrics["recall"], 0.90)
            self.assertGreater(if_metrics["f1"], bl_metrics["f1"])
            self.assertLessEqual(if_metrics["false_positive_rate"], 0.05)

            # Verify saved JSON model reloads cleanly without pickle
            model_path = Path(tmpdir) / "isolation_forest_model.json"
            reloaded = IsolationForest.load_json(model_path)
            normal_score = reloaded.score_point((115.0, 0.002, 42.0))
            anomaly_score = reloaded.score_point((820.0, 0.14, 45.0))
            self.assertLess(normal_score, reloaded.threshold)
            self.assertGreaterEqual(anomaly_score, reloaded.threshold)

    def test_model_json_loader_rejects_tampered_schema(self):
        with self.assertRaises(ValueError):
            IsolationForest.from_dict({"algorithm": "malicious", "schema_version": 1})
        with self.assertRaises(ValueError):
            IsolationForest.from_dict({
                "algorithm": "isolation_forest",
                "schema_version": 99,
                "feature_names": ["p95_ms", "error_rate_5xx", "request_count"],
            })

    def test_exporter_fail_closed_auth_and_anomaly_metric(self):
        with TemporaryDirectory() as tmpdir:
            run_evaluation(output_dir=tmpdir)
            model = IsolationForest.load_json(Path(tmpdir) / "isolation_forest_model.json")
            state = AIState(model)
            state.evaluate_window("cloud", 110.0, 0.002, 40.0, release_id="42-1")
            state.evaluate_window("edge", 425.0, 0.036, 44.0, release_id="42-1")

            token = secrets.token_urlsafe(24)
            server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(state, lambda: token))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)

            base_url = f"http://127.0.0.1:{server.server_port}"

            # /health responds without auth
            with urlopen(f"{base_url}/health", timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                self.assertEqual(json.loads(resp.read().decode("utf-8")), {"status": "ok", "role": "ai"})

            # /metrics rejects missing and wrong tokens with 401
            for headers in ({}, {"Authorization": "Bearer wrong-token"}):
                with self.assertRaises(HTTPError) as ctx:
                    urlopen(Request(f"{base_url}/metrics", headers=headers), timeout=5)
                self.assertEqual(ctx.exception.code, 401)
                ctx.exception.close()

            # /metrics succeeds with valid Bearer token and exposes AI metrics
            req = Request(f"{base_url}/metrics", headers={"Authorization": f"Bearer {token}"})
            with urlopen(req, timeout=5) as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode("utf-8")

            self.assertIn("cinema_ai_anomaly_detected 1", body)
            self.assertIn('cinema_ai_node_anomaly_detected{target_role="cloud"} 0', body)
            self.assertIn('cinema_ai_node_anomaly_detected{target_role="edge"} 1', body)
            self.assertIn('cinema_ai_baseline_alert{target_role="edge"} 0', body)
            self.assertIn("cinema_ai_metrics_auth_failures_total 2", body)

    def test_grafana_summary_uses_configured_model_and_survives_normal_window(self):
        model = IsolationForest.load_json(Path("ai/artifacts/isolation_forest_model.json"))
        settings = {"OPENROUTER_API_KEY": "test-key", "OPENROUTER_MODEL": "provider/test-model"}
        with patch.dict("os.environ", settings), patch("ai.exporter.urlopen") as post:
            response = {"choices": [{"message": {"content": 'Wysokie opóźnienie. "Sprawdź API".'}}]}
            post.return_value.__enter__.return_value.read.return_value = json.dumps(response).encode()
            state = AIState(model)
            for _ in range(2):
                state.evaluate_window("edge", 425.0, 0.036, 44.0, release_id="42-1")
            state.evaluate_window("edge", 115.0, 0.002, 42.0, release_id="42-1")

        post.assert_called_once()
        self.assertEqual(json.loads(post.call_args.args[0].data)["model"], "provider/test-model")
        metrics = state.render_prometheus()
        summaries = [line for line in metrics.splitlines() if line.startswith("cinema_ai_latest_summary_timestamp_seconds{")]
        self.assertEqual(len(summaries), 1)
        self.assertIn('target_role="edge",model="provider/test-model"', summaries[0])
        self.assertIn('summary=' + json.dumps(response["choices"][0]["message"]["content"], ensure_ascii=False), summaries[0])
        self.assertIn("cinema_ai_anomaly_detected 0", metrics)

    def test_default_openrouter_model_requests_short_non_reasoning_summary(self):
        with patch("ai.exporter.urlopen") as post:
            post.return_value.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"Opis"}}]}'
            summary = optional_openrouter_summary("edge", "42-1", 420.0, 0.035, 44.0, 0.72, api_key="test-key")
        body = json.loads(post.call_args.args[0].data)
        self.assertEqual(body["model"], "deepseek/deepseek-v4-flash")
        self.assertEqual(body["reasoning"], {"enabled": False})
        self.assertEqual(summary, "Opis")

    def test_openrouter_disabled_without_api_key(self):
        result = optional_openrouter_summary(
            role="edge",
            release_id="42-1",
            p95_ms=420.0,
            error_rate_5xx=0.035,
            request_count=44.0,
            score=0.72,
            api_key="",
        )
        self.assertIsNone(result)


if __name__ == "__main__":
    unittest.main()
