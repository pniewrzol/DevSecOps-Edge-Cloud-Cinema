# M5 — testy, odporność i rollback

**Planowany odbiór: 15 stycznia 2027 r.** Zakres etapu obejmuje zadanie [KINO-09](../m2/m2-backlog.md) — przygotowanie i sprawdzenie ścieżki rollbacku po błędzie zdrowia, kontrolowane próby błędu skanu lub budowy, testy odmowy dostępu oraz zestawienie usterek i działań korygujących.

## Mechanizm rollbacku i ślady audytowe

Wdrożenia na Cloud i Edge realizują dwa uzupełniające się skrypty działające z blokadą `flock` w katalogu stanu `/opt/cinema` (lub `CINEMA_STATE_DIR` w testach):

1. **Automatyczny rollback węzła w [release.sh](../../deploy/release.sh):**
   - Przed aktualizacją zapisuje bieżący sprawdzony stan (`.release.env` oraz `compose.<rola>.yaml`) do `.release.prev.env` i `compose.<rola>.prev.yaml`.
   - Weryfikuje składnię Compose i pobiera obraz o zadanym digescie `@sha256:...`.
   - Jeśli `docker compose up -d --wait --wait-timeout 120` nie powiedzie się lub uruchomiony kontener nie ma docelowego digestu, skrypt przywraca `compose.<rola>.prev.yaml`, odtwarza poprzedni kontener z `.release.prev.env`, zapisuje zdarzenia w `.deploy-history.log` i kończy się kodem błędu, aby zatrzymać potok CI.
2. **Rollback międzywęzłowy i ręczny w [rollback.sh](../../deploy/rollback.sh) oraz [workflow wydania](../../.github/workflows/release.yml):**
   - Jeśli wdrożenie `cloud` zakończy się sukcesem, a `edge` zawiedzie kontrolę zdrowia, zadanie `deploy` w GitHub Actions automatycznie wywołuje `deploy/rollback.sh cloud` przez SSH na Cloud, przywracając oba węzły do tej samej poprzedniej wersji (zapobiega alarmowi `ReleaseVersionMismatch`).
   - Uruchomienie workflow przez `workflow_dispatch` z flagą `rollback=true` na gałęzi `main` uruchamia dedykowane zadanie `rollback` (w środowisku `cinema-m3`), które przywraca poprzedni zapisany stan na Cloud i Edge oraz zapisuje wynik w podsumowaniu przebiegu (`GITHUB_STEP_SUMMARY`).
   - W trybie awaryjnym na VM można uruchomić `sudo bash deploy/rollback.sh cloud` / `edge` bezpośrednio z konsoli lub wskazać konkretny zatwierdzony digest jako argument.

### Ślady audytowe wydań i odmów

| Artefakt / log | Lokalizacja | Co zapisuje |
| --- | --- | --- |
| Bieżące wydanie | `/opt/cinema/.release.env` | `CINEMA_IMAGE` (`@sha256:...`), `CINEMA_REVISION`, `CINEMA_RELEASE` |
| Poprzednie wydanie | `/opt/cinema/.release.prev.env`, `compose.<rola>.prev.yaml` | Ostatni zdrowy obraz i odpowiadająca mu konfiguracja Compose |
| Historia wdrożeń i rollbacków | `/opt/cinema/.deploy-history.log` | Znacznik czasu UTC, `action` (`deploy`, `auto_rollback`, `manual_rollback`), `role`, `status`, `release`, `revision`, `image` |
| Logi aplikacji i bezpieczeństwa | `stdout` kontenera (`cinema.telemetry`) | Strukturalny JSON ze znacznikiem czasu, `role`, `release`, `revision`, zdarzeniem `http_request` lub `metrics_auth_denied` (bez kodów rezerwacji i tokenów) |
| Artefakty i podsumowanie CI | GitHub Actions (`verify`, `publish`, `deploy`, `rollback`) | CycloneDX SBOM (`cinema-sbom-<attempt>`), digest opublikowanego obrazu, powód blokady lub wynik rollbacku |

## Plan testów i dowody M5

