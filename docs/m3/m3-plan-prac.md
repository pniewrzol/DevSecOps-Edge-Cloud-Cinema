# M3 — plan prac i podział zadań

**Odbiór 11 grudnia 2026.** Celem jest pierwsze wydanie systemu rezerwacji na dwóch maszynach wirtualnych Debian na Proxmoxie. Kiosk Edge i strona WWW w Cloud korzystają ze wspólnej bazy rezerwacji w Cloud.

Na 4 grudnia działają obie VM i tunel WireGuard. W obecnym demo kiosk działa obok API na Cloud. Przełączenie na Edge jest częścią integracji M3. [Dokumentacja infrastruktury](m3-infrastruktura.md)

| Osoba | Zadanie w M3 | Co pokazuje na odbiorze |
| --- | --- | --- |
| Patryk Niewrzoł — lider, architekt i infrastruktura | Realizuje KINO-13. Przygotowuje VM Edge i Cloud, rozdziela podsieci przez MikroTik CHR i zestawia WireGuard między Debianami. Uzgadnia z Kamilem dostęp do wdrożeń. Aktualizuje diagram, koordynuje integrację i składa instrukcję demo. | Pokazuje komunikację przez tunel. Po odłączeniu tunelu kiosk pokazuje ostatni repertuar, a strona WWW nadal przyjmuje rezerwacje. |
| Kamil Kaplyta — DevOps | Realizuje KINO-05. Przygotowuje Dockerfile i Compose, w tym PostgreSQL z trwałymi danymi w Cloud. Konfiguruje GitHub Actions do budowania obrazu, publikacji w GHCR i wdrażania na obie przygotowane VM. | Pokazuje przebieg CI, działające `/health` i ten sam digest obrazu na obu VM. |
| Kajetan Loska — bezpieczeństwo | Realizuje KINO-06. Dodaje Bandit, skan zależności i obrazu w Trivy oraz SBOM. Z Kamilem ustawia uprawnienia potoku i obsługę sekretów. Z Patrykiem sprawdza reguły dostępu między sieciami. | Krytyczny wynik lub błąd skanera blokuje publikację i wdrożenie. W logu widać powód. |
| Michał Krupa — aplikacja i testy | Realizuje KINO-04. Buduje repertuar, plan sali i rezerwację z kodem. Dodaje `/health`, test konfliktu miejsc i kopię repertuaru w kiosku z komunikatem o niedostępności rezerwacji po utracie tunelu. | Pokazuje rezerwację z kodem, tylko jeden zapis po dwóch równoczesnych próbach zajęcia fotela oraz zachowanie kiosku po odłączeniu. |
| Bartek Klosa — metryki i logi | Uzgadnia z Michałem metryki dostępności, czasu odpowiedzi i błędów. Z Kamilem wiąże logi CI, Edge i Cloud z identyfikatorem wydania. Sprawdza odczyt metryk kiosku z Cloud przez WireGuard. | Pokazuje metryki obu aplikacji i zdarzenia powiązane z jednym wydaniem. Dashboard, alerty i ocena AI przypadają na M4. |

## Kolejność prac

1. **Do 3 grudnia.** Patryk ustala adresy, zasady ruchu i dostęp dla zadania wdrożeniowego. Michał i Bartek uzgadniają API oraz metryki. Kamil i Kajetan przygotowują konfigurację kontenerów i kontroli CI.
2. **Do 7 grudnia.** Patryk przekazuje działające VM i tunel. Kamil oraz Michał uruchamiają rezerwację na obu VM. Kajetan sprawdza skany, a Bartek odczyt metryk i logi wydania.
3. **Do 9 grudnia.** Zespół przechodzi całe demo i zapisuje dowody. Patryk zbiera instrukcję i odnośniki do przebiegów CI.
4. **11 grudnia.** Pokaz udanego wydania, konfliktu rezerwacji, utraty tunelu i wydania zatrzymanego przez skan.

## Kryteria odbioru

- Udany przebieg CI pokazuje testy, skany, SBOM, publikację i wdrożenie tego samego digestu na obie VM.
- Rezerwacja z WWW i kiosku używa wspólnej bazy. Po dwóch równoczesnych próbach zajęcia fotela powstaje jeden zapis i jeden komunikat o zajętym miejscu.
- Po utracie WireGuard kiosk pokazuje ostatni repertuar oraz komunikat o niedostępności rezerwacji. Strona WWW nadal działa.
- Po próbie blokady log CI podaje powód zatrzymania, a na obu VM pozostaje wcześniejszy digest.
- Druga osoba może powtórzyć uruchomienie z instrukcji. Panel monitoringu i analiza AI są przewidziane na M4, a rollback zaplanowano osobno w backlogu.
