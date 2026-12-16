import json
import os
import re
import secrets
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app import create_app

ROOT = Path(__file__).resolve().parent.parent


class WorkflowAndSecretsSecurityTest(unittest.TestCase):
    def test_release_workflow_enforces_least_privilege_gates_and_rollback(self):
        workflow = (ROOT / ".github/workflows/release.yml").read_text(encoding="utf-8")
        self.assertIn("permissions:\n  contents: read", workflow)
        self.assertIn("packages: write", workflow)
        self.assertIn("persist-credentials: false", workflow)
        self.assertIn("simulate_scan_error:", workflow)
        self.assertIn("rollback:", workflow)
        self.assertIn("if: inputs.rollback != true", workflow)
        self.assertIn("environment: cinema-m3", workflow)
        self.assertIn("bash tests/smoke-rollback.sh cinema:ci", workflow)
        self.assertIn("bash deploy/coordinate.sh deploy", workflow)
        self.assertIn("bash deploy/coordinate.sh rollback", workflow)
        self.assertIn("simulate_edge_health_failure:", workflow)
        self.assertIn("inputs.rollback == true", workflow)

    def test_no_hardcoded_secrets_in_compose_or_workflows(self):
        secret_patterns = (
            re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
            re.compile(r"ghp_[A-Za-z0-9]{20,}"),
            re.compile(r"sk-[A-Za-z0-9]{20,}"),
        )
        for rel_path in (
            ".github/workflows/release.yml",
            "deploy/compose.cloud.yaml",
            "deploy/compose.edge.yaml",
            "deploy/compose.monitoring.yaml",
            "deploy/release.sh",
            "deploy/rollback.sh",
        ):
            content = (ROOT / rel_path).read_text(encoding="utf-8")
            for pattern in secret_patterns:
                self.assertIsNone(pattern.search(content), msg=f"Secret-like pattern in {rel_path}")
        cloud_compose = (ROOT / "deploy/compose.cloud.yaml").read_text(encoding="utf-8")
        self.assertIn("${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD}", cloud_compose)

    def test_deploy_and_rollback_scripts_enforce_digest_lock_and_audit(self):
        for script_name in ("deploy/release.sh", "deploy/rollback.sh"):
            script = (ROOT / script_name).read_text(encoding="utf-8")
            self.assertIn("set -euo pipefail", script)
            self.assertIn("release_state", script)
        state_script = (ROOT / "deploy/release-state.sh").read_text(encoding="utf-8")
        self.assertIn("flock -w 120 9", state_script)
        self.assertIn("@sha256:[0-9a-f]{64}", state_script)
        self.assertIn(".deploy-history.log", state_script)
        self.assertIn(".release.prev.env", state_script)


class AccessDenialAndInputValidationTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.token = secrets.token_urlsafe(24)
        self.app = create_app({
            "TESTING": True,
            "DATABASE_URL": f"sqlite:///{self.directory / 'denial.sqlite3'}",
            "CINEMA_CLOUD_URL": None,
            "CINEMA_RELEASE": "50-1",
            "CINEMA_REVISION": "b" * 40,
            "METRICS_TOKEN": self.token,
        })
        self.client = self.app.test_client()

    def test_metrics_denies_missing_malformed_and_wrong_auth_without_token_leak(self):
        bad_headers = (
            {},
            {"Authorization": "Basic dXNlcjpwYXNz"},
            {"Authorization": "Bearer "},
            {"Authorization": "Bearer wrong-secret-token"},
        )
        with self.assertLogs("cinema.telemetry", level="WARNING") as captured:
            for headers in bad_headers:
                response = self.client.get("/metrics", headers=headers)
                self.assertEqual(response.status_code, 401)
                self.assertEqual(response.headers.get("WWW-Authenticate"), "Bearer")
                self.assertEqual(response.headers.get("Cache-Control"), "no-store")
                self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")

        joined_logs = "\n".join(rec.getMessage() for rec in captured.records)
        self.assertNotIn(self.token, joined_logs)
        self.assertNotIn("wrong-secret-token", joined_logs)
        records = [json.loads(rec.getMessage()) for rec in captured.records]
        self.assertEqual(len(records), len(bad_headers))
        self.assertTrue(all(r["event"] == "metrics_auth_denied" and r["release"] == "50-1" for r in records))

    def test_rejects_oversized_payload_and_disallowed_http_methods(self):
        oversized = json.dumps({"seats": ["A1"], "padding": "x" * 5000})
        response = self.client.post(
            "/api/showings/puls-1730/reservations",
            data=oversized,
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.client.delete("/api/repertoire").status_code, 405)
        self.assertEqual(self.client.post("/health").status_code, 405)

    def test_untrusted_paths_cannot_inject_prometheus_route_labels(self):
        self.assertEqual(self.client.get('/nonexistent/route="admin"').status_code, 404)
        metrics = self.client.get("/metrics", headers={"Authorization": f"Bearer {self.token}"})
        self.assertEqual(metrics.status_code, 200)
        body = metrics.get_data(as_text=True)
        self.assertNotIn("nonexistent", body)
        self.assertIn('route="other",status_class="4xx"', body)


