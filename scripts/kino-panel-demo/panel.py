#!/usr/bin/env python3
"""Lokalny panel demonstracyjny na VM Runner. Wymaga Pythona 3.10+ i SSH."""

import csv
import io
import json
import os
import re
import secrets
import sqlite3
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from html import escape
from ipaddress import IPv4Address
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from node_probe import MONITORING_SERVICES, SHOW_ID, host_info

ROOT = Path(__file__).resolve().parent
PORT = 8765
GRAFANA_URL = os.environ.get(
    "CINEMA_DEMO_GRAFANA_URL", "http://127.0.0.1:3000/d/cinema-devsecops-m4/cinema-devsecops",
)
REPOSITORY_URL = "https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema"
LINKS = {
    "GRAFANA": GRAFANA_URL,
    "CLOUD": os.environ.get("CINEMA_DEMO_CLOUD_URL", "http://10.77.20.10:5000/"),
    "EDGE": os.environ.get("CINEMA_DEMO_EDGE_URL", "http://10.77.10.10:5001/"),
    "PROMETHEUS": os.environ.get("CINEMA_DEMO_PROMETHEUS_URL", "http://127.0.0.1:9090/"),
    "PORTAINER": os.environ.get("CINEMA_DEMO_PORTAINER_URL", "https://10.77.20.10:9443/"),
    "ACTIONS": REPOSITORY_URL + "/actions/workflows/release.yml",
}
HOSTS = {
    "cloud": os.environ.get("CINEMA_CLOUD_SSH_TARGET", "user@10.77.20.10"),
    "edge": os.environ.get("CINEMA_EDGE_SSH_TARGET", "user@10.77.10.10"),
}
EDGE_GUARD_IP = os.environ.get("CINEMA_DEMO_EDGE_GUARD_IP", "10.77.10.10")
CLOUD_WG_IP = os.environ.get("CINEMA_DEMO_CLOUD_WG_IP", "10.77.100.2")
EDGE_AGENT_IP = os.environ.get("CINEMA_DEMO_EDGE_AGENT_IP", "10.77.10.10")
KEY = Path(os.environ.get("CINEMA_DEMO_SSH_KEY", "~/.ssh/cinema-deploy")).expanduser()
KNOWN_HOSTS = Path(os.environ.get("CINEMA_DEMO_KNOWN_HOSTS", "~/.ssh/known_hosts")).expanduser()
HISTORY = Path(os.environ.get(
    "CINEMA_DEMO_HISTORY_FILE", "~/.local/state/kino-panel-demo/history.sqlite3",
)).expanduser()
ROLES = ("cloud", "edge", "wg")
ACTION_NAMES = {
    "cloud-start": "Włącz Cloud",
    "cloud-stop": "Wyłącz Cloud",
    "edge-start": "Włącz Edge",
    "edge-stop": "Wyłącz Edge",
    "wg-start": "Włącz WireGuard",
    "wg-stop": "Wyłącz WireGuard",
    "verify-401": "Sprawdź odmowę 401",
    "anomaly": "Próba anomalii",
    "restore": "Przywróć demo",
    "readiness": "Sprawdź gotowość",
}
RESULT_NAMES = {
    "running": "W toku",
    "ok": "Sukces",
    "error": "Błąd",
    "interrupted": "Przerwana",
}
STATE_NAMES = {
    "up": "Działa",
    "down": "Wyłączony",
    "warning": "Uruchomiony",
    "unknown": "Brak odczytu",
}

SSH_TARGET = re.compile(r"[a-z_][a-z0-9_-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*")
PAGE_TOKEN = secrets.token_urlsafe(32)
ACTIONS = {
    f"{role}-{operation}": (role, operation)
    for role in ("cloud", "edge", "wg")
    for operation in ("start", "stop")
}
ACTIONS["verify-401"] = ("cloud", "verify-401")

job_lock = threading.Lock()
job = {"running": False, "message": "Brak wykonanych operacji od uruchomienia panelu."}

CHECK_LABELS = {
    "cloud": "Cloud",
    "wg": "WireGuard",
    "edge": "Kiosk Edge",
    "repertoire": "Dostęp kiosku do repertuaru",
    "cloud-repertoire": "Repertuar Cloud",
    "release": "Zgodność wydań Cloud i Edge",
    "monitoring": "Monitoring",
}
APPLICATION_CHECKS = ("cloud", "cloud-repertoire", "edge", "repertoire", "wg")
READINESS_CHECKS = APPLICATION_CHECKS + ("release", "monitoring")


