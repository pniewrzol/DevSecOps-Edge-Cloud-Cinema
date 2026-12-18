# M4 — monitoring i ocena AI

Prometheus, Grafana, eksporter AI i Blackbox działają jako osobny projekt Compose na VM Cloud. Blackbox sprawdza, czy Cloud może dotrzeć do Edge przez WireGuard. Prometheus pobiera chronione metryki z Cloud, Edge i AI. Grafana pokazuje dostępność, opóźnienie p95, odsetek błędów oraz wersje aplikacji zgłaszane przez oba węzły. Wyniki konkretnych przebiegów, także nieudanych, sprawdzamy w GitHub Actions.

## Co działa na VM

Aplikację z metrykami wdrożył [przebieg #20](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/48643732889). Zestaw monitoringu uruchomiliśmy osobno na Cloud. W Prometheusie potwierdziliśmy trzy cele w stanie `UP`: `cinema-cloud`, `cinema-edge` i `cinema-ai`.

## Odbiór M4 · 11 grudnia 2026 r.

M4 zamknęliśmy po próbach na środowisku testowym w Proxmoxie.

| Próba | Co zaobserwowaliśmy |
| --- | --- |
| KINO-07 · Odłączenie WireGuard na Edge | Kiosk pokazał ostatni repertuar i informację o niedostępności rezerwacji. Cel `cinema-edge` przeszedł do `DOWN`, a alert `EdgeMetricsUnavailable` przeszedł z `Pending` do `Firing`. Cloud nadal miał status `UP`. |
| KINO-07 · Przywrócenie połączenia | `cinema-edge` wrócił do `UP`, alert ustąpił, a kiosk ponownie wyświetlił plan miejsc. |
| KINO-08 · Kolejne oceny AI | W Prometheusie wartość `cinema_ai_last_evaluation_timestamp_seconds` rosła skokowo mniej więcej co 15 sekund. Wyniki porównania modelu z prostą regułą zapisaliśmy poniżej. |
| Grafana · Odsetek błędów 5xx | Po aktualizacji dashboardu panel pokazuje 0% dla okresów z ruchem bez błędów 5xx. W okresach bez ruchu zostawia przerwy na wykresie. [Poprawka dashboardu](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/commit/30341236e6c7789677106bac09a341b32eb1c474) |

Próbę odłączenia Edge obsługuje alert dostępności Prometheusa. Ocenę modelu sprawdziliśmy osobno na podstawie metryki czasu ostatniej oceny i raportu z danych syntetycznych.

## Uruchomienie na środowisku testowym

1. Ustaw ten sam losowy `METRICS_TOKEN` w pliku `/opt/cinema/.env` obu VM. Na Edge ustaw też `CINEMA_EDGE_WIREGUARD_BIND` na adres Edge w tunelu. Po wdrożeniu nowego obrazu sprawdź, czy `/metrics` bez tokenu zwraca 401.
2. Na Cloud przygotuj plik tokenu Prometheusa przy pomocy `monitoring/prepare-secrets.sh` uruchomionego jako root z tym samym `METRICS_TOKEN`. Na standardowym Docker Engine skrypt zapisuje plik z prawami `0400` dla UID 65534 używanego przez Prometheus i AI. Przy mapowaniu UID dopasuj właściciela pliku do mapowania na hoście. Tokeny i hasła zostają na VM.
3. W lokalnym pliku `monitoring/monitoring.env` na Cloud ustaw `MONITORING_CLOUD_HOST` na adres Cloud osiągalny z kontenera Prometheusa, `MONITORING_EDGE_WG_HOST` na adres Edge w WireGuard oraz `GRAFANA_ADMIN_PASSWORD` na osobne hasło. Jeśli plik tokenu jest gdzie indziej, wpisz jego ścieżkę bezwzględną w `METRICS_TOKEN_FILE`. Sprawdź, czy Cloud może odczytywać metryki Edge po tunelu na TCP 5001.
4. Z katalogu repozytorium uruchom zestaw. Katalog zdarzeń musi istnieć na Cloud i być zapisywalny dla konta wdrożeniowego. Pliki konfiguracji Prometheusa i Grafany muszą być czytelne dla użytkowników tych kontenerów. Domyślne porty Grafany i Prometheusa są dostępne lokalnie na Cloud. Do przeglądania panelu z innej maszyny użyj tunelu SSH albo uzgodnionego dostępu administracyjnego.

```bash
install -d -m 0755 /opt/cinema/.monitoring-events
docker compose --env-file monitoring/monitoring.env -f deploy/compose.monitoring.yaml up -d --build --wait
docker compose --env-file monitoring/monitoring.env -f deploy/compose.monitoring.yaml ps
```

W Prometheusie sprawdź cele `cinema-cloud`, `cinema-edge`, `cinema-ai` i `cinema-wireguard`. Dla WireGuarda sprawdź też zapytanie `probe_success{job="cinema-wireguard"}`. Wynik `1` oznacza odpowiedź adresu Edge w tunelu. Do tej próby zapora na Edge musi przyjmować ICMP echo z Cloud po WireGuardzie. Po zatrzymaniu WireGuarda na Edge alert `EdgeMetricsUnavailable` powinien stać się aktywny po upływie warunku 30 sekund i kolejnej ocenie reguły. Po przywróceniu tunelu sprawdź, czy cel `cinema-edge` wrócił do `UP` i czy `probe_success` znów wynosi `1`.

## Dostęp do Grafany

Na laptopie uruchom tunel SSH do Cloud. Zostaw go otwartego podczas korzystania z Grafany lub Prometheusa. Jeśli potrzebujesz też panelu Runnera, użyj [obu tuneli z instrukcji panelu](../../scripts/kino-panel-demo/README.md#dostęp-z-laptopa).

```bash
ssh -N -o ExitOnForwardFailure=yes \
  -L 127.0.0.1:3000:127.0.0.1:3000 \
  -L 127.0.0.1:9090:127.0.0.1:9090 user@10.77.20.10
```

Otwórz [Grafanę](http://127.0.0.1:3000) lub [Prometheusa](http://127.0.0.1:9090). Przy pierwszym uruchomieniu Grafana tworzy konto `cinema_admin` z hasłem `GRAFANA_ADMIN_PASSWORD`. Zaloguj się i wybierz dashboard „Cinema DevSecOps”.

Na mapie topologii trzy wskaźniki pomagają rozróżnić przyczynę awarii.

- **WireGuard** sprawdza ping z monitoringu na Cloud do adresu Edge w tunelu. **BRAK ODPOWIEDZI** oznacza nieudany ping, a **BRAK POMIARU** brak aktualnego wyniku z eksportera Blackbox. Wynik może zmienić się po następnym odczycie Prometheusa co 15 sekund.
- **Edge · metryki** pokazuje, czy Prometheus może pobrać metryki z kiosku.
- **API z kiosku** pokazuje ostatni stan zgłoszony przez kiosk przy próbie pobrania danych z Cloud. Po przywróceniu API otwórz i odśwież repertuar na Edge, żeby kiosk ponowił połączenie. Grafana pokaże zmianę po kolejnym odczycie metryk. Gdy Prometheus traci dostęp do metryk Edge, wskaźnik pokazuje **BRAK ODCZYTU**.

Na **osi czasu** widać wydania zgłaszane przez Cloud i Edge, stan WireGuarda i API oraz okresy aktywności alertów. Przy rollbacku wraca pasek poprzedniego wydania, gdy Prometheus ponownie odczyta jego metryki. Dokładne czasy i wynik potoku są dostępne przez link **Wydania w GitHub Actions**.

### Aktualizacja panelu i pomiaru WireGuard

Na Cloud, z katalogu repozytorium, pobierz aktualny `main` i zaktualizuj cały zestaw monitoringu. `MONITORING_EDGE_WG_HOST` musi wskazywać adres Edge w tunelu. Polecenie zachowuje wolumeny.

```bash
git pull --ff-only origin main &&
install -d -m 0755 /opt/cinema/.monitoring-events &&
docker compose --env-file monitoring/monitoring.env -f deploy/compose.monitoring.yaml \
  up -d --build --wait --force-recreate
```

## Powtórzenie dema M4

Z katalogu repozytorium, po zainstalowaniu zależności z `requirements.txt`, uruchom:

```bash
python3 -m scripts.demo_m4
```

Skrypt uruchamia lokalne instancje aplikacji z tymczasową bazą i wypisuje wyniki w JSON. Pokazuje rezerwację, zachowanie kiosku po utracie Cloud, odczyt chronionych metryk i trzy przykłady oceny AI. Pokaz alertu Prometheusa na VM wykonaj osobno według procedury powyżej.

Na działających VM użyj **Próby anomalii** w panelu Runnera. Próba zatrzymuje API Cloud na krótki czas i odpytuje kiosk, żeby Prometheus zebrał błędy Edge. Po przywróceniu API sprawdź w Grafanie przebieg awarii i stan alertów. [Instrukcja panelu](../../scripts/kino-panel-demo/README.md#3-próba-anomalii)

## Opisy anomalii w Grafanie

W lokalnym `monitoring/monitoring.env` na Cloud ustaw `OPENROUTER_API_KEY`. Zmienna `OPENROUTER_MODEL` wybiera model opisujący anomalię. Bez tej zmiennej eksporter używa `deepseek/deepseek-v4-flash`. Dla innego modelu skopiuj jego identyfikator z katalogu OpenRouter i odtwórz usługę `ai-exporter`. Ustawienie modelu dotyczy opisu. Anomalie zawsze wykrywa lokalny Isolation Forest. [Katalog modeli](https://openrouter.ai/models)

```bash
docker compose --env-file monitoring/monitoring.env -f deploy/compose.monitoring.yaml \
  up -d --wait --no-deps --force-recreate ai-exporter
```

Panel **Ostatnie opisy anomalii (OpenRouter)** pokazuje węzeł, model, czas i ostatni uzyskany opis. Nowy opis zastępuje poprzedni opis danego węzła. Stan jest odbudowywany po restarcie eksportera przy kolejnej anomalii. Eksporter wysyła zapytanie po wykryciu anomalii, gdy ma klucz API. Limit to jedna próba na 15 minut dla każdego węzła. Błąd odpowiedzi też wykorzystuje próbę. Przy pustej tabeli sprawdź decyzję modelu i logi eksportera pod kątem `openrouter_unavailable`. Samo odłączenie WireGuarda może zatrzymać odczyt metryk Edge i uruchomić alert dostępności. Do pokazu opisu użyj próby z przerwą API przy działającym tunelu.

### Próba na Proxmoxie · 12 grudnia 2026 r.

Podczas kontrolowanej przerwy w dostępie kiosku do API Cloud Prometheus nadal zbierał metryki Edge. Kiosk zwracał błędy `5xx`, a w Grafanie pojawiły się stan **ANOMALIA** i alerty `EdgeCloudApiOffline` oraz `AIAnomalyDetected`. Panel opisów pokazał wpis dla `edge` wygenerowany przez `deepseek/deepseek-v4-flash`. W chwili oceny opis wskazywał ok. 76% błędów `5xx` i wynik anomalii 0,676. Próba potwierdza przepływ od detekcji na Cloud do wyświetlenia opisu w Grafanie.

## Znaczniki wydań i porównanie AI

Na wykresie **Odsetek odpowiedzi 5xx** niebieski znacznik pokazuje rozpoczęcie wdrożenia. Fioletowy pojawia się po rollbacku, gdy potok potwierdzi zdrowe aplikacje na obu VM i dostęp kiosku do repertuaru. Po najechaniu na znacznik widać wydanie oraz link do konkretnej próby w Actions. Znaczniki obejmują przebiegi korzystające z nowego skryptu. Starsze wydania nadal widać na osi **Wersje Cloud i Edge**.

W sekcji **Detekcja i opis anomalii** tabela pokazuje osobno decyzję Isolation Forest i decyzję prostej reguły dla Cloud i Edge. Prosta reguła oznacza przekroczenie p95 powyżej 500 ms albo odsetka 5xx powyżej 5%. Panel **Ostatnia ocena AI** pokazuje czas ostatniej oceny zapisanej przez eksporter. Opis z OpenRoutera ma w swojej tabeli osobną godzinę.

Jeśli dashboard nie pokazuje tych paneli, wykonaj [aktualizację monitoringu na Cloud](#aktualizacja-panelu-i-pomiaru-wireguard).

## Ocena modelu

Isolation Forest uczy się na normalnych przebiegach. Osobny syntetyczny zbiór testowy ma 320 okien, w tym 120 z anomalią. Reguła bazowa reaguje przy p95 ponad 500 ms lub odsetku błędów 5xx ponad 5%.

| Metoda | Precision | Recall | F1 |
| --- | ---: | ---: | ---: |
| Isolation Forest | 0,9344 | 0,9500 | 0,9421 |
| Reguła bazowa | 1,0000 | 0,5000 | 0,6667 |

Na tych danych model wykrył więcej anomalii, ale zgłosił osiem fałszywych alarmów. Wyniki opisują próbę laboratoryjną. Model działa lokalnie i do pokazu nie potrzebuje OpenRouter.

```bash
python3 -m ai.evaluate --output-dir /tmp/cinema-evaluation
```

[Raport oceny](../../ai/artifacts/evaluation_report.json) · [Architektura](../m2/m2-architektura.md) · [Backlog](../m2/m2-backlog.md)