class DeploymentRollbackScriptTest(unittest.TestCase):
    def setUp(self):
        if not all(shutil.which(tool) for tool in ("bash", "flock", "mktemp")):
            self.skipTest("Test requires Bash, flock and mktemp.")
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.directory = Path(workspace.name)
        helpers = self.directory / "bin"
        helpers.mkdir()
        for role in ("cloud", "edge"):
            node = self.directory / role
            node.mkdir()
            (node / ".env").touch()

        self.write_helper("git", 'printf "%s\trefs/heads/main\\n" "$GITHUB_SHA"')
        self.write_helper("ssh", """
            while [[ $1 == -* ]]; do
                case "$1" in -T) shift ;; *) shift 2 ;; esac
            done
            target=$1
            shift
            node=${target#*@}
            export CINEMA_STATE_DIR="$TEST_ROOT/$node"
            payload=$(cat)
            if [[ "$node" == edge && ${TEST_EDGE_SSH_LOST:-false} == true ]]; then
                if [[ $payload == *"export CINEMA_COORDINATED=true"* ]]; then
                    touch "$CINEMA_STATE_DIR/.no-ssh"
                fi
                [[ ! -e "$CINEMA_STATE_DIR/.no-ssh" ]] || exit 255
            fi
            "$@" <<<"$payload"
        """)
        self.write_helper("docker", """
            if [[ $1 == ps ]]; then
                if [[ -r .running_app ]]; then echo fake-container; fi
            elif [[ $1 == inspect ]]; then
                if [[ $3 == *revision* ]]; then
                    cat .running_app
                else
                    read -r health image revision release < .running_app
                    printf '%s %s %s\n' "$health" "$image" "$release"
                fi
            elif [[ $1 == exec ]]; then
                exit 0
            elif [[ $1 == compose ]]; then
                case "$6" in
                    config|pull) exit 0 ;;
                    up)
                        health=healthy
                        if [[ ${CINEMA_TEST_EDGE_HEALTH_FAILURE:-0} == 1 ]]; then health=unhealthy; fi
                        if [[ ${TEST_REJECT_EDGE_ROLLBACK:-false} == true &&
                              $CINEMA_STATE_DIR == */edge && $CINEMA_RELEASE == 1-1 ]]; then health=unhealthy; fi
                        printf '%s %s %s %s\\n' "$health" "$CINEMA_IMAGE" "$CINEMA_REVISION" "$CINEMA_RELEASE" > .running_app
                        [[ $health == healthy ]]
                        ;;
                    *) exit 2 ;;
                esac
            else
                exit 2
            fi
        """)
        self.env = {
            **os.environ,
            "PATH": f"{helpers}{os.pathsep}{os.environ['PATH']}",
            "TEST_ROOT": str(self.directory),
            "CLOUD_TARGET": "test@cloud",
            "EDGE_TARGET": "test@edge",
            "DEPLOY_KEY": "test-only",
            "KNOWN_HOSTS": "test-only",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_STEP_SUMMARY": str(self.directory / "summary"),
            "GITHUB_OUTPUT": str(self.directory / "output"),
        }

    def write_helper(self, name, body):
        path = self.directory / "bin" / name
        path.write_text("#!/usr/bin/env bash\nset -euo pipefail\n" + body + "\n", encoding="utf-8")
        path.chmod(0o755)

    @staticmethod
    def image(n):
        return "ghcr.io/pniewrzol/devsecops-edge-cloud-cinema@sha256:" + str(n) * 64

    def coordinate(self, action, n, **settings):
        summary = Path(self.env["GITHUB_STEP_SUMMARY"])
        summary.write_text("")
        Path(self.env["GITHUB_OUTPUT"]).write_text("")
        result = subprocess.run(
            ["bash", "deploy/coordinate.sh", action],
            cwd=ROOT, text=True, capture_output=True,
            env={
                **self.env,
                "CINEMA_IMAGE": self.image(n),
                "GITHUB_SHA": str(n) * 40,
                "GITHUB_RUN_ID": str(n),
                **settings,
            },
        )
        return result, summary.read_text()

    def deploy_successfully(self, n):
        result, summary = self.coordinate("deploy", n)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(self.image(n), summary)

    def verify_state(self, n):
        for role in ("cloud", "edge"):
            node = self.directory / role
            self.assertIn("CINEMA_IMAGE=" + self.image(n), (node / ".release.env").read_text())
            self.assertEqual((node / ".running_app").read_text().split(), [
                "healthy", self.image(n), str(n) * 40, f"{n}-1",
            ])

    def test_edge_health_failure_restores_both_and_preserves_manual_rollback(self):
        self.deploy_successfully(1)
        self.deploy_successfully(2)
        result, summary = self.coordinate("deploy", 3, SIMULATE_EDGE_HEALTH_FAILURE="true")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("Cloud and Edge verified healthy", summary)
        self.assertIn(self.image(2), summary)
        self.assertEqual(Path(self.env["GITHUB_OUTPUT"]).read_text(), "edge_failure_recovered=true\n")
        self.verify_state(2)
        cloud_log = (self.directory / "cloud/.deploy-history.log").read_text()
        edge_log = (self.directory / "edge/.deploy-history.log").read_text()
        self.assertIn("action=deploy role=cloud status=ok release=3-1", cloud_log)
        self.assertIn("action=auto_rollback role=edge status=restored release=2-1", edge_log)
        self.assertIn("action=coordinated_rollback role=cloud status=restored release=2-1", cloud_log)

        result, summary = self.coordinate("rollback", 4)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(self.image(1), summary)
        self.verify_state(1)
        events = (self.directory / "cloud/.monitoring-events/events").read_text().splitlines()
        self.assertEqual([event.split()[1:] for event in events], [
            ["deploy_started", "1-1", "1", "1"],
            ["deploy_started", "2-1", "2", "1"],
            ["deploy_started", "3-1", "3", "1"],
            ["rollback_completed", "2-1", "3", "1"],
            ["rollback_completed", "1-1", "4", "1"],
        ])

    def test_lost_edge_connection_is_reported_as_incomplete(self):
        self.deploy_successfully(1)
        result, summary = self.coordinate("deploy", 2, TEST_EDGE_SSH_LOST="true")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("Rollback incomplete", summary)
        self.assertNotIn("verified healthy", summary)
        self.verify_state(1)
        events = (self.directory / "cloud/.monitoring-events/events").read_text()
        self.assertNotIn("rollback_completed", events)

    def test_mismatched_previous_releases_stop_before_rollback(self):
        self.deploy_successfully(1)
        self.deploy_successfully(2)
        self.deploy_successfully(3)
        edge = self.directory / "edge"
        (edge / ".release.prev.env").write_bytes((edge / ".releases/1-1/release.env").read_bytes())
        result, _ = self.coordinate("rollback", 4)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("different previous releases", result.stderr)
        self.verify_state(3)

    def test_failed_manual_rollback_restores_the_original_pair(self):
        self.deploy_successfully(1)
        self.deploy_successfully(2)
        result, summary = self.coordinate("rollback", 3, TEST_REJECT_EDGE_ROLLBACK="true")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("Requested rollback failed", summary)
        self.assertIn(f"verified healthy on `{self.image(2)}`", summary)
        self.verify_state(2)

    def test_rejects_unpinned_image(self):
        result, _ = self.coordinate("deploy", 1, CINEMA_IMAGE="ghcr.io/pniewrzol/cinema:latest")
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse((self.directory / "cloud/.running_app").exists())


if __name__ == "__main__":
    unittest.main()
