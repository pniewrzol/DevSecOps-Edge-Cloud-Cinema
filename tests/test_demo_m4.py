import unittest

from scripts.demo_m4 import (
    run_ai_demo_scenarios,
    run_app_standalone_demo,
    validate_http_url,
)


class DemoM4Test(unittest.TestCase):
    def test_validate_http_url_rejects_unsafe_schemes(self):
        self.assertEqual(validate_http_url("http://127.0.0.1:5000/"), "http://127.0.0.1:5000")
        self.assertEqual(validate_http_url("https://cinema.internal"), "https://cinema.internal")
        for bad in ("file:///etc/passwd", "ftp://127.0.0.1", "javascript:alert(1)", "not-a-url"):
            with self.subTest(url=bad):
                with self.assertRaises(ValueError):
                    validate_http_url(bad)

    def test_ai_demo_scenarios_detect_subtle_and_severe_anomalies(self):
        result = run_ai_demo_scenarios()
        self.assertEqual(result["normal_window"]["anomaly"], 0)
        self.assertEqual(result["normal_window"]["baseline_alert"], 0)

        # Subtle regression escapes frozen static baseline but is caught by Isolation Forest
        self.assertEqual(result["subtle_regression_window"]["baseline_alert"], 0)
        self.assertEqual(result["subtle_regression_window"]["anomaly"], 1)

        # Severe degradation triggers both detectors
        self.assertEqual(result["severe_degradation_window"]["baseline_alert"], 1)
        self.assertEqual(result["severe_degradation_window"]["anomaly"], 1)

        # Security check on AI exporter
        sec = result["ai_exporter_security"]
        self.assertEqual(sec["no_token_status"], 401)
        self.assertEqual(sec["wrong_token_status"], 401)
        self.assertEqual(sec["valid_token_status"], 200)
        self.assertTrue(sec["anomaly_metric_exposed"])
        self.assertTrue(sec["ci_release_metric_exposed"])

    def test_app_standalone_demo_verifies_cloud_edge_and_outage(self):
        result = run_app_standalone_demo()
        self.assertTrue(result["repertoire_online"])
        self.assertEqual(result["reservation_status"], 201)
        self.assertEqual(result["cloud_metrics_auth"]["no_token"], 401)
        self.assertEqual(result["cloud_metrics_auth"]["wrong_token"], 401)
        self.assertEqual(result["cloud_metrics_auth"]["valid_token"], 200)
        self.assertTrue(result["cloud_metrics_auth"]["has_build_info"])
        self.assertEqual(result["edge_metrics_online"]["no_token"], 401)
        self.assertEqual(result["edge_metrics_online"]["valid_token"], 200)
        self.assertTrue(result["edge_metrics_online"]["edge_cloud_online_1"])
        self.assertEqual(result["edge_after_outage"]["seats_status"], 503)
        self.assertTrue(result["edge_after_outage"]["edge_cloud_online_0"])
        self.assertTrue(result["edge_after_outage"]["tracks_5xx"])


if __name__ == "__main__":
    unittest.main()