def remote(role, operation, timeout=16):
    target_role = "edge" if role == "wg" else role
    script = ROOT / ("kino-demo-wireguard.sh" if role == "wg" else "kino-demo-kontener.sh")
    args = [operation, str(IPv4Address(EDGE_GUARD_IP)), str(IPv4Address(CLOUD_WG_IP))] if role == "wg" else [role, operation]
    return run_ssh(target_role, script, ("bash", "-s", "--", *args), timeout)


def run_ssh(role, script, args, timeout):
    command = [
        "ssh", "-T", "-F", "/dev/null", "-i", str(KEY),
        "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
        "-o", "StrictHostKeyChecking=yes", "-o", f"UserKnownHostsFile={KNOWN_HOSTS}",
        "-o", "ConnectTimeout=5", "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2",
        HOSTS[role], *args,
    ]
    try:
        result = subprocess.run(
            command, input=script.read_text(encoding="utf-8"), text=True,
            encoding="utf-8", errors="replace", capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"{role}: upłynął czas oczekiwania na SSH lub polecenie.") from exc
    except OSError as exc:
        raise RuntimeError(f"{role}: nie udało się uruchomić SSH.") from exc
    if result.returncode:
        detail = "\n".join(filter(None, (result.stderr.strip(), result.stdout.strip())))
        raise RuntimeError(detail[-1200:] or f"{role}: polecenie zakończyło się błędem ({result.returncode}).")
    return result.stdout.strip()


def read_status(role, operation="status"):
    try:
        output = remote(role, operation, timeout=10)
    except RuntimeError as exc:
        return {"state": "unknown", "detail": str(exc), "checked_at": timestamp()}
    data = {"detail": output, "checked_at": timestamp()}
    if role == "wg":
        match = re.search(r"state=(\S+) interface=(\S+)", output)
        active = match and match.groups() == ("active", "up")
        state = "up" if active else "down" if match else "unknown"
        peer = re.search(r"peer=(reachable|no-reply|unknown)\b", output)
        data["peer"] = peer.group(1) if peer else "unknown"
    else:
        running = "stan=running" in output
        state = "up" if "health=healthy" in output and running else "warning" if running else "down"
        detail, _, image = output.partition(" | obraz=")
        data.update(detail=detail, image=image)
    return {**data, "state": state}


def read_all_states():
    with ThreadPoolExecutor(max_workers=3) as pool:
        return dict(zip(ROLES, pool.map(read_status, ROLES)))


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def read_node(role, show=None):
    args = ("python3", "-", role, show) if show else ("python3", "-", role)
    if role == "cloud":
        args += ("--edge-agent", str(IPv4Address(EDGE_AGENT_IP)))
    try:
        result = json.loads(run_ssh(role, ROOT / "node_probe.py", args, timeout=55))
    except (RuntimeError, ValueError) as exc:
        return {"host": None, "app": None, "services": {}, "api": {}, "errors": [str(exc)]}
    return result


def build_identity(app):
    if not app:
        return None
    _, separator, digest = app["image"].partition("@")
    image = digest if separator else app.get("image_id")
    if not image:
        return None
    return image, app.get("revision") or "", app.get("release") or ""


def read_overview(show=None):
    with ThreadPoolExecutor(max_workers=3) as pool:
        cloud = pool.submit(read_node, "cloud", show)
        edge = pool.submit(read_node, "edge", show)
        wireguard = pool.submit(read_status, "wg", "probe")
        nodes = {"cloud": cloud.result(), "edge": edge.result()}
        identities = [build_identity(node["app"]) for node in nodes.values()]
        match = identities[0] == identities[1] if all(identities) else None
        snapshot = {
            "nodes": nodes, "wireguard": wireguard.result(), "runner": host_info(),
            "same_release": match, "show": show, "checked_at": timestamp(),
        }
    return {**snapshot, "readiness": readiness_checks(snapshot)}


def readiness_checks(snapshot):
    checks = {}
    for role, node in snapshot["nodes"].items():
        health = node["api"].get("health", {})
        checks[role] = health.get("status") == 200 and health.get("data") == {"status": "ok", "role": role}
        repertoire = node["api"].get("repertoire", {})
        body = repertoire.get("data")
        check = "cloud-repertoire" if role == "cloud" else "repertoire"
        checks[check] = (
            repertoire.get("status") == 200 and isinstance(body, dict)
            and body.get("online") is True and isinstance(body.get("shows"), list) and bool(body["shows"])
        )
    checks["wg"] = snapshot["wireguard"]["state"] == "up"
    services = snapshot["nodes"]["cloud"]["services"]
    missing = []
    for service in MONITORING_SERVICES:
        container = services.get(service) or {}
        if container.get("state") != "running" or container.get("health") not in {"healthy", "none"}:
            missing.append(service)
    application_ready = all(checks[key] for key in APPLICATION_CHECKS)
    checks.update(release=snapshot["same_release"] is True, monitoring=not missing)
    return {
        "application": application_ready, "demo": all(checks.values()),
        "checks": checks, "monitoring_issues": missing,
    }


