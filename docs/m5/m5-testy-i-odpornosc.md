# M5 — testy, odporność i rollback

Odbiór jest zaplanowany na **15 stycznia 2027 r.** Automatyczne cofnięcie wydania sprawdziliśmy na Proxmoxie. Ręczne cofnięcie sprawdziliśmy w testach z symulowanym SSH i Dockerem. Ten dokument zbiera dowody i usterki dla [zadania KINO-09](../m2/m2-backlog.md).

## Mechanizm rollbacku i ślady audytowe

Przed wydaniem potok sprawdza aktualny obraz, identyfikator wydania i stan zdrowia na obu VM. Po wdrożeniu i po cofnięciu sprawdza też, czy kiosk pobiera repertuar z Cloud. Zapisuje sprawdzony obraz wraz z plikiem Compose w katalogu `/opt/cinema/.releases/<wydanie>/`. Jeśli Cloud i Edge są na różnych wersjach, potok przerywa operację przed zmianą kontenerów. Każdy skrypt pracuje z blokadą `flock`.

- **Automatyczny rollback.** Po błędzie wdrożenia [skrypt koordynujący](../../deploy/coordinate.sh) próbuje przywrócić wspólną wersję sprzed wdrożenia na obu VM. Zapisuje powodzenie dopiero po odczytaniu tego samego digestu i zdrowego stanu z obu węzłów. Jeśli któryś węzeł jest niedostępny, podsumowanie zapisuje niepełne odzyskanie. Przebieg wadliwego wdrożenia kończy się błędem także wtedy, gdy powrót się udał.
- **Ręczny rollback z GitHub Actions.** Na `main` uruchom **Cinema CI and release** z opcją `rollback=true`. Potok sprawdza, czy poprzednie wydanie zapisane na obu VM jest takie samo, i przywraca je na obu. Jeśli próba powiedzie się tylko częściowo, potok próbuje wrócić na obu VM do wspólnej wersji z początku tej próby.
- **Awaryjnie na pojedynczej VM** można użyć `bash deploy/rollback.sh cloud` albo `bash deploy/rollback.sh edge` z konta wdrożeniowego. Użyj tego samego konta, które zapisuje stan w `/opt/cinema`. Po awaryjnej zmianie sprawdź wersje i zdrowie obu maszyn.

### Ślady audytowe wydań i odmów

| Artefakt / log | Lokalizacja | Co zapisuje |
| --- | --- | --- |
| Bieżące wydanie | `/opt/cinema/.release.env` | `CINEMA_IMAGE` (`@sha256:...`), `CINEMA_REVISION`, `CINEMA_RELEASE` |
| Archiwum wydań | `/opt/cinema/.releases/<wydanie>/` | Metadane i plik Compose wydania zweryfikowanego na danym węźle |
| Poprzednie wydanie | `/opt/cinema/.release.prev.env`, `compose.<rola>.prev.yaml` | Ostatni zdrowy obraz i odpowiadająca mu konfiguracja Compose |
| Historia wdrożeń i rollbacków | `/opt/cinema/.deploy-history.log` | Znacznik czasu UTC, `action` (`deploy`, `auto_rollback`, `manual_rollback`, `coordinated_rollback`), `role`, `status`, `release`, `revision`, `image` |
| Logi aplikacji i bezpieczeństwa | `stdout` kontenera (`cinema.telemetry`) | Strukturalny JSON ze znacznikiem czasu, `role`, `release`, `revision`, zdarzeniem `http_request` lub `metrics_auth_denied` (bez kodów rezerwacji i tokenów) |
| Artefakty i podsumowanie CI | GitHub Actions (`verify`, `publish`, `deploy`, `rollback`) | CycloneDX SBOM (`cinema-sbom-<attempt>`), digest opublikowanego obrazu, powód blokady lub wynik rollbacku |

## Plan testów i dowody M5

