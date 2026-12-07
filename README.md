# Kino Edge–Cloud

Projekt WSTI PZBI, temat 04 „DevSecOps: bezpieczne wdrażanie aplikacji Edge–Cloud”.
Budujemy proces bezpiecznego wydawania systemu rezerwacji miejsc w fikcyjnym kinie. Na `main` jest działająca aplikacja rezerwacji i jej testy. Na 7 grudnia 2026 r. demo na Proxmoxie działa po ręcznym wdrożeniu obrazu z GHCR. Strona i API działają z PostgreSQL na VM Cloud, a publiczny kiosk został przełączony na VM Edge. GitHub Actions buduje, sprawdza i publikuje obraz. Automatyczne wdrożenie i pozostałe próby odbiorowe są opisane w [stanie M3](docs/m3/m3-plan-prac.md#stan-na-7-grudnia-2026-r).

[Opis projektu prostymi słowami](docs/opis-projektu.md)

| Etap | Materiały |
| --- | --- |
| M1 | [Karta projektu i skład zespołu](docs/m1/m1-karta-projektu.md) |
| M2 | [Architektura i przepływ danych](docs/m2/m2-architektura.md) · [Model zagrożeń](docs/m2/m2-model-zagrozen.md) · [Backlog](docs/m2/m2-backlog.md) · [Dowód wykonalności](docs/m2/m2-dowod-wykonalnosci.md) |
| M3 | [Plan prac i podział zadań](docs/m3/m3-plan-prac.md) · [Infrastruktura demonstracyjna](docs/m3/m3-infrastruktura.md) · [Wdrożenie Cloud i Edge](docs/m3/m3-wdrozenie.md) |
| Praca zespołu | [Dziennik decyzji i raport postępu](docs/dziennik-decyzji.md) |

Dokumenty etapów trzymamy w `docs/mN/` i nazywamy `mN-nazwa-dokumentu.md`. Używamy małych liter, myślników i nazw bez polskich znaków. Kod próby jest w `poc/`. Numery zadań mają format `KINO-01`. Gałąź robocza może mieć nazwę `kino-01-repertuar`. Każde zadanie ma właściciela, kryterium odbioru i przegląd drugiej osoby. Przed spotkaniami aktualizujemy backlog i dziennik decyzji oraz udostępniamy materiały do przeglądu.

Wymagania projektu opracowano na podstawie katalogu tematów (temat 04) i planu przedmiotu (sekcje 2–7 i 9).

## KINO-04 — repertuar i rezerwacja miejsc

Z katalogu repozytorium uruchom w Bashu:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app run --port 5000
```

Otwórz `http://127.0.0.1:5000/`. Wybierz fikcyjny seans, zaznacz np. A11, A12 i A13, a następnie zarezerwuj miejsca. Potwierdzenie zawiera kod do podania przy kasie. Jeśli inny widz zdążył zająć jedno z wybranych miejsc, plan się odświeży, a żadne miejsce z kolidującego zgłoszenia nie zostanie zapisane.

Lokalne demo zapisuje rezerwacje w `instance/kino.sqlite3`. W roli Cloud ustaw `DATABASE_URL` na adres PostgreSQL w formacie `postgresql+psycopg://użytkownik:hasło@host/baza`. Przy pierwszym starcie aplikacja tworzy tabele we wskazanej bazie. Seanse demonstracyjne są zdefiniowane w aplikacji.

Aby lokalnie uruchomić kiosk obok działającego Cloud, wykonaj w drugim terminalu:

```bash
source .venv/bin/activate
CINEMA_CLOUD_URL=http://127.0.0.1:5000 python -m flask --app app run --port 5001
```

Otwórz `http://127.0.0.1:5001/`, aby pobrać repertuar, następnie zatrzymaj Cloud i odśwież kiosk. Kiosk pokaże ostatni pobrany repertuar z `instance/edge-repertoire.json` i zablokuje rezerwacje. Po przywróceniu połączenia odśwież kiosk. Każda instancja udostępnia `GET /health`, który zwraca stan procesu i jego rolę. W trybie Cloud punkt sprawdza także połączenie z bazą.

Testy aplikacji uruchom z katalogu repozytorium poleceniem `.venv/bin/python -m unittest discover -s tests -v`. Używają tymczasowej bazy SQLite. Wyniki lokalne i próby na demo opisano w [planie M3](docs/m3/m3-plan-prac.md#stan-na-7-grudnia-2026-r).