| Obszar | Scenariusz testowy | Sposób weryfikacji w repozytorium | Stan w repozytorium / próba na VM |
| --- | --- | --- | --- |
| **Kontrolowany błąd skanu / budowy** | Błąd Trivy lub znalezisko `CRITICAL` / Bandit `HIGH` zatrzymuje `verify`, a `publish` i `deploy` są pominięte | [release.yml](../../.github/workflows/release.yml) (`simulate_scan_error`), [m2-bramka-wydania.py](../../poc/m2-bramka-wydania.py), `WorkflowAndSecretsSecurityTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) | Przebieg [#6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268) potwierdzony wcześniej w M3; do powtórzenia z aktualnym potokiem przed odbiorem 15.01 |
| **Cofnięcie po błędzie zdrowia (Cloud / Edge)** | Wdrożenie obrazu ze zwracającym błąd `/health` (HTTP 500) nie przechodzi `up --wait`; następuje powrót do poprzedniego digestu z zachowaniem rezerwacji w PostgreSQL | [smoke-rollback.sh](../../tests/smoke-rollback.sh) (uruchamiany także w CI `verify`) oraz `DeploymentRollbackScriptTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) | Zaimplementowane i zautomatyzowane w CI; próba na docelowych VM Proxmoxa do wykonania przy odbiorze M5 |
| **Rollback międzywęzłowy i ręczny** | Błąd na `edge` po udanym `cloud` wycofuje `cloud`; `workflow_dispatch` z `rollback=true` cofa oba węzły | `WorkflowAndSecretsSecurityTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) i zadanie `rollback` w [release.yml](../../.github/workflows/release.yml) | Zaimplementowane w workflow i `deploy/rollback.sh`; próbny przebieg `workflow_dispatch` na VM do wykonania |
| **Odmowa dostępu do `/metrics` i eksportera AI** | Brak nagłówka `Authorization`, zły schemat (`Basic`), pusty lub błędny token Bearer zwracają `401`, logują `metrics_auth_denied` i nie ujawniają tokenu | `AccessDenialAndInputValidationTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py), [test_cinema.py](../../tests/test_cinema.py), [test_ai.py](../../tests/test_ai.py), [smoke-compose.sh](../../tests/smoke-compose.sh) | Pokryte testami automatycznymi; reguła alertowa `MetricsUnauthorizedAccessAttempt` w [alerts.yml](../../monitoring/prometheus/alerts.yml) |
| **Odmowa niepoprawnych żądań i izolacja etykiet** | Ładunek > 4096 B (`413`), niedozwolone metody HTTP (`405`), błędne miejsca (`400`), nieznany seans (`404`), próba wstrzyknięcia ścieżki do metryk (`route="other"`) | `AccessDenialAndInputValidationTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) i `test_invalid_inputs` w [test_cinema.py](../../tests/test_cinema.py) | Pokryte testami automatycznymi |
| **Ograniczenie uprawnień potoku i brak sekretów** | `verify` ma wyłącznie `contents: read`; PR nie uruchamia `publish`, `deploy` ani `rollback`; tagi bez `@sha256` są odrzucane; brak sekretów w Compose i workflow | `WorkflowAndSecretsSecurityTest` i `DeploymentRollbackScriptTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) | Pokryte testami automatycznymi |
| **Odporność równoczesna i tryb offline** | Równoczesne zajęcie tego samego fotela z WWW i kiosku (`201` + `409`), praca kiosku offline na cache (`online: false`, `503`) przy działającym Cloud | [test_cinema.py](../../tests/test_cinema.py), [smoke-compose.sh](../../tests/smoke-compose.sh), [demo_m4.py](../../scripts/demo_m4.py) | Pokryte testami automatycznymi i potwierdzone na VM w M3/M4 |

### Jak uruchomić testy lokalnie

```bash
python -m unittest discover -s tests -v
docker build --tag cinema:ci .
bash tests/smoke-compose.sh cinema:ci
bash tests/smoke-monitoring.sh
bash tests/smoke-rollback.sh cinema:ci
```

## Lista usterek i działań korygujących

| ID | Wykryta usterka / luka | Wpływ | Działanie korygujące | Stan |
| --- | --- | --- | --- | --- |
| **U-01** | Brak zapisu poprzedniego stanu Compose i automatycznego powrotu po błędzie `/health` w `release.sh` (oraz ryzyko rozjazdu wersji Cloud/Edge przy błędzie na Edge) | Nieudane wdrożenie mogło pozostawić uszkodzony kontener na Cloud lub niezgodne wersje między węzłami | Dodano zapis `.release.prev.env` i `compose.<rola>.prev.yaml`, automatyczny rollback w [release.sh](../../deploy/release.sh), skrypt [rollback.sh](../../deploy/rollback.sh) oraz wycofanie Cloud przy błędzie Edge w [release.yml](../../.github/workflows/release.yml) | Naprawione w repozytorium (do próby na VM) |
| **U-02** | Brak ochrony gałęzi `main` oraz brak wymaganych recenzentów / ograniczeń gałęzi dla środowiska `cinema-m3` w ustawieniach GitHuba ([model zagrożeń](../m2/m2-model-zagrozen.md#stan-ustawień-githuba--12-grudnia-2026-r)) | Możliwość bezpośredniego wypchnięcia zmian na `main` z pominięciem PR lub uruchomienia wdrożenia bez dodatkowej akceptacji | Włączyć Branch Protection / Rulesets na `main` (wymagane statusy `verify`, blokada force-push) oraz regułę zatwierdzania w środowisku `cinema-m3` | Otwarte — ustawienia po stronie repozytorium GitHub (przegląd do M6) |
| **U-03** | Niepotwierdzona widoczność pakietu GHCR w ustawieniach konta właściciela | Potencjalne niespójne wymagania uwierzytelniania przy pobieraniu obrazu przez VM | Sprawdzić ustawienia widoczności pakietu GHCR na koncie właściciela i potwierdzić politykę tokenu odczytu na VM | Otwarte — do weryfikacji w M6 |
| **U-04** | Brak udokumentowanego próbnego odtworzenia całego środowiska z kopii zapasowych ([infrastruktura](../m3/m3-infrastruktura.md#wyniki-sprawdzeń-i-źródła)) | Niezweryfikowany czas odtworzenia (RTO) z kopii Proxmoxa/CHR/PostgreSQL | Wykonać próbne odtworzenie w odizolowanej sieci testowej i zapisać wynik w materiałach audytu | Otwarte — zaplanowane w ramach M6 (`KINO-10`) |
| **U-05** | Testy jednostkowe uruchamiające lokalny serwer TCP (`make_server`) wymagają uprawnień do otwierania gniazd pętli zwrotnej | W restrykcyjnych środowiskach lokalnych bez dostępu do gniazd część testów integracyjnych zgłasza błąd połączenia | Uruchamiać pełną weryfikację w środowisku z obsługą loopback lub w potoku CI GitHub Actions (`ubuntu-latest`) | Rozpoznane ograniczenie środowiska testowego |

[Backlog](../m2/m2-backlog.md) · [Model zagrożeń](../m2/m2-model-zagrozen.md) · [Dziennik decyzji](../dziennik-decyzji.md)
