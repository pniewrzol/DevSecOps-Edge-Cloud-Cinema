import json
import logging
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import Flask, Response, abort, g, jsonify, render_template, request
from sqlalchemy import (
    Column, ForeignKey, MetaData, String, Table, create_engine, select, text,
)
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

ROWS = "ABCDEF"
SEAT_ROWS = [[f"{row}{number}" for number in range(1, 15)] for row in ROWS]
SEATS = {seat for row in SEAT_ROWS for seat in row}
SHOWS = (
    {"id": "puls-1730", "title": "Puls miasta", "genre": "Thriller", "duration": "108 min",
     "time": "17:30", "hall": "Sala 1"},
    {"id": "orbita-1945", "title": "Poza orbitą", "genre": "Science fiction", "duration": "124 min",
     "time": "19:45", "hall": "Sala 1"},
    {"id": "lato-2115", "title": "Ostatnie lato", "genre": "Dramat", "duration": "96 min",
     "time": "21:15", "hall": "Sala 2"},
)
SHOW_IDS = {show["id"] for show in SHOWS}
TRACKED_ROUTES = frozenset({
    "/",
    "/api/repertoire",
    "/api/showings/<seance>/seats",
    "/api/showings/<seance>/reservations",
})
ALLOWED_METHODS = frozenset({"GET", "POST", "HEAD", "OPTIONS"})
DURATION_BUCKETS = (0.01, 0.025, 0.05, 0.1, 0.25, 0.4, 0.5, 0.75, 1.0, 2.5, 5.0)
SAFE_LABEL_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
SAFE_ADDR_RE = re.compile(r"[^0-9a-fA-F.:]")

telemetry_logger = logging.getLogger("cinema.telemetry")
if not telemetry_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("%(message)s"))
    telemetry_logger.addHandler(_handler)
telemetry_logger.setLevel(logging.INFO)

metadata = MetaData()
reservations = Table(
    "reservations", metadata,
    Column("code", String(16), primary_key=True),
    Column("show_id", String(32), nullable=False),
)
booked_seats = Table(
    "booked_seats", metadata,
    Column("show_id", String(32), primary_key=True),
    Column("seat", String(3), primary_key=True),
    Column("code", ForeignKey("reservations.code"), nullable=False),
)


def _safe_label(value, default="unknown"):
    if isinstance(value, str) and SAFE_LABEL_RE.fullmatch(value):
        return value
    return default


def _safe_remote_addr(value):
    cleaned = SAFE_ADDR_RE.sub("", str(value or "unknown"))[:45]
    return cleaned or "unknown"


