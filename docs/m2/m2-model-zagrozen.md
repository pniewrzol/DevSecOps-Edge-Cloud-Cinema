# M2 — model zagrożeń

Chronimy kod, poświadczenia CI, obraz i jego digest, dostępność systemu i poprawność rezerwacji oraz wiarygodność logów. [Diagram](m2-architektura.md) pokazuje granice między GitHubem, Edge i Cloud. Ryzyko oceniamy przed wdrożeniem zabezpieczeń na podstawie prawdopodobieństwa i wpływu.

| Zagrożenie | Szansa / wpływ | Zabezpieczenie | Plan sprawdzenia |
| --- | --- | --- | --- |
| Krytyczna luka w zależności lub obrazie | Średnia / duży | SCA i skan obrazu. Krytyczny wynik albo błąd skanu zatrzymuje wydanie. | Wprowadzić syntetyczny raport krytyczny i przerwać próbny skan. Sprawdzić log CI oraz digest obu węzłów. |
| Nieufny kod z PR uzyskuje dostęp do tokenu wydania | Średnia / duży | Testy PR wykonuje runner GitHuba. Workflow ogranicza publikację i wdrożenie do `main`, a sekrety wdrożeniowe pobiera ze środowiska `cinema-m3`. Stan ochrony gałęzi i środowiska opisano pod tabelą. | Sprawdzić uprawnienia i zadania PR na koncie testowym oraz potwierdzić, że PR nie uruchamia publikacji. |
| Podmieniony tag kieruje wdrożenie na inny obraz | Niska / duży | Publikacja zweryfikowanego obrazu do GHCR wymaga uprawnienia `packages: write`. Wdrożenie wskazuje obraz po digescie. SBOM i digest można powiązać przez przebieg wydania. | Porównać digest zapisany w wydaniu z digestem uruchomionym na dwóch węzłach. |
| Nowa wersja wyłącza repertuar | Średnia / duży | Test zdrowia, kolejność Cloud → Edge, zapis poprzedniego digestu i rollback. | Wdrożyć wersję testową ze zwracającym błąd `/health`. Potwierdzić powrót obu węzłów i ślad audytu. |
| Osoba spoza zespołu odczytuje panel lub wysyła fałszywe metryki | Średnia / średni | HTTPS, tożsamości źródeł, odrębna sieć administracyjna, walidacja danych. | Wysłać żądanie bez uwierzytelnienia i sprawdzić odmowę oraz wpis w logu. |
| Edge traci dostęp do Cloud | Średnia / średni | Kiosk wyświetla ostatni repertuar i blokuje rezerwację. Prometheus wykrywa zanik danych z Edge. | Wyłączyć WireGuard i sprawdzić repertuar, komunikat w kiosku oraz działanie rezerwacji WWW. W M4 sprawdzić alert o braku metryk. |
| Dwa kanały rezerwują ten sam fotel | Wysoka / duży | Jedna baza, unikalność pary seans i miejsce dla aktywnych rezerwacji oraz zapis całego wyboru w jednej transakcji. | Wysłać jednocześnie rezerwację z Edge i WWW na ten sam fotel. Jedno żądanie ma się udać, drugie ma zwrócić konflikt. |
| Osoba postronna używa funkcji obsługi kina | Średnia / duży | Po dodaniu panelu kasjera trzeba sprawdzać uprawnienia pracownika przed zmianą seansu, wyszukaniem lub anulowaniem rezerwacji. Obecne logi telemetrii pomijają kody rezerwacji. | Sprawdzić odmowę na koncie bez roli pracownika oraz przejrzeć przykładowe logi. |

## Stan ustawień GitHuba

Weryfikacja z **17 grudnia 2026 r.**

- **Gałąź `main`.** GitHub nie zwrócił aktywnej ochrony ani reguł obejmujących tę gałąź. Wymaganie testów i przeglądu zmian pozostaje do uzgodnienia.
- **Środowisko `cinema-m3`.** Istnieje i jest wskazane w zadaniu `deploy`. W chwili sprawdzenia nie ma wymaganych zatwierdzeń ani własnych ograniczeń gałęzi. Warunek `main` jest w workflow. Zasady dostępu do środowiska i runnera zostają do weryfikacji w M6.
- **Pakiet GHCR.** Sprawdziliśmy publikację i wdrożenie po digescie w GitHub Actions. Widoczność pakietu wymaga potwierdzenia w ustawieniach konta właściciela, ponieważ użyte połączenie z API nie miało dostępu do tych danych.

[Workflow wydania](../../.github/workflows/release.yml) · [Instrukcja audytu M6](../m6/m6-odtworzenie-i-audyt.md)

**Scenariusz pokazany w M3 i rozszerzenie M5.** W przebiegu #6 włączono `simulate_scan_error`. Trivy dostał celowo ścieżkę do nieistniejącego archiwum obrazu i zakończył skan błędem. Zadanie `verify` zakończyło się niepowodzeniem, a `publish` i `deploy` zostały pominięte. Workflow ma też blokować wydanie po wykryciu podatności `CRITICAL`. Testy rollbacku po błędzie `/health` oraz odmowy dostępu przygotowano w M5 ([plan i dowody M5](../m5/m5-testy-i-odpornosc.md)). [Kontrolowany przebieg #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268)
