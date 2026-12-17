"""Read-only inventory and application probes run on a Cinema VM over SSH."""

import argparse
import json
import re
import socket
import subprocess
from ipaddress import IPv4Address
from pathlib import Path

SHOW_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,31}")
MONITORING_SERVICES = ("prometheus", "grafana", "ai-exporter", "blackbox")
API_READER = """\
import json
import sys
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, ProxyHandler, build_opener

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None

opener = build_opener(ProxyHandler({}), NoRedirect())
for path in sys.argv[1:]:
    result = {"status": None, "data": None}
    try:
        try:
            response = opener.open("http://127.0.0.1:5000" + path, timeout=8)
        except HTTPError as error:
            response = error
        with response:
            result["status"] = response.code
            body = response.read(65537)
        if len(body) > 65536:
            result["error"] = "Odpowiedź przekracza limit podglądu."
        else:
            try:
                result["data"] = json.loads(body)
            except ValueError:
                result["error"] = "Odpowiedź nie jest w formacie JSON."
    except (OSError, URLError):
        result["error"] = "Brak odpowiedzi w czasie próby."
    print(json.dumps(result, ensure_ascii=False))
"""


def host_info():
    try:
        os_release = Path("/etc/os-release").read_text(encoding="utf-8")
        system = next(
            (line.partition("=")[2].strip('"') for line in os_release.splitlines() if line.startswith("PRETTY_NAME=")),
            "Linux",
        )
    except OSError:
        system = "Linux"
    try:
        uptime = int(float(Path("/proc/uptime").read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        uptime = None
    return {"hostname": socket.gethostname(), "system": system, "uptime_seconds": uptime}


def docker(*args, timeout=5):
    result = subprocess.run(
        ("docker", *args), capture_output=True, text=True, timeout=timeout, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.strip()[:300] or "Nie udało się odczytać stanu Dockera.")
    return result.stdout.strip()


def containers(project, services):
    rows = docker("ps", "-a", "--filter", f"label=com.docker.compose.project={project}",
                  "--format", '{{.ID}} {{.Label "com.docker.compose.service"}}').splitlines()
    result = {}
    for key in services:
        matches = [row.split()[0] for row in rows if row.endswith(f" {key}")]
        if not matches:
            continue
        if len(matches) != 1:
            raise RuntimeError(f"Oczekiwano jednego kontenera usługi {key}.")
        fields = json.loads(docker(
            "inspect", "--format",
            '[{{json .Name}},{{json .State.Status}},'
            '{{if .State.Health}}{{json .State.Health.Status}}{{else}}"none"{{end}},'
            '{{.RestartCount}},{{json .State.StartedAt}},{{json .Config.Image}},{{json .Image}},'
            '{{json (index .Config.Labels "org.opencontainers.image.revision")}},'
            '{{json (index .Config.Labels "project.cinema.release")}}]',
            matches[0],
        ))
        name, state, health, restarts, started, image, image_id, revision, release = fields
        result[key] = dict(
            id=matches[0], name=name.lstrip("/"), state=state, health=health,
            restarts=int(restarts), started=started, image=image, image_id=image_id,
            revision=revision, release=release,
        )
    return result


def probe_portainer_agent(address):
    endpoint = (str(address), 9001)
    try:
        with socket.create_connection(endpoint, timeout=2):
            return {"address": f"{endpoint[0]}:{endpoint[1]}", "reachable": True}
    except OSError:
        return {"address": f"{endpoint[0]}:{endpoint[1]}", "reachable": False}


def probe_node(role, show=None, edge_agent=None):
    snapshot = {"host": host_info(), "app": None, "services": {}, "api": {}, "errors": []}
    try:
        selected = containers(f"cinema-{role}", ("app", "postgres") if role == "cloud" else ("app",))
        snapshot["app"] = selected.get("app")
        if role == "cloud":
            snapshot["services"]["postgres"] = selected.get("postgres")
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        snapshot["errors"].append(f"Kontenery: {exc}")

    if role == "cloud":
        if edge_agent is not None:
            snapshot["portainer_agent"] = probe_portainer_agent(edge_agent)
        try:
            found = containers("cinema-monitoring", MONITORING_SERVICES)
            snapshot["services"].update((service, found.get(service)) for service in MONITORING_SERVICES)
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
            snapshot["errors"].append(f"Monitoring: {exc}")

    app = snapshot["app"]
    if not app or app["state"] != "running":
        return snapshot

    endpoints = {"health": "/health", "repertoire": "/api/repertoire"}
    if show:
        endpoints["seats"] = f"/api/showings/{show}/seats"
    try:
        lines = docker("exec", app["id"], "python", "-c", API_READER, *endpoints.values(),
                       timeout=30).splitlines()
        snapshot["api"] = dict(zip(endpoints, map(json.loads, lines), strict=True))
    except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as exc:
        snapshot["errors"].append(f"API: {exc}")
    return snapshot


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("role", choices=("cloud", "edge"))
    parser.add_argument("show", nargs="?")
    parser.add_argument("--edge-agent", type=IPv4Address)
    args = parser.parse_args()
    if args.show is not None and not SHOW_ID.fullmatch(args.show):
        parser.error("Niepoprawny identyfikator seansu.")
    if args.edge_agent is not None and args.role != "cloud":
        parser.error("Agent na Edge jest sprawdzany z VM Cloud.")
    print(json.dumps(probe_node(args.role, args.show, args.edge_agent), ensure_ascii=False))
