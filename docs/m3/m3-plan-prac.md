# M3 — plan prac i podział zadań

**Odbiór 11 grudnia 2026.** Celem jest pierwsze wydanie systemu rezerwacji na dwóch maszynach wirtualnych Debian na Proxmoxie. Kiosk Edge i strona WWW w Cloud korzystają ze wspólnej bazy rezerwacji w Cloud.

## Stan na 4 grudnia 2026 r.

- **KINO-04 zakończone.** Kod aplikacji jest na `main` od commita `cea3331`. Zestaw 6 testów na SQLite przeszedł, także lokalnie na Pythonie 3.14. Python 3.14 zgłosił ostrzeżenia o zamykaniu połączeń SQLite po testach. Osobna próba z PostgreSQL 16 potwierdziła zapis, konflikt rezerwacji i odzyskanie działania kiosku po powrocie API.
- **Demo Proxmox.** Działają obie VM i tunel WireGuard. API i kiosk działają obok siebie na VM Cloud, na portach 5000 i 5001. Zespół potwierdził rezerwację z kodem, konflikt o fotel i zachowanie kiosku bez dostępu do API. To potwierdza działanie aplikacji w obecnym układzie. Próbę przerwania WireGuard z kioskiem na osobnej VM powtórzymy po migracji.
- **Do wykonania.** Trzeba uzgodnić dostęp zadania wdrożeniowego do VM, przygotować Dockerfile i Compose, PostgreSQL na Cloud oraz GitHub Actions ze skanami i publikacją do GHCR. Po wdrożeniu tego samego obrazu na obie VM powtórzymy testy aplikacji i zbierzemy wyniki z CI.

[Dokumentacja infrastruktury](m3-infrastruktura.md)

## Podział pracy

| Osoba | Zadanie w M3 | Co pokazuje na odbiorze |
| --- | --- | --- |
| Patryk Niewrzoł — lider, architekt i infrastruktura | Realizuje KINO-13. Przygotował VM Edge i Cloud, podsieci MikroTik CHR i WireGuard. Uzgadnia z Kamilem dostęp do wdrożeń. Aktualizuje diagram, koordynuje integrację i składa instrukcję demo. | Pokazuje komunikację przez tunel. Po odłączeniu tunelu kiosk pokazuje ostatni repertuar, a strona WWW nadal przyjmuje rezerwacje. |
| Kamil Kaplyta — DevOps | Realizuje KINO-05. Przygotowuje Dockerfile i Compose, w tym PostgreSQL z trwałymi danymi w Cloud. Konfiguruje GitHub Actions do budowania obrazu, publikacji w GHCR i wdrażania na obie przygotowane VM. | Pokazuje przebieg CI, działające `/health` i ten sam digest obrazu na obu VM. |
| Kajetan Loska — bezpieczeństwo | Realizuje KINO-06. Dodaje Bandit, skan zależności i obrazu w Trivy oraz SBOM. Z Kamilem ustawia uprawnienia potoku i obsługę sekretów. Z Patrykiem sprawdza reguły dostępu między sieciami. | Krytyczny wynik lub błąd skanera blokuje publikację i wdrożenie. W logu widać powód. |
| Michał Krupa — aplikacja i testy | Zakończył KINO-04. Wspiera integrację i powtarza testy aplikacji po jej wdrożeniu na obie VM. | Pokazuje rezerwację z kodem, tylko jeden zapis po dwóch równoczesnych próbach zajęcia fotela oraz zachowanie kiosku po odłączeniu. |
| Bartek Klosa — metryki i logi | Uzgadnia z Michałem metryki dostępności, czasu odpowiedzi i błędów. Z Kamilem wiąże logi CI, Edge i Cloud z identyfikatorem wydania. Sprawdza odczyt metryk kiosku z Cloud przez WireGuard. | Pokazuje metryki obu aplikacji i zdarzenia powiązane z jednym wydaniem. Dashboard, alerty i ocena AI przypadają na M4. |

## Kolejność prac

1. **Najbliższy krok.** Patryk i Kamil uzgadniają dostęp do wdrożeń. Równolegle Kamil przygotowuje kontenery i PostgreSQL, a Kajetan przygotowuje kontrole bezpieczeństwa w CI.
2. **Do 7 grudnia.** Po uzgodnieniu dostępu Kamil z Michałem uruchamiają rezerwację na obu VM, a Patryk przełącza trasę kiosku na Edge. Kajetan sprawdza skany, a Bartek odczyt metryk i logi wydania.
3. **Do 9 grudnia.** Zespół przechodzi całe demo i zapisuje dowody. Patryk zbiera instrukcję i odnośniki do przebiegów CI.
4. **11 grudnia.** Pokaz udanego wydania, konfliktu rezerwacji, utraty tunelu i wydania zatrzymanego przez skan.

## Kryteria odbioru

- Udany przebieg CI pokazuje testy, skany, SBOM, publikację i wdrożenie tego samego digestu na obie VM.
- Rezerwacja z WWW i kiosku używa wspólnej bazy. Po dwóch równoczesnych próbach zajęcia fotela powstaje jeden zapis i jeden komunikat o zajętym miejscu.
- Po utracie WireGuard kiosk pokazuje ostatni repertuar oraz komunikat o niedostępności rezerwacji. Strona WWW nadal działa.
- Po próbie blokady log CI podaje powód zatrzymania, a na obu VM pozostaje wcześniejszy digest.
- Druga osoba może powtórzyć uruchomienie z instrukcji. Panel monitoringu i analiza AI są przewidziane na M4, a rollback zaplanowano osobno w backlogu.
