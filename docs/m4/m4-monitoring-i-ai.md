# M4 — monitoring i ocena AI

Prometheus, Grafana i eksporter AI działają jako osobny projekt Compose na VM Cloud. Prometheus pobiera chronione metryki z Cloud, Edge i AI. Grafana pokazuje dostępność, opóźnienie p95, odsetek błędów oraz wersje aplikacji zgłaszane przez oba węzły. Wyniki konkretnych przebiegów, także nieudanych, sprawdzamy w GitHub Actions.

## Uruchomienie na środowisku testowym

1. Ustaw ten sam losowy `METRICS_TOKEN` w pliku `/opt/cinema/.env` obu VM. Na Edge ustaw też `CINEMA_EDGE_WIREGUARD_BIND` na adres Edge w tunelu. Po wdrożeniu nowego obrazu sprawdź, czy `/metrics` bez tokenu zwraca 401.
2. Na Cloud przygotuj plik tokenu Prometheusa przy pomocy `monitoring/prepare-secrets.sh` uruchomionego jako root z tym samym `METRICS_TOKEN`. Na standardowym Docker Engine skrypt zapisuje plik z prawami `0400` dla UID 65534 używanego przez Prometheus i AI. Przy mapowaniu UID dopasuj właściciela pliku do mapowania na hoście. Tokeny i hasła zostają na VM.
3. W lokalnym pliku `monitoring/monitoring.env` na Cloud ustaw `MONITORING_CLOUD_HOST` na adres Cloud osiągalny z kontenera Prometheusa, `MONITORING_EDGE_WG_HOST` na adres Edge w WireGuard oraz `GRAFANA_ADMIN_PASSWORD` na osobne hasło. Jeśli plik tokenu jest gdzie indziej, wpisz jego ścieżkę bezwzględną w `METRICS_TOKEN_FILE`. Sprawdź, czy Cloud może odczytywać metryki Edge po tunelu na TCP 5001.
4. Z katalogu repozytorium uruchom zestaw. Pliki konfiguracji Prometheusa i Grafany w repozytorium muszą być czytelne dla użytkowników tych kontenerów. Domyślne porty Grafany i Prometheusa są dostępne lokalnie na Cloud. Do przeglądania panelu z innej maszyny użyj tunelu SSH albo uzgodnionego dostępu administracyjnego.

```bash
docker compose --env-file monitoring/monitoring.env -f deploy/compose.monitoring.yaml up -d --build --wait
docker compose --env-file monitoring/monitoring.env -f deploy/compose.monitoring.yaml ps
```

W Prometheusie sprawdź cele `cinema-cloud`, `cinema-edge` i `cinema-ai`. Na Grafanie otwórz panel „Cinema DevSecOps”. Po zatrzymaniu WireGuard na Edge alert `EdgeMetricsUnavailable` powinien stać się aktywny po upływie warunku 30 sekund i kolejnej ocenie reguły. Po przywróceniu tunelu sprawdź, czy stan celu wrócił do `UP`.

## Powtórzenie dema M4

Z katalogu repozytorium, po zainstalowaniu zależności z `requirements.txt`, uruchom:

```bash
python3 -m scripts.demo_m4
```

Skrypt uruchamia lokalne instancje aplikacji z tymczasową bazą i wypisuje wyniki w JSON. Pokazuje rezerwację, zachowanie kiosku po utracie Cloud, odczyt chronionych metryk i trzy przykłady oceny AI. Pokaz alertu Prometheusa na VM wykonaj osobno według procedury powyżej.

Na istniejącej VM Cloud po pobraniu zmian zaktualizuj projekt `cinema-monitoring`. Usługa eksportera ma teraz nazwę `ai-exporter`. Opcja `--remove-orphans` usuwa pozostały kontener starej usługi `ai` z tego projektu. Istniejące wolumeny pozostają w użyciu.

```bash
docker compose --env-file monitoring/monitoring.env \
  -f deploy/compose.monitoring.yaml up -d --build --wait --remove-orphans
```

Domyślnie port eksportera `9108` można sprawdzić lokalnie na Cloud. Po aktualizacji sprawdź `/health` eksportera i trzy cele Prometheusa. OpenRouter jest opcjonalny. Jeśli włączysz go przez `OPENROUTER_API_KEY` w lokalnej konfiguracji monitoringu, eksporter może wysłać do niego zbiorcze metryki, żeby uzyskać opis anomalii.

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

[Raport oceny](../../ai/artifacts/evaluation_report.json) · [Plan architektury](../m2/m2-architektura.md) · [Backlog](../m2/m2-backlog.md)
