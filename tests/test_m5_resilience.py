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
        self.assertIn("rollback_node cloud", workflow)
        self.assertIn("deploy/rollback.sh", workflow)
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
            self.assertIn("flock -w 120 9", script)
            self.assertIn("@sha256:[0-9a-f]{64}", script)
            self.assertIn(".deploy-history.log", script)
            self.assertIn(".release.prev.env", script)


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
        self.bash = shutil.which("bash")
        if not self.bash:
            self.skipTest("bash is not installed on this host")
        # Skip on Windows if bash is WSL launcher without a distro or MSYS without flock
        if os.name == "nt":
            probe = subprocess.run([self.bash, "-c", "command -v flock && command -v mktemp"], capture_output=True)
            if probe.returncode != 0:
                self.skipTest("POSIX bash environment with flock is unavailable")

    def _prepare_state_dir(self, tmp: Path):
        bin_dir = tmp / "bin"
        state_dir = tmp / "state"
        bin_dir.mkdir()
        state_dir.mkdir()
        (state_dir / ".env").write_text(
            "POSTGRES_PASSWORD=test_secret\nCINEMA_CADDY_BIND=127.0.0.1\nCINEMA_WIREGUARD_BIND=127.0.0.2\n",
            encoding="utf-8",
        )
        docker_shim = bin_dir / "docker"
        docker_shim.write_text(
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "if [[ ${1:-} == compose ]]; then\n"
            "  shift\n"
            "  while [[ $# -gt 0 ]]; do\n"
            "    case \"$1\" in\n"
            "      --env-file|-f) shift 2 ;;\n"
            "      config|pull) exit 0 ;;\n"
            "      up)\n"
            "        if [[ ${CINEMA_IMAGE:-} == *${FAIL_DIGEST:-NEVER}* ]]; then\n"
            "          exit 1\n"
            "        fi\n"
            "        printf '%s' \"${CINEMA_IMAGE:-}\" > \"$CINEMA_STATE_DIR/.running_image\"\n"
            "        exit 0 ;;\n"
            "      ps) echo fake-container-id; exit 0 ;;\n"
            "      *) shift ;;\n"
            "    esac\n"
            "  done\n"
            "elif [[ ${1:-} == inspect ]]; then\n"
            "  cat \"$CINEMA_STATE_DIR/.running_image\"\n"
            "  exit 0\n"
            "fi\n",
            encoding="utf-8",
        )
        docker_shim.chmod(0o755)
        env = os.environ.copy()
        env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
        env["CINEMA_STATE_DIR"] = str(state_dir)
        return state_dir, env

    def test_rejects_unpinned_image_and_auto_rollbacks_on_health_failure(self):
        with TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            state_dir, env = self._prepare_state_dir(tmp)
            compose_content = (ROOT / "deploy/compose.cloud.yaml").read_text(encoding="utf-8")
            release_script = (ROOT / "deploy/release.sh").read_text(encoding="utf-8")
            rollback_script = (ROOT / "deploy/rollback.sh").read_text(encoding="utf-8")

            v1_digest = "ghcr.io/pniewrzol/devsecops-edge-cloud-cinema@sha256:" + ("1" * 64)
            v2_digest = "ghcr.io/pniewrzol/devsecops-edge-cloud-cinema@sha256:" + ("2" * 64)
            rev1 = "a" * 40
            rev2 = "b" * 40

            # Reject mutable tag instead of @sha256 digest
            bad = subprocess.run(
                [self.bash, "-s", "--", "cloud", "ghcr.io/pniewrzol/cinema:latest", rev1, "10-1"],
                input=f"CINEMA_COMPOSE=$(cat <<'EOF'\n{compose_content}\nEOF\n)\n{release_script}",
                text=True,
                env=env,
                capture_output=True,
            )
            self.assertNotEqual(bad.returncode, 0)

            # Deploy v1 successfully
            ok = subprocess.run(
                [self.bash, "-s", "--", "cloud", v1_digest, rev1, "10-1"],
                input=f"CINEMA_COMPOSE=$(cat <<'EOF'\n{compose_content}\nEOF\n)\n{release_script}",
                text=True,
                env=env,
                capture_output=True,
            )
            self.assertEqual(ok.returncode, 0, msg=ok.stderr)
            self.assertIn("health=ok", ok.stdout)

            # Attempt v2 with simulated health failure -> must auto-rollback to v1
            fail_env = env.copy()
            fail_env["FAIL_DIGEST"] = "2" * 64
            failed = subprocess.run(
                [self.bash, "-s", "--", "cloud", v2_digest, rev2, "11-1"],
                input=f"CINEMA_COMPOSE=$(cat <<'EOF'\n{compose_content}\nEOF\n)\n{release_script}",
                text=True,
                env=fail_env,
                capture_output=True,
            )
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn("status=rolled_back", failed.stderr)
            self.assertEqual((state_dir / ".running_image").read_text(encoding="utf-8"), v1_digest)
            self.assertIn("CINEMA_RELEASE=10-1", (state_dir / ".release.env").read_text(encoding="utf-8"))
            history = (state_dir / ".deploy-history.log").read_text(encoding="utf-8")
            self.assertIn("action=deploy role=cloud status=health_failed release=11-1", history)
            self.assertIn("action=auto_rollback role=cloud status=restored release=10-1", history)

            # Deploy v2 cleanly, then trigger manual rollback via deploy/rollback.sh
            ok_v2 = subprocess.run(
                [self.bash, "-s", "--", "cloud", v2_digest, rev2, "12-1"],
                input=f"CINEMA_COMPOSE=$(cat <<'EOF'\n{compose_content}\nEOF\n)\n{release_script}",
                text=True,
                env=env,
                capture_output=True,
            )
            self.assertEqual(ok_v2.returncode, 0, msg=ok_v2.stderr)
            self.assertEqual((state_dir / ".running_image").read_text(encoding="utf-8"), v2_digest)

            manual_rb = subprocess.run(
                [self.bash, "-s", "--", "cloud"],
                input=rollback_script,
                text=True,
                env=env,
                capture_output=True,
            )
            self.assertEqual(manual_rb.returncode, 0, msg=manual_rb.stderr)
            self.assertIn("status=rolled_back", manual_rb.stdout)
            self.assertEqual((state_dir / ".running_image").read_text(encoding="utf-8"), v1_digest)
            self.assertIn("CINEMA_RELEASE=10-1", (state_dir / ".release.env").read_text(encoding="utf-8"))
            history = (state_dir / ".deploy-history.log").read_text(encoding="utf-8")
            self.assertIn("action=manual_rollback role=cloud status=restored release=10-1", history)


if __name__ == "__main__":
    unittest.main()
