import json
import os
import secrets
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from flask import Flask, abort, jsonify, render_template, request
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


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE_URL=os.getenv("DATABASE_URL"),
        CINEMA_CLOUD_URL=os.getenv("CINEMA_CLOUD_URL"),
        MAX_CONTENT_LENGTH=4096,
    )
    if config:
        app.config.update(config)
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)
    cloud_url = app.config["CINEMA_CLOUD_URL"]
    cache = Path(app.config.get("REPERTOIRE_CACHE", instance / "edge-repertoire.json"))
    engine = None
    if not cloud_url:
        database_url = app.config["DATABASE_URL"] or f"sqlite:///{instance / 'kino.sqlite3'}"
        engine = create_engine(database_url)
        metadata.create_all(engine)

    def call_cloud(path, payload=None):
        target = cloud_url.rstrip("/") + path
        upstream = Request(target)
        if payload is not None:
            upstream.data = json.dumps(payload).encode()
            upstream.add_header("Content-Type", "application/json")
        try:
            with urlopen(upstream, timeout=2) as response:
                return json.load(response), response.status
        except HTTPError as error:
            with error:
                if error.code not in (400, 404, 409):
                    raise
                return json.load(error), error.code

    def occupied(seance, connection):
        query = select(booked_seats.c.seat).where(booked_seats.c.show_id == seance)
        return sorted(connection.scalars(query))

    @app.after_request
    def prevent_stale_availability(response):
        if request.path.startswith("/api/") or request.path == "/health":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/")
    def index():
        return render_template("index.html", seat_rows=SEAT_ROWS, kiosk=bool(cloud_url))

    @app.get("/health")
    def health():
        if engine is not None:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        return jsonify(status="ok", role="edge" if cloud_url else "cloud")

    @app.get("/api/repertoire")
    def repertoire():
        if not cloud_url:
            return jsonify(shows=SHOWS, online=True)
        try:
            data, _ = call_cloud("/api/repertoire")
        except (URLError, OSError, ValueError):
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
        return jsonify(error="Rezerwacja jest chwilowo niedostępna."), 503

    @app.errorhandler(404)
    def not_found(_error):
        return jsonify(error="Nie znaleziono seansu lub strony."), 404

    return app
