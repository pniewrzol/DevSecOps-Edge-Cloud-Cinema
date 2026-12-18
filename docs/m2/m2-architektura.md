# M2 — architektura i przepływ danych

Diagram pokazuje działający układ aplikacji i monitoringu. Od 7 grudnia kiosk działa na osobnej VM Edge, a WWW, API i PostgreSQL na Cloud. Pierwsze wdrożenie wykonano ręcznie. 8 grudnia potwierdzono automatyczne wdrożenie obrazu z GHCR na obie VM. [Wdrożenie #10](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/48167906968) [Stan infrastruktury](../m3/m3-infrastruktura.md)

```mermaid
flowchart LR
    U[Widz na stronie WWW lub przy kiosku]
    subgraph G["GitHub — granica dostępu do kodu i wydań"]
        R[Repozytorium]
        C[CI — testy, Bandit, Trivy, SBOM]
        B[Bramka wydania]
        H[GHCR]
        J[Log wydania]
        R --> C --> B
        B -->|zatwierdzony obraz| H
    end
    subgraph E["Edge — Debian VM w podsieci Edge"]
        A[Kiosk Edge i kopia repertuaru]
    end
    subgraph L["Cloud — Debian VM w podsieci Cloud"]
        W[Strona WWW i API rezerwacji]
        D[(PostgreSQL)]
        W --> D
        P[Kolektor i panel monitoringu]
        M[Model anomalii i alert]
        P --> M
    end
    S[VM Runner — wdrożenia SSH i panel demonstracyjny]
    B -->|uruchamia wdrożenie| S
    S -->|SSH przez CHR| A
    S -->|SSH przez CHR| W
    H -->|obraz po digescie| A
    H -->|obraz po digescie| W
    U -->|HTTPS| A
    U -->|HTTPS| W
    A -->|HTTP przez WireGuard: repertuar i rezerwacje| W
    C -->|wyniki kontroli| J
    P -->|odczyt metryk przez WireGuard| A
    P -->|odczyt metryk lokalnie| W
```

| Przepływ | Dane i zabezpieczenie |
| --- | --- |
| Repozytorium → CI | PR uruchamia testy, Bandit i skan zależności. Runner PR ma dostęp tylko do odczytu, bez sekretów wydania. |
| CI → GHCR | Workflow buduje i skanuje obraz na runnerze GitHub Actions. Publikacja jest ograniczona do `main`. Skan obrazu i SBOM powstają przed publikacją. Zadanie publikacji dostaje uprawnienie `packages: write` i zapisuje obraz projektu. |
| GHCR → Edge i Cloud | Krok `deploy` używa środowiska `cinema-m3` i runnera z dostępem SSH do obu VM. Obie maszyny pobierają obraz z GHCR po przypiętym digescie. |
| Widz → aplikacja | Przeglądanie fikcyjnego repertuaru, wybór miejsc i rezerwacja przez HTTPS. Dostęp do demo wymaga logowania przez Caddy. Prometheus odczytuje metryki z tokenem. Grafana domyślnie jest dostępna lokalnie na Cloud. |
| Edge → API Cloud | W wariancie demo M3 kiosk pobiera repertuar i wysyła rezerwacje po HTTP wewnątrz szyfrowanego tunelu WireGuard. Dostęp ograniczają klucze peerów i reguły zapory. HTTPS i Basic Auth dotyczą publicznych tras przez Caddy. |
| Cloud → baza | API używa konta z uprawnieniami potrzebnymi do obsługi rezerwacji. Baza jest dostępna tylko w prywatnej sieci Cloud. |
| Prometheus → aplikacje | Na Cloud odczyt lokalny, na Edge odczyt przez WireGuard. Zbieramy liczbę żądań, opóźnienia i błędy 5xx. |
| CI → log wydania | Zapisujemy czas wdrożenia, digest, wynik skanu i zdrowie obu węzłów. Identyfikator wydania pozwala powiązać log z wersją aplikacji. |

MikroTik CHR rozdziela podsieci VM na Proxmoxie i przepuszcza ruch WireGuard. Tunel kończy się na obu Debianach. Kiosk używa tunelu do komunikacji z API. Prometheus z Cloud odczytuje metryki Edge przez tunel. Zespół potwierdził, że cele Cloud, Edge i AI mają status `UP`. W próbie odłączenia tunelu Cloud pozostał w stanie `UP`, a kiosk przeszedł na zapisany repertuar. [Wyniki M4](../m4/m4-monitoring-i-ai.md#odbiór-m4--11-grudnia-2026-r)

## Jak działa rezerwacja

Widz wybiera seans, odczytuje plan miejsc i zatwierdza wybór. Cloud sprawdza poprawność danych i zapisuje całą rezerwację w jednej transakcji. Baza dopuszcza tylko jeden aktywny zapis dla pary seans i miejsce. Jeśli którekolwiek miejsce jest już zajęte, Cloud zwraca konflikt, a widz dostaje odświeżony plan. Po zapisie Cloud zwraca kod rezerwacji do podania przy kasie. W kiosku offline zostaje ostatni repertuar oraz komunikat, że rezerwacja jest chwilowo niedostępna.

## Wydanie aplikacji

Potok wdraża na oba węzły obraz wskazany tym samym digestem, z konfiguracją odpowiadającą roli WWW/API albo kiosku. Aplikacja udostępnia `/health`. Baza rezerwacji jest przechowywana osobno od kontenera aplikacji. Przed aktualizacją potok zapisuje poprzednie wydanie i konfigurację Compose. Gdy kontrola po wdrożeniu zawiedzie, próbuje przywrócić zapisane wydanie na obu VM. Wolumen PostgreSQL zostaje na miejscu. Zmiany schematu muszą działać z poprzednią wersją aplikacji podczas wdrożenia. Ślad audytowy zapisuje się w `.deploy-history.log` oraz w podsumowaniu przebiegu GitHub Actions. [Testy i rollback M5](../m5/m5-testy-i-odpornosc.md)

## Monitoring i AI

Na Cloud działają Prometheus, Grafana i eksporter z własną implementacją Isolation Forest w Pythonie. Grafana pokazuje dostępność, opóźnienia, błędy i wersje uruchomione na obu VM. Brak odczytu metryk Edge uruchamia zwykły alert dostępności. Model służy do wykrywania nietypowej pracy aplikacji po aktualizacji. Blackbox osobno sprawdza osiągalność Edge przez WireGuard. Powiadomienia na Discordzie pozostają planem. [Instrukcja i stan M4](../m4/m4-monitoring-i-ai.md)

Isolation Forest uczymy na normalnych oknach danych laboratoryjnych. Model bierze pod uwagę czas odpowiedzi p95, odsetek odpowiedzi 5xx i liczbę żądań. Czas wdrożenia zapisujemy w logu jako kontekst. W osobnych seriach testowych oznaczamy okna normalne oraz z kontrolowanym opóźnieniem lub błędami aplikacji. Dzielimy dane według całych przebiegów, żeby okna z jednego wydania nie trafiły do obu zbiorów. Podajemy precision, recall i F1 klasy anomalii i porównujemy z regułą „p95 powyżej 500 ms lub ponad 5% odpowiedzi 5xx”. Progi zatwierdzamy przed testem. Wyniki opisują zachowanie w laboratorium. Alert pomaga operatorowi sprawdzić wydanie. Opcjonalnie skrypt w Cloud wysyła zbiorcze metryki do OpenRouter, by opisać alert. Klucz zostaje poza Git, a wykrywanie działa lokalnie przy niedostępności OpenRouter.
