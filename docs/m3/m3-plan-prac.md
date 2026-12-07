# M3 — plan prac i podział zadań

**Odbiór 11 grudnia 2026.** Celem jest pierwsze wydanie systemu rezerwacji na dwóch maszynach wirtualnych Debian na Proxmoxie. Kiosk Edge i strona WWW w Cloud korzystają ze wspólnej bazy rezerwacji w Cloud.

## Stan na 7 grudnia 2026 r.

**Demo działa na dwóch VM po ręcznym wdrożeniu.** Strona i API pracują z PostgreSQL na Cloud, a Caddy kieruje ruch publicznego kiosku na VM Edge. Obie role wdrożono z obrazu z [przebiegu 47821778926](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47821778926). W GitHub Actions przeszły `verify` i `publish`, a `deploy` został pominięty.

| Kryterium | Stan |
| --- | --- |
| Aplikacja i testy (KINO-04) | Zakończone. Zestaw 6 testów na SQLite przeszedł, także na Pythonie 3.14. Python 3.14 zgłosił ostrzeżenia o zamykaniu połączeń po testach. Próby lokalne z PostgreSQL 16 potwierdziły konflikt rezerwacji i powrót działania kiosku. |
| Infrastruktura (KINO-13) | Dwie VM, CHR i tunel sprawdzone. Publiczny kiosk działa po przełączeniu na Edge. Dostęp runnera do wdrożeń pozostaje do potwierdzenia. |
| Kontenery i wydanie (KINO-05) | Budowa, test Compose, publikacja w GHCR i ręczne wdrożenie wykonane. Do odbioru automatycznego wydania potrzeba `deploy: success`, digestu i `/health` obu VM. Próbę konfliktu i przerwania WireGuard warto zapisać osobno na docelowych VM. |
| Bezpieczeństwo (KINO-06) | Bandit, Trivy i SBOM przechodzą w poprawnym przebiegu. Do odbioru pozostaje udokumentowana blokada wydania po kontrolowanym błędzie skanera oraz sprawdzenie ustawień środowiska wdrożeniowego. |

[Infrastruktura](m3-infrastruktura.md) · [Instrukcja wdrożenia i prób](m3-wdrozenie.md)

## Podział pracy

| Osoba | Zadanie w M3 | Co pokazuje na odbiorze |
| --- | --- | --- |
| Patryk Niewrzoł — lider, architekt i infrastruktura | Realizuje KINO-13. Przygotował VM Edge i Cloud, podsieci MikroTik CHR i WireGuard. Uzgadnia z Kamilem dostęp do wdrożeń. Aktualizuje diagram, koordynuje integrację i składa instrukcję demo. | Pokazuje komunikację przez tunel. Po odłączeniu tunelu kiosk pokazuje ostatni repertuar, a strona WWW nadal przyjmuje rezerwacje. |
| Kamil Kaplyta — DevOps | Realizuje KINO-05. Przygotował Dockerfile, Compose, PostgreSQL i workflow. Potwierdza automatyczne wdrożenie na obie VM. | Pokazuje przebieg CI, działające `/health` i ten sam digest obrazu na obu VM. |
| Kajetan Loska — bezpieczeństwo | Realizuje KINO-06. Sprawdza Bandit, skany Trivy i SBOM w połączonym workflow oraz prowadzi próbę kontrolowanej blokady. Z Kamilem ustawia uprawnienia potoku i obsługę sekretów. Z Patrykiem sprawdza reguły dostępu między sieciami. | Krytyczny wynik lub błąd skanera blokuje publikację i wdrożenie. W logu widać powód. |
| Michał Krupa — aplikacja i testy | Zakończył KINO-04. Wspiera integrację i powtarza testy aplikacji po jej wdrożeniu na obie VM. | Pokazuje rezerwację z kodem, tylko jeden zapis po dwóch równoczesnych próbach zajęcia fotela oraz zachowanie kiosku po odłączeniu. |
| Bartek Klosa — metryki i logi | Uzgadnia z Michałem metryki dostępności, czasu odpowiedzi i błędów. Z Kamilem wiąże logi CI, Edge i Cloud z identyfikatorem wydania. Sprawdza odczyt metryk kiosku z Cloud przez WireGuard. | Pokazuje metryki obu aplikacji i zdarzenia powiązane z jednym wydaniem. Dashboard, alerty i ocena AI przypadają na M4. |

## Pozostałe prace przed odbiorem

1. **Patryk i Michał** powtarzają rezerwację, konflikt i próbę odłączenia WireGuard na aktualnym wdrożeniu. Zapisują wyniki oraz digest i odpowiedzi `/health` obu VM.
2. **Patryk i Kamil** potwierdzają dostęp runnera do obu VM. **Kamil** uruchamia automatyczny deploy i zapisuje link do przebiegu.
3. **Kajetan i Kamil** wykonują próbę `simulate_scan_error` i potwierdzają, że publikacja i wdrożenie są pominięte. Porównują digest na obu VM przed próbą i po niej.
4. **11 grudnia.** Na odbiorze pokazujemy działające wydanie, konflikt rezerwacji, utratę tunelu i przebieg zatrzymany przez skan.

## Kryteria odbioru

- Udany przebieg CI pokazuje testy, skany, SBOM, publikację i wdrożenie tego samego digestu na obie VM.
- Rezerwacja z WWW i kiosku używa wspólnej bazy. Po dwóch równoczesnych próbach zajęcia fotela powstaje jeden zapis i jeden komunikat o zajętym miejscu.
- Po utracie WireGuard kiosk pokazuje ostatni repertuar oraz komunikat o niedostępności rezerwacji. Strona WWW nadal działa.
- Po próbie blokady log CI podaje powód zatrzymania, a na obu VM pozostaje wcześniejszy digest.
- Druga osoba może powtórzyć uruchomienie z instrukcji. Panel monitoringu i analiza AI są przewidziane na M4, a rollback zaplanowano osobno w backlogu.
