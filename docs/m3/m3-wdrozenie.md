# M3 — wdrożenie Cloud i Edge

Workflow **Cinema CI and release** sprawdza aplikację i obie konfiguracje Compose.
Buduje jeden obraz, skanuje go i zapisuje SBOM w formacie CycloneDX w artefaktach
GitHub Actions. Po udanej weryfikacji na `main` publikuje sprawdzony obraz w GHCR.
Zadanie wdrożeniowe pobiera na obie VM ten sam obraz po digescie.

## Ustawienia na VM

Na obu Debianach potrzebne są Docker Engine, Compose v2 z `up --wait`, `flock`
i konto wdrożeniowe dostępne przez SSH. Konto musi obsługiwać Dockera i zapisywać
pliki w `/opt/cinema`. Na każdej VM utwórz tam plik `.env` z prawami `0600`.
Jeśli pakiet GHCR jest prywatny, zaloguj konto wdrożeniowe do rejestru z
uprawnieniem do pobrania obrazu.

| VM | Zmienne w `/opt/cinema/.env` |
| --- | --- |
| Cloud | `POSTGRES_PASSWORD` z `openssl rand -hex 32`. Ustaw `CINEMA_CADDY_BIND` na adres Cloud osiągalny z Caddy, a `CINEMA_WIREGUARD_BIND` na adres Cloud w tunelu. Adresy muszą być różne. |
| Edge | Ustaw `CINEMA_CLOUD_URL=http://<adres-Cloud-w-WireGuard>:5000` i `CINEMA_EDGE_BIND` na adres Edge osiągalny z Caddy. |

Domyślnie Compose publikuje porty tylko na pętli zwrotnej. PostgreSQL jest dostępny
dla aplikacji wewnątrz sieci Compose na Cloud. Wolumen `postgres-data` zachowuje
rezerwacje, a `edge-cache` zachowuje repertuar po odtworzeniu kontenera. Zmiana
`POSTGRES_PASSWORD` w pliku po inicjalizacji bazy wymaga również zmiany hasła
użytkownika w PostgreSQL.

Pierwsze uruchomienie tworzy bazę w nowym wolumenie. Jeśli trzeba zachować
rezerwacje z istniejącego demo, przygotuj ich eksport i uzgodnij import przed
przełączeniem. Skoordynuj zatrzymanie starego Gunicorna, żeby zwolnić port 5000
na Cloud. Kiosk na Edge używa portu 5001. Po jego sprawdzeniu przełącz trasę
Caddy na Edge zgodnie z [planem migracji](m3-infrastruktura.md#przeniesienie-kiosku-na-edge).

## Ustawienia GitHub Actions

1. W repozytorium utwórz środowisko `cinema-m3` dla wdrożeń z `main`.
2. Dodaj do niego sekrety `CINEMA_DEPLOY_KEY` (klucz konta wdrożeniowego),
   `CINEMA_KNOWN_HOSTS` (zweryfikowane klucze hostów SSH obu VM) oraz
   `CINEMA_CLOUD_SSH_TARGET` i `CINEMA_EDGE_SSH_TARGET` (adresy w formie
   `użytkownik@host`, standardowy port SSH). Runner musi mieć trasę SSH do obu VM.
   Domyślnie działa na `ubuntu-latest`. W razie potrzeby ustaw zmienną repozytorium
   `CINEMA_DEPLOY_RUNNER` na etykietę runnera z dostępem do sieci wdrożeniowej,
   przeznaczonego do zaufanych workflow.
3. Po przygotowaniu obu VM ustaw zmienną repozytorium `CINEMA_DEPLOY_ENABLED=true`
   i uruchom workflow ręcznie na najnowszym `main`. Cloud wdraża się przed Edge.
   Podsumowanie przebiegu wyświetla digest, a logi obu wdrożeń zawierają ten sam
   identyfikator wydania. Na VM `/opt/cinema/.release.env` zapisuje parametry
   ostatniego wdrożenia, które przeszło kontrolę zdrowia.

Na PR workflow buduje, testuje i skanuje obraz. Bandit blokuje wydanie dla
poziomu HIGH, a Trivy dla CRITICAL. Błąd skanera lub generowania SBOM zatrzymuje
publikację i wdrożenie. Na odbiorze uruchom workflow na `main` z opcją
`simulate_scan_error`. Trivy dostanie nieistniejące archiwum, a GitHub Actions ma
pominąć oba kolejne zadania. Porównaj digest działających kontenerów przed i po
próbie.

## Sprawdzenie wydania

- Porównaj digest aplikacji oraz wyniki `/health` dla Cloud i Edge.
- Powtórz z WWW i kiosku rezerwację tego samego wolnego fotela. Obie strony
  korzystają z Cloud i tylko jedna próba powinna dostać kod.
- Przerwij WireGuard po zapisaniu repertuaru w kiosku. Kiosk ma pokazać cache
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
