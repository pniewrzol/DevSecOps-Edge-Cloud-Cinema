# M3 — plan prac i podział zadań

**Odbiór 11 grudnia 2026.** Celem jest pierwsze wydanie systemu rezerwacji na dwóch maszynach wirtualnych Debian na Proxmoxie. Kiosk Edge i strona WWW w Cloud korzystają ze wspólnej bazy rezerwacji w Cloud.

## Stan na 8 grudnia 2026 r.

**M3 zakończone.** Strona i API działają z PostgreSQL na Cloud, a Caddy kieruje ruch publicznego kiosku na VM Edge. Po automatycznym wydaniu zespół potwierdził działanie demo.

| Kryterium | Wynik |
| --- | --- |
| Aplikacja i testy (KINO-04) | Sześć testów automatycznych przeszło, także na Pythonie 3.14. Ostrzeżenia dotyczące zamykania połączeń SQLite nie zmieniły wyniku testów. Sprawdzono rezerwację, konflikt miejsc i powrót kiosku po przywróceniu połączenia. |
| Infrastruktura (KINO-13) | Cloud i Edge są rozdzielone przez CHR. Kiosk korzysta z API przez WireGuard, a runner dociera przez SSH do obu VM. |
| Kontenery i wydanie (KINO-05) | `verify`, `publish` i `deploy` zakończyły się sukcesem. Potok wdrożył ten sam obraz na Cloud i Edge i sprawdził stan obu aplikacji. [Wdrożenie #10](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/48167906968) |
| Bezpieczeństwo (KINO-06) | Poprawny przebieg wykonał skany i wygenerował SBOM. W próbie kontrolowanej błąd Trivy zatrzymał `verify`, a `publish` i `deploy` zostały pominięte. [Próba blokady #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268) |

[Infrastruktura](m3-infrastruktura.md) · [Instrukcja wdrożenia](m3-wdrozenie.md)

## Podział pracy

| Osoba | Zadanie w M3 | Co pokazuje na odbiorze |
| --- | --- | --- |
| Patryk Niewrzoł — lider, architekt i infrastruktura | Realizuje KINO-13. Przygotował VM Edge i Cloud, podsieci MikroTik CHR i WireGuard. Uzgadnia z Kamilem dostęp do wdrożeń. Aktualizuje diagram, koordynuje integrację i składa instrukcję demo. | Pokazuje komunikację przez tunel. Po odłączeniu tunelu kiosk pokazuje ostatni repertuar, a strona WWW nadal przyjmuje rezerwacje. |
| Kamil Kaplyta — DevOps | Realizuje KINO-05. Przygotował Dockerfile, Compose, PostgreSQL i workflow. Potwierdza automatyczne wdrożenie na obie VM. | Pokazuje przebieg CI, działające `/health` i ten sam digest obrazu na obu VM. |
| Kajetan Loska — bezpieczeństwo | Realizuje KINO-06. Sprawdza Bandit, skany Trivy i SBOM w połączonym workflow oraz prowadzi próbę kontrolowanej blokady. Z Kamilem ustawia uprawnienia potoku i obsługę sekretów. Z Patrykiem sprawdza reguły dostępu między sieciami. | Krytyczny wynik lub błąd skanera blokuje publikację i wdrożenie. W logu widać powód. |
| Michał Krupa — aplikacja i testy | Zakończył KINO-04. Wspiera integrację i powtarza testy aplikacji po jej wdrożeniu na obie VM. | Pokazuje rezerwację z kodem, tylko jeden zapis po dwóch równoczesnych próbach zajęcia fotela oraz zachowanie kiosku po odłączeniu. |
| Bartek Klosa — metryki i logi | Uzgadnia z Michałem metryki dostępności, czasu odpowiedzi i błędów. Z Kamilem wiąże logi CI, Edge i Cloud z identyfikatorem wydania. Przygotowuje format pomiarów i logów do M4. | Pokazuje, jak powiązać log z wydaniem. Odczyt metryk, dashboard, alert i ocena AI są w [M4](../m4/m4-monitoring-i-ai.md). |

## Pokaz 11 grudnia

Zakres pokazu obejmował działającą rezerwację, konflikt o fotel, zachowanie kiosku przy utracie tunelu i dwa przebiegi GitHub Actions. Favicon i poprawione komunikaty weszły w kolejnym wydaniu. Monitoring i AI opisaliśmy w [instrukcji M4](../m4/m4-monitoring-i-ai.md).

## Kryteria odbioru

- Udany przebieg CI pokazuje testy, skany, SBOM, publikację i wdrożenie tego samego digestu na obie VM.
- Rezerwacja z WWW i kiosku używa wspólnej bazy. Po dwóch równoczesnych próbach zajęcia fotela powstaje jeden zapis i jeden komunikat o zajętym miejscu.
- Po utracie WireGuard kiosk pokazuje ostatni repertuar oraz komunikat o niedostępności rezerwacji. Strona WWW nadal działa.
- Po próbie blokady log CI podaje powód zatrzymania, a na obu VM pozostaje wcześniejszy digest.
- Druga osoba może powtórzyć uruchomienie z instrukcji. Kolejne etapy opisują [monitoring M4](../m4/m4-monitoring-i-ai.md) i [rollback M5](../m5/m5-testy-i-odpornosc.md).