| Obszar | Scenariusz testowy | Sposób weryfikacji w repozytorium | Stan w repozytorium / próba na VM |
| --- | --- | --- | --- |
| **Kontrolowany błąd skanu / budowy** | Błąd Trivy lub znalezisko `CRITICAL` / Bandit `HIGH` zatrzymuje `verify`, a `publish` i `deploy` są pominięte | [release.yml](../../.github/workflows/release.yml) (`simulate_scan_error`), [m2-bramka-wydania.py](../../poc/m2-bramka-wydania.py), `WorkflowAndSecretsSecurityTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) | Celowy błąd Trivy potwierdzony w M3 w [przebiegu #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268). Osobno błąd testu rollbacku w `verify` zatrzymał [przebieg #32](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/49904566437). |
| **Dane po cofnięciu** | Compose odrzuca obraz z błędnym `/health`. Po ponownym uruchomieniu działającego obrazu kiosk działa, a poprzednia rezerwacja została w PostgreSQL. | [smoke-rollback.sh](../../tests/smoke-rollback.sh) | Test integracyjny w CI |
| **Rollback międzywęzłowy i ręczny** | Błąd zdrowia Edge po udanym wdrożeniu Cloud wywołuje powrót do wspólnego digestu. Utrata SSH daje wynik niepełny. Rozbieżne poprzednie wydania blokują ręczne cofnięcie. | Testy skryptów z symulowanym SSH i Dockerem w [test_m5_resilience.py](../../tests/test_m5_resilience.py) | Automatyczny rollback potwierdzony na Proxmoxie w próbie #30. Ręczny rollback sprawdzony z symulowanym SSH i Dockerem. |
| **Odmowa dostępu do `/metrics` i eksportera AI** | Brak nagłówka `Authorization`, zły schemat (`Basic`), pusty lub błędny token Bearer zwracają `401`, logują `metrics_auth_denied` i nie ujawniają tokenu | `AccessDenialAndInputValidationTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py), [test_cinema.py](../../tests/test_cinema.py), [test_ai.py](../../tests/test_ai.py), [smoke-compose.sh](../../tests/smoke-compose.sh) | Pokryte testami automatycznymi; reguła alertowa `MetricsUnauthorizedAccessAttempt` w [alerts.yml](../../monitoring/prometheus/alerts.yml) |
| **Odmowa niepoprawnych żądań i izolacja etykiet** | Ładunek > 4096 B (`413`), niedozwolone metody HTTP (`405`), błędne miejsca (`400`), nieznany seans (`404`), próba wstrzyknięcia ścieżki do metryk (`route="other"`) | `AccessDenialAndInputValidationTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) i `test_invalid_inputs` w [test_cinema.py](../../tests/test_cinema.py) | Pokryte testami automatycznymi |
| **Ograniczenie uprawnień potoku i brak sekretów** | `verify` ma wyłącznie `contents: read`; PR nie uruchamia `publish`, `deploy` ani `rollback`; tagi bez `@sha256` są odrzucane; brak sekretów w Compose i workflow | `WorkflowAndSecretsSecurityTest` i `DeploymentRollbackScriptTest` w [test_m5_resilience.py](../../tests/test_m5_resilience.py) | Pokryte testami automatycznymi |
| **Odporność równoczesna i tryb offline** | Równoczesne zajęcie tego samego fotela z WWW i kiosku (`201` + `409`), praca kiosku offline na cache (`online: false`, `503`) przy działającym Cloud | [test_cinema.py](../../tests/test_cinema.py), [smoke-compose.sh](../../tests/smoke-compose.sh), [demo_m4.py](../../scripts/demo_m4.py) | Pokryte testami automatycznymi i potwierdzone na VM w M3/M4 |

### Wynik próby na Proxmoxie

[Wdrożenie #29](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/49623612465) potwierdziło działanie wspólnej wersji na Cloud i Edge. W [próbie #30](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/49624566683) kontrola zdrowia Edge została celowo przerwana po wdrożeniu Cloud. Próba wydania zakończyła się błędem zgodnie z oczekiwaniem. Krok **Confirm Edge health failure and recovery of both nodes** potwierdził przywrócenie zapisanego wydania na obu VM, zdrowe kontenery i repertuar online w kiosku. Kolejna [próba #31](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/49641225303) również zakończyła się błędem wdrożenia i udanym potwierdzeniem powrotu obu VM. Zachowanie rezerwacji sprawdziliśmy osobno w teście Compose z PostgreSQL. Po poprawce testu rollbacku przebieg [#33](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/50072721432) przeszedł weryfikację, publikację i wdrożenie.

### Trzy opcje w GitHub Actions

Wybierz po jednej opcji na próbę. Do zwykłego wydania zostaw wszystkie wyłączone.

| Opcja | Oczekiwany wynik |
| --- | --- |
| `simulate_scan_error` | `verify` kończy się błędem Trivy. Publikacja i wdrożenie są pominięte. |
| `simulate_edge_health_failure` | Po aktualizacji Cloud kontrola zdrowia Edge kończy się celowym błędem. Potok próbuje przywrócić wspólne wydanie. Czerwony przebieg i zielony krok potwierdzający odzyskanie to oczekiwany wynik udanego rollbacku. |
| `rollback` | Osobne zadanie wraca do zapisanego poprzedniego wydania. Pomija budowę, skan i publikację nowego obrazu. |

### Kontrolowana próba na Proxmoxie

1. Po udanym wdrożeniu na obu VM zapisz działający digest oraz zarezerwuj jedno testowe miejsce.
2. W GitHub Actions wybierz **Cinema CI and release**, gałąź `main` i opcję `simulate_edge_health_failure=true`. Opcje `rollback` i `simulate_scan_error` zostaw wyłączone. Wykonaj próbę, gdy nikt nie używa dema.
3. Potok najpierw aktualizuje Cloud. Edge uruchamia nowy obraz z ustawieniem, które wymusza błąd kontroli zdrowia. Potok wraca do zapisanego wspólnego digestu. Oczekuj czerwonego przebiegu oznaczającego odrzucenie wydania oraz wpisu **Cloud and Edge verified healthy** w podsumowaniu cofnięcia. Krok **Confirm Edge health failure and recovery of both nodes** powinien być zielony. Wpis **Rollback incomplete** wymaga sprawdzenia obu VM.
4. Sprawdź `/health` na obu VM, `online: true` w repertuarze kiosku i czy wcześniej zarezerwowane miejsce nadal jest zajęte. Do wyniku próby dołącz link do przebiegu oraz digest przed próbą i po niej.
5. Oddzielnie sprawdź odmowę `401` na `/metrics` bez tokenu. Panel Runnera ma do tego przycisk **Sprawdź odmowę 401**.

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
| **U-01** | Brak zapisu poprzedniego stanu Compose i automatycznego powrotu po błędzie `/health` w `release.sh` (oraz ryzyko rozjazdu wersji Cloud/Edge przy błędzie na Edge) | Nieudane wdrożenie mogło pozostawić uszkodzony kontener na Cloud lub niezgodne wersje między węzłami | Dodano zapis `.release.prev.env` i `compose.<rola>.prev.yaml`, automatyczny rollback w [release.sh](../../deploy/release.sh), skrypt [rollback.sh](../../deploy/rollback.sh) oraz wycofanie Cloud przy błędzie Edge w [release.yml](../../.github/workflows/release.yml) | Naprawione. Powrót obu VM potwierdzono w próbach #30 i #31. |
| **U-02** | Brak ochrony gałęzi `main` oraz brak wymaganych recenzentów / ograniczeń gałęzi dla środowiska `cinema-m3` w ustawieniach GitHuba ([model zagrożeń](../m2/m2-model-zagrozen.md#stan-ustawień-githuba)) | Możliwość bezpośredniego wypchnięcia zmian na `main` z pominięciem PR lub uruchomienia wdrożenia bez dodatkowej akceptacji | Włączyć Branch Protection / Rulesets na `main` (wymagane statusy `verify`, blokada force-push) oraz regułę zatwierdzania w środowisku `cinema-m3` | Otwarte — ustawienia po stronie repozytorium GitHub (przegląd do M6) |
| **U-03** | Niepotwierdzona widoczność pakietu GHCR w ustawieniach konta właściciela | Potencjalne niespójne wymagania uwierzytelniania przy pobieraniu obrazu przez VM | Sprawdzić ustawienia widoczności pakietu GHCR na koncie właściciela i potwierdzić politykę tokenu odczytu na VM | Otwarte — do weryfikacji w M6 |
| **U-04** | Brak udokumentowanego próbnego odtworzenia całego środowiska z kopii zapasowych ([infrastruktura](../m3/m3-infrastruktura.md#wyniki-sprawdzeń-i-źródła)) | Niezweryfikowany czas odtworzenia (RTO) z kopii Proxmoxa/CHR/PostgreSQL | Wykonać próbne odtworzenie w odizolowanej sieci testowej i zapisać wynik w materiałach audytu | Otwarte. [Instrukcja próby M6](../m6/m6-odtworzenie-i-audyt.md) |
| **U-05** | Testy jednostkowe uruchamiające lokalny serwer TCP (`make_server`) wymagają uprawnień do otwierania gniazd pętli zwrotnej | W restrykcyjnych środowiskach lokalnych bez dostępu do gniazd część testów integracyjnych zgłasza błąd połączenia | Uruchamiać pełną weryfikację w środowisku z obsługą loopback lub w potoku CI GitHub Actions (`ubuntu-latest`) | Rozpoznane ograniczenie środowiska testowego |

[Backlog](../m2/m2-backlog.md) · [Model zagrożeń](../m2/m2-model-zagrozen.md) · [Dziennik decyzji](../dziennik-decyzji.md)