class MetricsRegistry:
    def __init__(self, role, release, revision):
        self._lock = Lock()
        self.role = _safe_label(role, "cloud")
        self.release = _safe_label(release, "local")
        self.revision = _safe_label(revision, "local")
        self.start_time = time.time()
        self._request_counts = {}
        self._duration_buckets = {}
        self._duration_sums = {}
        self._duration_counts = {}
        self._auth_failures = 0
        self._cloud_online = None

    def observe_request(self, method, route, status_code, duration):
        status_class = f"{status_code // 100}xx" if 100 <= status_code <= 599 else "other"
        key = (method, route, status_class)
        with self._lock:
            self._request_counts[key] = self._request_counts.get(key, 0) + 1
            buckets = self._duration_buckets.setdefault(route, [0] * (len(DURATION_BUCKETS) + 1))
            for idx, bound in enumerate(DURATION_BUCKETS):
                if duration <= bound:
                    buckets[idx] += 1
            buckets[-1] += 1
            self._duration_sums[route] = self._duration_sums.get(route, 0.0) + duration
            self._duration_counts[route] = self._duration_counts.get(route, 0) + 1

    def record_auth_failure(self):
        with self._lock:
            self._auth_failures += 1

    def set_cloud_online(self, online):
        with self._lock:
            self._cloud_online = 1 if online else 0

    def render(self):
        with self._lock:
            request_counts = sorted(self._request_counts.items())
            duration_routes = sorted(self._duration_buckets.keys())
            duration_buckets = {route: list(self._duration_buckets[route]) for route in duration_routes}
            duration_sums = {route: self._duration_sums[route] for route in duration_routes}
            duration_counts = {route: self._duration_counts[route] for route in duration_routes}
            auth_failures = self._auth_failures
            cloud_online = self._cloud_online

        lines = [
            "# HELP cinema_build_info Release and revision metadata for the running Cinema instance.",
            "# TYPE cinema_build_info gauge",
            f'cinema_build_info{{role="{self.role}",release="{self.release}",revision="{self.revision}"}} 1',
            "# HELP cinema_app_start_time_seconds Unix timestamp when the application started.",
            "# TYPE cinema_app_start_time_seconds gauge",
            f'cinema_app_start_time_seconds{{role="{self.role}",release="{self.release}"}} {self.start_time:.3f}',
            "# HELP cinema_metrics_auth_failures_total Unauthorized attempts to read /metrics.",
            "# TYPE cinema_metrics_auth_failures_total counter",
            f'cinema_metrics_auth_failures_total{{role="{self.role}"}} {auth_failures}',
        ]
        if cloud_online is not None:
            lines.extend([
                "# HELP cinema_edge_cloud_online Edge reachability of Cloud API (1=online, 0=offline).",
                "# TYPE cinema_edge_cloud_online gauge",
                f'cinema_edge_cloud_online{{role="{self.role}"}} {cloud_online}',
            ])

        lines.extend([
            "# HELP cinema_http_requests_total Total application HTTP requests by method, route, and status class.",
            "# TYPE cinema_http_requests_total counter",
        ])
        for (method, route, status_class), count in request_counts:
            lines.append(
                f'cinema_http_requests_total{{role="{self.role}",method="{method}",'
                f'route="{route}",status_class="{status_class}"}} {count}'
            )

        lines.extend([
            "# HELP cinema_http_request_duration_seconds Application HTTP request latency in seconds.",
            "# TYPE cinema_http_request_duration_seconds histogram",
        ])
        for route in duration_routes:
            buckets = duration_buckets[route]
            for idx, bound in enumerate(DURATION_BUCKETS):
                lines.append(
                    f'cinema_http_request_duration_seconds_bucket{{role="{self.role}",'
                    f'route="{route}",le="{bound}"}} {buckets[idx]}'
                )
            lines.append(
                f'cinema_http_request_duration_seconds_bucket{{role="{self.role}",'
                f'route="{route}",le="+Inf"}} {buckets[-1]}'
            )
            lines.append(
                f'cinema_http_request_duration_seconds_sum{{role="{self.role}",'
                f'route="{route}"}} {duration_sums[route]:.6f}'
            )
            lines.append(
                f'cinema_http_request_duration_seconds_count{{role="{self.role}",'
                f'route="{route}"}} {duration_counts[route]}'
            )

        return "\n".join(lines) + "\n"


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE_URL=os.getenv("DATABASE_URL"),
        CINEMA_CLOUD_URL=os.getenv("CINEMA_CLOUD_URL"),
        CINEMA_RELEASE=os.getenv("CINEMA_RELEASE", "local"),
        CINEMA_REVISION=os.getenv("CINEMA_REVISION", "local"),
        METRICS_TOKEN=os.getenv("METRICS_TOKEN"),
        MAX_CONTENT_LENGTH=4096,
    )
    if config:
        app.config.update(config)
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)
    cloud_url = app.config["CINEMA_CLOUD_URL"]
    role = "edge" if cloud_url else "cloud"
    metrics = MetricsRegistry(
        role=role,
        release=app.config.get("CINEMA_RELEASE"),
        revision=app.config.get("CINEMA_REVISION"),
    )
    cache = Path(app.config.get("REPERTOIRE_CACHE", instance / "edge-repertoire.json"))
    engine = None
    if not cloud_url:
        database_url = app.config["DATABASE_URL"] or f"sqlite:///{instance / 'kino.sqlite3'}"
        engine = create_engine(database_url)
        metadata.create_all(engine)

    def emit_log(level, event, **fields):
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "event": event,
            "role": metrics.role,
            "release": metrics.release,
            "revision": metrics.revision,
            **fields,
        }
        telemetry_logger.log(level, json.dumps(payload, separators=(",", ":"), sort_keys=True))

    def is_metrics_authorized():
        expected = app.config.get("METRICS_TOKEN")
        if not isinstance(expected, str) or not expected:
            return False
        header = request.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        provided = header[7:]
        if not provided:
            return False
        return secrets.compare_digest(provided, expected)

    def call_cloud(path, payload=None):
        target = cloud_url.rstrip("/") + path
        upstream = Request(target)
        if payload is not None:
            upstream.data = json.dumps(payload).encode()
            upstream.add_header("Content-Type", "application/json")
        try:
            with urlopen(upstream, timeout=2) as response:
                metrics.set_cloud_online(True)
                return json.load(response), response.status
        except HTTPError as error:
            with error:
                if error.code not in (400, 404, 409):
                    metrics.set_cloud_online(False)
                    raise
                metrics.set_cloud_online(True)
                return json.load(error), error.code

    def occupied(seance, connection):
        query = select(booked_seats.c.seat).where(booked_seats.c.show_id == seance)
        return sorted(connection.scalars(query))

    @app.before_request
    def start_timer():
        g.request_started_at = time.perf_counter()

    @app.after_request
    def after_request_hooks(response):
        if request.path.startswith("/api/") or request.path in ("/health", "/metrics"):
            response.headers["Cache-Control"] = "no-store"
        response.headers.setdefault("X-Content-Type-Options", "nosniff")

        if request.path not in ("/health", "/metrics"):
            started = getattr(g, "request_started_at", None)
            duration = max(0.0, time.perf_counter() - started) if started is not None else 0.0
            rule = request.url_rule.rule if request.url_rule is not None else None
            route = rule if rule in TRACKED_ROUTES else "other"
            method = request.method if request.method in ALLOWED_METHODS else "OTHER"
            metrics.observe_request(method, route, response.status_code, duration)
            emit_log(
                logging.INFO,
                "http_request",
                method=method,
                route=route,
                status_code=response.status_code,
                duration_ms=round(duration * 1000.0, 2),
            )
        return response

    @app.get("/")
    def index():
        return render_template("index.html", seat_rows=SEAT_ROWS, kiosk=bool(cloud_url))

    @app.get("/health")
    def health():
        if engine is not None:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        return jsonify(status="ok", role=role)

    @app.get("/metrics")
    def prometheus_metrics():
        if not is_metrics_authorized():
            metrics.record_auth_failure()
            emit_log(
                logging.WARNING,
                "metrics_auth_denied",
                route="/metrics",
                status_code=401,
                remote_addr=_safe_remote_addr(request.remote_addr),
            )
            return jsonify(error="Brak autoryzacji."), 401, {"WWW-Authenticate": "Bearer"}
        return Response(metrics.render(), mimetype="text/plain; version=0.0.4; charset=utf-8")

    @app.get("/api/repertoire")
    def repertoire():
        if not cloud_url:
            return jsonify(shows=SHOWS, online=True)
        try:
            data, _ = call_cloud("/api/repertoire")
        except (URLError, OSError, ValueError):
            metrics.set_cloud_online(False)
            try:
                shows = json.loads(cache.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                shows = []
            return jsonify(shows=shows, online=False)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=cache.parent, delete=False) as file:
            temporary_path = Path(file.name)
            try:
                json.dump(data["shows"], file)
                file.close()
                temporary_path.replace(cache)
            finally:
                temporary_path.unlink(missing_ok=True)
        return jsonify(data)

    @app.get("/api/showings/<seance>/seats")
    def seats(seance):
        if seance not in SHOW_IDS:
            abort(404)
        if cloud_url:
            return forward(f"/api/showings/{seance}/seats")
        with engine.connect() as connection:
            return jsonify(occupied=occupied(seance, connection))

    @app.post("/api/showings/<seance>/reservations")
    def reserve(seance):
        data = request.get_json(silent=True)
        selection = data.get("seats") if isinstance(data, dict) else None
        if (
            not isinstance(selection, list) or not selection
            or any(not isinstance(seat, str) or seat not in SEATS for seat in selection)
            or len(set(selection)) != len(selection)
        ):
            return jsonify(error="Wybierz poprawne, różne miejsca."), 400
        if seance not in SHOW_IDS:
            abort(404)
        if cloud_url:
            return forward(f"/api/showings/{seance}/reservations", data)
        code = secrets.token_hex(8).upper()
        try:
            with engine.begin() as connection:
                connection.execute(reservations.insert().values(code=code, show_id=seance))
                connection.execute(booked_seats.insert(), [
                    {"show_id": seance, "seat": seat, "code": code}
                    for seat in sorted(selection)
                ])
        except IntegrityError:
            with engine.connect() as connection:
                taken = occupied(seance, connection)
            if set(selection).intersection(taken):
                return jsonify(error="Wybrane miejsce jest już zajęte.", occupied=taken), 409
            raise
        return jsonify(code=code, seats=selection), 201

    def forward(path, payload=None):
        data, status = call_cloud(path, payload)
        return jsonify(data), status

    @app.errorhandler(SQLAlchemyError)
    @app.errorhandler(URLError)
    @app.errorhandler(TimeoutError)
    def unavailable(_error):
        if cloud_url:
            metrics.set_cloud_online(False)
        return jsonify(error="Rezerwacja jest chwilowo niedostępna."), 503

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Nie znaleziono seansu lub strony."), 404

    return app
