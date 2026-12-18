# M3 — wdrożenie Cloud i Edge

Workflow **Cinema CI and release** sprawdza aplikację i obie konfiguracje Compose.
Buduje jeden obraz, skanuje go i zapisuje SBOM w formacie CycloneDX w artefaktach
GitHub Actions. Po udanej weryfikacji na `main` publikuje sprawdzony obraz w GHCR.
Pierwsze demo z 7 grudnia wdrożono ręcznie. 8 grudnia GitHub Actions automatycznie wdrożył ten sam obraz po digescie na obie VM i sprawdził działanie obu aplikacji. [Wdrożenie #10](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/48167906968) · [Próba blokady #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268)

## Ustawienia na VM

Na obu Debianach potrzebne są Docker Engine, `docker compose` z obsługą `up --wait`, `flock`
i konto wdrożeniowe dostępne przez SSH. Konto musi obsługiwać Dockera i zapisywać
pliki w `/opt/cinema`. Na każdej VM utwórz tam plik `.env` z prawami `0600`.
Jeśli pakiet GHCR jest prywatny, zaloguj konto wdrożeniowe do rejestru z
uprawnieniem do pobrania obrazu.

| VM | Zmienne w `/opt/cinema/.env` |
| --- | --- |
| Cloud | `POSTGRES_PASSWORD` z `openssl rand -hex 32`. Ustaw `CINEMA_CADDY_BIND` na adres Cloud osiągalny z Caddy, a `CINEMA_WIREGUARD_BIND` na adres Cloud w tunelu. Adresy muszą być różne. |
| Edge | Ustaw `CINEMA_CLOUD_URL=http://<adres-Cloud-w-WireGuard>:5000` i `CINEMA_EDGE_BIND` na adres Edge osiągalny z Caddy. |

Gdy uruchamiasz monitoring M4, ustaw też wspólny `METRICS_TOKEN` w `.env` obu VM.
Na Edge ustaw `CINEMA_EDGE_WIREGUARD_BIND` na adres Edge w tunelu, żeby
Prometheus z Cloud mógł pobierać metryki kiosku na TCP 5001. [Monitoring i konfiguracja tokenu](../m4/m4-monitoring-i-ai.md)

Domyślnie Compose publikuje porty tylko na pętli zwrotnej. PostgreSQL jest dostępny
dla aplikacji wewnątrz sieci Compose na Cloud. Wolumen `postgres-data` zachowuje
rezerwacje, a `edge-cache` zachowuje repertuar po odtworzeniu kontenera. Zmiana
`POSTGRES_PASSWORD` w pliku po inicjalizacji bazy wymaga również zmiany hasła
użytkownika w PostgreSQL.

Pierwsze uruchomienie z pustym wolumenem tworzy nową bazę. Jeśli odtwarzasz
środowisko, w którym mają zostać wcześniejsze rezerwacje, przygotuj kopię bazy
do importu. Na działających VM zachowaj istniejące wolumeny. Caddy kieruje już
ruch strony i API na Cloud (5000), a ruch kiosku na Edge (5001). [Schemat infrastruktury](m3-infrastruktura.md#jak-biegnie-ruch)

## Ręczne wdrożenie awaryjne

7 grudnia pierwsze demo uruchomiono ręcznie z obrazu z przebiegu #5. Przy ponownym wdrożeniu wybierz sprawdzone wydanie i skopiuj pełny adres obrazu wraz z digestem widoczny w podsumowaniu zadania `publish`. Użyj tego samego adresu na obu VM. [Przebieg pierwszego wydania #5](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47821778926)

Skopiuj `deploy/compose.cloud.yaml` na Cloud i `deploy/compose.edge.yaml` na Edge do `/opt/cinema`. Użyj plików z wersji odpowiadającej wybranemu wydaniu. W terminalu danej VM ustaw `ROLE=cloud` albo `ROLE=edge`. Poniższe polecenia sprawdzają ustawienia i pobierają obrazy przed uruchomieniem kontenerów.

```bash
cd /opt/cinema
read -r -p 'Wklej pełny adres obrazu z GHCR: ' CINEMA_IMAGE &&
[[ "$CINEMA_IMAGE" =~ ^ghcr\.io/pniewrzol/devsecops-edge-cloud-cinema@sha256:[0-9a-f]{64}$ ]] &&
export CINEMA_IMAGE &&
docker compose --env-file .env -f "compose.$ROLE.yaml" config --quiet &&
docker compose --env-file .env -f "compose.$ROLE.yaml" pull
```

1. W tym samym terminalu uruchom `docker compose --env-file .env -f "compose.$ROLE.yaml" up -d --wait --wait-timeout 120`. Zacznij od Cloud i sprawdź `/health`. Następnie uruchom Edge i sprawdź `/health` oraz `/api/repertoire`. Wynik `online: true` potwierdza, że kiosk odczytuje dane z Cloud.
2. Przez istniejące publiczne trasy sprawdź logowanie i wykonaj próbną rezerwację. Przy odtwarzaniu środowiska od zera użyj tras ze schematu infrastruktury.
3. Porównaj uruchomiony obraz na obu VM poleceniem `docker ps --filter label=com.docker.compose.service=app --format '{{.Names}} {{.Image}}'`. Oczekiwany jest ten sam digest obrazu aplikacji.

### Historia pierwszego przełączenia

Przy migracji z pierwszego dema wyłączono procesy Gunicorn i przełączono trasę
kiosku w Caddy z Cloud na Edge. Dziś te informacje pomagają rozpoznać starą
konfigurację, na przykład gdy Gunicorn zajmuje port 5000. [Stan infrastruktury](m3-infrastruktura.md#co-działa-na-proxmoxie)

## Ustawienia GitHub Actions

1. W repozytorium utwórz środowisko `cinema-m3` dla wdrożeń z `main`.
2. Dodaj do niego sekrety `CINEMA_DEPLOY_KEY` (klucz konta wdrożeniowego),
   `CINEMA_KNOWN_HOSTS` (zweryfikowane klucze hostów SSH obu VM) oraz
   `CINEMA_CLOUD_SSH_TARGET` i `CINEMA_EDGE_SSH_TARGET` (adresy w formie
   `użytkownik@host`, standardowy port SSH). Runner musi mieć trasę SSH do obu VM.
   Domyślnie potok wybiera `ubuntu-latest`. W tym środowisku ustaw zmienną repozytorium
   `CINEMA_DEPLOY_RUNNER` na etykietę własnego runnera z dostępem do sieci wdrożeniowej,
   przeznaczonego do zaufanych workflow. Repozytorium jest publiczne. Sama etykieta runnera służy do wyboru maszyny. Przed podłączeniem runnera z dostępem do prywatnej sieci potwierdź sposób ograniczenia go do zaufanych zadań wdrożeniowych.
3. Po przygotowaniu obu VM ustaw zmienną repozytorium `CINEMA_DEPLOY_ENABLED=true`
   i uruchom workflow ręcznie na najnowszym `main`. Cloud wdraża się przed Edge.
   Podsumowanie przebiegu wyświetla digest, a logi obu wdrożeń zawierają ten sam
   identyfikator wydania. Na VM `/opt/cinema/.release.env` zapisuje parametry
   ostatniego wdrożenia, które przeszło kontrolę zdrowia.

Ostatni potwierdzony przebieg podczas przeglądu dokumentacji to #35. GitHub Actions zakończył weryfikację, publikację i wdrożenie aplikacji. Panel demonstracyjny instaluje się na Runnerze osobno. [Przebieg #35](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/50146039494) · [Instrukcja panelu](../../scripts/kino-panel-demo/README.md)

Na PR workflow buduje, testuje i skanuje obraz. Bandit blokuje wydanie dla
poziomu HIGH, a Trivy dla CRITICAL. Błąd skanera lub generowania SBOM zatrzymuje
publikację i wdrożenie. Aby powtórzyć próbę blokady, uruchom workflow na `main` z opcją
`simulate_scan_error` i zostaw pozostałe opcje wyłączone. Trivy dostanie nieistniejące archiwum, a GitHub Actions ma
pominąć oba kolejne zadania. Porównaj digest działających kontenerów przed i po
próbie.

## Sprawdzenie wydania

- Porównaj digest aplikacji i wyniki `/health` na obu VM. `/health` kiosku potwierdza, że proces działa. Połączenie z API Cloud potwierdza `online: true` w `/api/repertoire` kiosku.
- Powtórz z WWW i kiosku rezerwację tego samego wolnego fotela. Obie strony
  korzystają z Cloud i tylko jedna próba powinna dostać kod.
- Po zapisaniu repertuaru w kiosku zatrzymaj na Edge usługę WireGuard z konsoli VM. Zachowaj plik konfiguracji tunelu. Kiosk ma pokazać cache
  i odmówić rezerwacji, a WWW ma nadal przyjmować rezerwacje. Po przywróceniu
  połączenia sprawdź ponownie rezerwację z kiosku.
- Zapisz odnośnik do poprawnego przebiegu, jego SBOM i log z próby blokady.
  Metryki i logi można powiązać przez identyfikator `run_id-run_attempt`.

Lokalnie można sprawdzić konfiguracje na tym samym silniku Docker poleceniami:

```bash
docker build --tag cinema:ci .
bash tests/smoke-compose.sh cinema:ci
```

Test korzysta z osobnych projektów Compose i lokalnych portów 5000 oraz 5001.
Symuluje utratę połączenia kiosku przez odłączenie kontenera od sieci testowej.