def readiness_demo():
    set_message("Sprawdzam aplikacje, WireGuard, wersje i monitoring…")
    snapshot = read_overview()
    readiness = snapshot["readiness"]
    with job_lock:
        job["overview"] = snapshot
        job["checks"].update({key: "ok" if value else "error" for key, value in readiness["checks"].items()})
    if not readiness["demo"]:
        raise RuntimeError("Sprawdź wyniki gotowości oraz sekcje „Wydania” i „Maszyny i kontenery”.")
    return "Demo gotowe. Aplikacje odpowiadają, wydania są zgodne, a kontenery monitoringu działają.", ""


def initialize_history():
    HISTORY.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    HISTORY.touch(mode=0o600, exist_ok=True)
    with closing(sqlite3.connect(HISTORY)) as db, db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS operations (
                id INTEGER PRIMARY KEY,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                action TEXT NOT NULL,
                result TEXT NOT NULL,
                cloud TEXT,
                edge TEXT,
                wg TEXT,
                summary TEXT
            )
        """)
        columns = {row[1] for row in db.execute("PRAGMA table_info(operations)")}
        if "summary" not in columns:
            db.execute("ALTER TABLE operations ADD COLUMN summary TEXT")
        db.execute("UPDATE operations SET result = 'interrupted' WHERE result = 'running'")


def start_history(action):
    with closing(sqlite3.connect(HISTORY)) as db, db:
        return db.execute(
            "INSERT INTO operations (started_at, action, result) VALUES (?, ?, 'running')",
            (timestamp(), action),
        ).lastrowid


def finish_history(operation_id, outcome, states, summary):
    with closing(sqlite3.connect(HISTORY)) as db, db:
        db.execute(
            """UPDATE operations SET finished_at = ?, result = ?, cloud = ?, edge = ?, wg = ?,
               summary = ? WHERE id = ?""",
            (timestamp(), outcome, *(states[role]["state"] for role in ROLES), summary, operation_id),
        )


def history_rows(limit=-1):
    with closing(sqlite3.connect(HISTORY)) as db:
        db.row_factory = sqlite3.Row
        return [dict(row) for row in db.execute("SELECT * FROM operations ORDER BY id DESC LIMIT ?", (limit,))]


def history_csv():
    output = io.StringIO(newline="")
    writer = csv.writer(output, delimiter=";")
    writer.writerow(["Start (UTC)", "Koniec (UTC)", "Operacja", "Wynik", "Cloud", "Edge", "WireGuard", "Podsumowanie"])
    for row in history_rows():
        writer.writerow([
            row["started_at"], row["finished_at"], ACTION_NAMES[row["action"]],
            RESULT_NAMES[row["result"]], *(STATE_NAMES.get(row[role], "") for role in ROLES),
            row["summary"],
        ])
    return output.getvalue().encode("utf-8-sig")


def set_message(message, step=None):
    with job_lock:
        job["message"] = message
        if step is not None:
            job["step"] = step


def set_check(check, result):
    with job_lock:
        job["checks"][check] = result


def verify_repertoire():
    set_check("repertoire", "running")
    for attempt in range(3):
        try:
            output = remote("edge", "repertoire-online", timeout=12)
        except RuntimeError as exc:
            if attempt == 2:
                set_check("repertoire", "error")
                raise RuntimeError(f"Kiosk nie potwierdził dostępu do repertuaru.\n{exc}") from exc
            time.sleep(2)
        else:
            set_check("repertoire", "ok")
            return output


def anomaly_demo():
    set_message("Sprawdzam gotowość Cloud, kiosku i WireGuarda…", step=1)
    for role in ("cloud", "edge", "wg"):
        if read_status(role)["state"] != "up":
            raise RuntimeError(f"Próba wymaga sprawnego Cloud, Edge i WireGuarda. Sprawdź {role}.")

    remote("edge", "repertoire-online", timeout=12)
    set_message("Zatrzymuję aplikację Cloud…", step=2)
    with ThreadPoolExecutor(max_workers=1) as pool:
        window = pool.submit(remote, "cloud", "anomaly-window", 105)
        traffic = ""
        traffic_error = None
        try:
            deadline = time.monotonic() + 16
            while time.monotonic() < deadline:
                if window.done():
                    window.result()
                    raise RuntimeError("Okno testowe zakończyło się przed rozpoczęciem ruchu.")
                if read_status("cloud")["state"] == "down":
                    break
                time.sleep(1)
            else:
                raise RuntimeError("Nie udało się potwierdzić zatrzymania aplikacji Cloud.")
            set_message("API Cloud jest zatrzymane. Kiosk wysyła żądania testowe…", step=3)
            traffic = remote("edge", "traffic", 56)
        except RuntimeError as exc:
            traffic_error = exc
        set_message("Czekam, aż Cloud uruchomi się ponownie…", step=4)
        restored = window.result()
    set_check("cloud", "running")
    for _ in range(12):
        if read_status("cloud")["state"] == "up":
            set_check("cloud", "ok")
            break
        time.sleep(2)
    else:
        set_check("cloud", "error")
        raise RuntimeError(f"{traffic}\n{restored}\nCloud nie zgłosił jeszcze stanu zdrowia.")
    set_message("Sprawdzam, czy kiosk znów pobiera repertuar z Cloud…", step=5)
    repertoire = verify_repertoire()
    if traffic_error:
        raise RuntimeError(f"Cloud i kiosk zostały przywrócone.\n{traffic_error}")
    count = re.search(r"Odpowiedzi 503 z kiosku: (\d+)\.", traffic)
    summary = f"Kiosk zwrócił {count[1]} odpowiedzi 503. Repertuar ponownie działa." if count else (
        "Próba zakończona. Kiosk ponownie pobiera repertuar z Cloud."
    )
    return summary, f"{traffic}\n{restored}\n{repertoire}"


def restore_demo():
    for role in ("cloud", "wg", "edge"):
        name = CHECK_LABELS[role]
        set_message(f"Przywracam demo. Sprawdzam {name}…")
        set_check(role, "running")
        try:
            status = read_status(role)
            if status["state"] == "unknown":
                raise RuntimeError(f"{name}: {status['detail']}")
            if status["state"] == "down":
                remote(role, "start", timeout=25)
            deadline = time.monotonic() + 40
            while status["state"] != "up" and time.monotonic() < deadline:
                status = read_status(role)
                if status["state"] != "up":
                    time.sleep(2)
            if status["state"] != "up":
                raise RuntimeError(f"{name}: nie udało się potwierdzić gotowości. {status['detail']}")
        except RuntimeError:
            set_check(role, "error")
            raise
        set_check(role, "ok")

    set_message("Sprawdzam, czy kiosk pobiera repertuar z Cloud…")
    return "Aplikacja przywrócona. Kiosk potwierdził dostęp do repertuaru Cloud.", verify_repertoire()


DEMONSTRATIONS = {"anomaly": anomaly_demo, "restore": restore_demo, "readiness": readiness_demo}


def run_action(action, operation_id):
    message = "Operacja zakończyła się błędem. Sprawdź szczegóły."
    detail = ""
    outcome = "error"
    try:
        if action in DEMONSTRATIONS:
            message, detail = DEMONSTRATIONS[action]()
        else:
            detail = remote(*ACTIONS[action], timeout=25)
            message = "Cloud zwrócił oczekiwaną odmowę HTTP 401." if action == "verify-401" else (
                f"{ACTION_NAMES[action]} · polecenie wykonane."
            )
        outcome = "ok"
    except RuntimeError as exc:
        detail = str(exc)
        failed = next((name for name, result in job["checks"].items() if result == "error"), None)
        if failed:
            message = f"Nie udało się potwierdzić: {CHECK_LABELS[failed]}."
    finally:
        try:
            finish_history(operation_id, outcome, read_all_states(), message)
        except sqlite3.Error:
            message += "\nNie udało się zapisać wyniku w historii."
        finally:
            with job_lock:
                job.update(running=False, message=message, detail=detail, outcome=outcome)


class Handler(BaseHTTPRequestHandler):
    def send_data(self, status, content_type, data, filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, status, value):
        self.send_data(status, "application/json; charset=utf-8", json.dumps(value, ensure_ascii=False).encode())

    def local_host(self):
        return self.headers.get("Host", "") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def token_ok(self):
        return secrets.compare_digest(self.headers.get("X-Cinema-Token", "").encode(), PAGE_TOKEN.encode())

    def do_GET(self):
        if not self.local_host():
            self.send_error(HTTPStatus.FORBIDDEN)
        elif self.path == "/":
            page = (ROOT / "index.html").read_text(encoding="utf-8").replace("__PAGE_TOKEN__", PAGE_TOKEN)
            for name, url in LINKS.items():
                page = page.replace(f"__{name}_URL__", escape(url, quote=True))
            self.send_data(HTTPStatus.OK, "text/html; charset=utf-8", page.encode())
        elif self.path == "/favicon.ico":
            self.send_data(HTTPStatus.OK, "image/x-icon", (ROOT / "favicon.ico").read_bytes())
        elif self.path == "/auditorium.webp":
            self.send_data(HTTPStatus.OK, "image/webp", (ROOT / "auditorium.webp").read_bytes())
        elif self.path == "/panel-overview.js":
            self.send_data(HTTPStatus.OK, "text/javascript; charset=utf-8", (ROOT / "panel-overview.js").read_bytes())
        elif urlsplit(self.path).path == "/overview" and self.token_ok():
            arguments = parse_qs(urlsplit(self.path).query, keep_blank_values=True)
            shows = arguments.get("show", [])
            if arguments and (set(arguments) != {"show"} or len(shows) != 1 or not SHOW_ID.fullmatch(shows[0])):
                self.send_json(HTTPStatus.BAD_REQUEST, {"message": "Niepoprawny identyfikator seansu."})
                return
            self.send_json(HTTPStatus.OK, read_overview(shows[0] if shows else None))
        elif self.path == "/status" and self.token_ok():
            states = read_all_states()
            with job_lock:
                current_job = {**job, "checks": job.get("checks", {}).copy()}
                try:
                    history = history_rows(limit=25)
                except sqlite3.Error:
                    history = None
            self.send_json(HTTPStatus.OK, {"states": states, "job": current_job, "history": history})
        elif self.path == "/history.csv" and self.token_ok():
            try:
                data = history_csv()
            except sqlite3.Error:
                self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"message": "Historia jest niedostępna."})
            else:
                self.send_data(HTTPStatus.OK, "text/csv; charset=utf-8", data, filename="kino-historia.csv")
        else:
            self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self):
        if not self.local_host() or not self.token_ok():
            self.send_error(HTTPStatus.FORBIDDEN)
            return
        action = self.path.removeprefix("/actions/")
        if action not in ACTIONS and action not in DEMONSTRATIONS:
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        with job_lock:
            if job["running"]:
                self.send_json(HTTPStatus.CONFLICT, {"message": "Trwa inna operacja."})
                return
            try:
                operation_id = start_history(action)
            except sqlite3.Error:
                self.send_json(HTTPStatus.SERVICE_UNAVAILABLE, {"message": "Nie udało się zapisać rozpoczęcia operacji."})
                return
            checks = {
                "restore": ("cloud", "wg", "edge", "repertoire"),
                "anomaly": ("cloud", "repertoire"),
                "readiness": READINESS_CHECKS,
            }.get(action, ())
            job.update(
                id=operation_id, running=True, action=action, message="Wykonuję operację przez SSH…",
                step=0, checks=dict.fromkeys(checks, "pending"), detail="", outcome=None, overview=None,
            )
        threading.Thread(target=run_action, args=(action, operation_id), daemon=True).start()
        self.send_json(HTTPStatus.ACCEPTED, {"message": "Przyjęto operację."})


if __name__ == "__main__":
    if not all(SSH_TARGET.fullmatch(host) for host in HOSTS.values()):
        raise SystemExit("Ustaw cele SSH w formacie użytkownik@adres.")
    if not KEY.is_file() or not KNOWN_HOSTS.is_file():
        raise SystemExit("Brakuje klucza SSH lub pliku known_hosts. Sprawdź ścieżki w instrukcji.")
    try:
        IPv4Address(EDGE_GUARD_IP)
        IPv4Address(CLOUD_WG_IP)
        IPv4Address(EDGE_AGENT_IP)
    except ValueError as exc:
        raise SystemExit("Ustaw poprawne adresy IPv4 dla kontroli WireGuarda i agenta Portainera.") from exc
    for name, url in LINKS.items():
        destination = urlsplit(url)
        if destination.scheme not in ("http", "https") or not destination.hostname or destination.username is not None:
            raise SystemExit(f"Ustaw adres {name} panelu jako HTTP(S) bez danych logowania.")
    print(f"Panel działa na Runnerze pod http://127.0.0.1:{PORT}", flush=True)
    with ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as server:
        initialize_history()
        server.serve_forever()
