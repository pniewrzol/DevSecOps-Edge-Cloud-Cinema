# Kino Edge–Cloud

Projekt WSTI PZBI, temat 04 „DevSecOps — bezpieczne wdrażanie aplikacji Edge–Cloud”.
W fikcyjnym kinie można zarezerwować miejsce na stronie albo w kiosku. Strona, API i baza PostgreSQL działają na VM Cloud, a kiosk na VM Edge. GitHub Actions testuje i skanuje obraz aplikacji, a po udanych kontrolach może wdrożyć ten sam obraz na obie maszyny. [Jak działa projekt](docs/opis-projektu.md)

- **M3 i M4** — potwierdziliśmy wdrożenie na obu VM, działanie kiosku offline i alert po odłączeniu tunelu. [Wyniki M3](docs/m3/m3-plan-prac.md#stan-na-8-grudnia-2026-r) · [Wyniki M4](docs/m4/m4-monitoring-i-ai.md#odbiór-m4--11-grudnia-2026-r)
- **M5** — automatyczny powrót do poprzedniego wydania potwierdziliśmy na Proxmoxie. Ręczne cofnięcie sprawdziliśmy w testach z symulowanym SSH i Dockerem. [Dowody M5](docs/m5/m5-testy-i-odpornosc.md)
- **M6** — przygotowaliśmy procedurę odtworzenia i audytu. Wynik próby z kopii jest do zapisania. [Instrukcja M6](docs/m6/m6-odtworzenie-i-audyt.md)

[Panel demonstracyjny na Runnerze](scripts/kino-panel-demo/README.md) sprawdza gotowość pokazu, pozwala przeprowadzić próbę awarii i prowadzi do metryk w Grafanie. Instaluje się go osobno na VM Runner.

| Etap | Materiały |
| --- | --- |
| M1 | [Karta projektu i skład zespołu](docs/m1/m1-karta-projektu.md) |
| M2 | [Architektura i przepływ danych](docs/m2/m2-architektura.md) · [Model zagrożeń](docs/m2/m2-model-zagrozen.md) · [Backlog](docs/m2/m2-backlog.md) · [Dowód wykonalności](docs/m2/m2-dowod-wykonalnosci.md) |
| M3 | [Plan prac i podział zadań](docs/m3/m3-plan-prac.md) · [Infrastruktura demonstracyjna](docs/m3/m3-infrastruktura.md) · [Wdrożenie Cloud i Edge](docs/m3/m3-wdrozenie.md) |
| M4 | [Monitoring i ocena AI](docs/m4/m4-monitoring-i-ai.md) |
| M5 | [Testy, odporność i rollback](docs/m5/m5-testy-i-odpornosc.md) |
| M6 | [Odtworzenie środowiska i audyt](docs/m6/m6-odtworzenie-i-audyt.md) |
| Praca zespołu | [Dziennik decyzji i raport postępu](docs/dziennik-decyzji.md) |

Dokumenty etapów trzymamy w `docs/mN/` i nazywamy `mN-nazwa-dokumentu.md`. Używamy małych liter, myślników i nazw bez polskich znaków. Kod próby jest w `poc/`. Numery zadań mają format `KINO-01`. Gałąź robocza może mieć nazwę `kino-01-repertuar`. Każde zadanie ma właściciela, kryterium odbioru i przegląd drugiej osoby. Przed spotkaniami aktualizujemy backlog i dziennik decyzji oraz udostępniamy materiały do przeglądu.

Wymagania projektu opracowano na podstawie [katalogu tematów WSTI](docs/WSTI_PZBI_katalog_8_projektow.pdf) (temat 04) i [planu przedmiotu](docs/WSTI_PZBI_plan_przedmiotu.pdf) (sekcje 2–7 i 9).

## Uruchomienie aplikacji na komputerze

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

Testy aplikacji uruchom z katalogu repozytorium poleceniem `.venv/bin/python -m unittest discover -s tests -v`. Używają tymczasowej bazy SQLite. Wyniki lokalne i próby na demo opisano w [planie M3](docs/m3/m3-plan-prac.md#stan-na-8-grudnia-2026-r).
