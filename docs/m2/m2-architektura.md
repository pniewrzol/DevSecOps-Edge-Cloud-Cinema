# M2 — architektura i przepływ danych

Diagram pokazuje układ M3 oraz plan monitoringu M4. Od 7 grudnia kiosk działa na osobnej VM Edge, a WWW, API i PostgreSQL na Cloud. Obraz pobrano z GHCR i wdrożono ręcznie. [Stan infrastruktury](../m3/m3-infrastruktura.md)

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
| CI → GHCR | Chroniona gałąź uruchamia wydanie na osobnym krótkotrwałym runnerze. Skan obrazu i SBOM powstają przed publikacją. Zadanie publikacji używa uprawnienia zapisu wyłącznie do właściwego pakietu. |
| GHCR → Edge i Cloud | Osobne zadanie wdrożenia z zatwierdzeniem środowiska odczytuje obraz przez HTTPS i używa przypiętego digestu. Edge i Cloud mają odrębne tożsamości do odczytu. Compose uruchamia usługi osobno na każdej VM. Patryk i Kamil uzgadniają dostęp zadania wdrożeniowego do obu VM. |
| Widz → aplikacja | Przeglądanie fikcyjnego repertuaru, wybór miejsc i rezerwacja przez HTTPS. Panel operatora i punkty monitoringu wymagają uwierzytelnienia i są dostępne w sieci administracyjnej. |
| Edge → API Cloud | W wariancie demo M3 kiosk pobiera repertuar i wysyła rezerwacje po HTTP wewnątrz szyfrowanego tunelu WireGuard. Dostęp ograniczają klucze peerów i reguły zapory. HTTPS i Basic Auth dotyczą publicznych tras przez Caddy. |
| Cloud → baza | API używa konta z uprawnieniami potrzebnymi do obsługi rezerwacji. Baza jest dostępna tylko w prywatnej sieci Cloud. |
| Prometheus → aplikacje | Na Cloud odczyt lokalny, na Edge odczyt przez WireGuard. Zbieramy liczbę żądań, opóźnienia i błędy 5xx. |
| CI → log wydania | Zapisujemy czas wdrożenia, digest, wynik skanu i zdrowie obu węzłów. Identyfikator wydania pozwala powiązać log z wersją aplikacji. |

MikroTik CHR rozdziela podsieci VM na Proxmoxie i przepuszcza ruch WireGuard. Tunel kończy się na obu Debianach. Kiosk używa tunelu do komunikacji z API. Odczyt metryk Edge z Cloud przez tunel jest planowany na M4 i wymaga sprawdzenia odpowiedniej reguły dostępu. Kryterium odbioru przewiduje, że strona WWW działa także po przerwaniu tunelu.

## Jak działa rezerwacja

Widz wybiera seans, odczytuje plan miejsc i zatwierdza wybór. Cloud sprawdza poprawność danych i zapisuje całą rezerwację w jednej transakcji. Baza dopuszcza tylko jeden aktywny zapis dla pary seans i miejsce. Jeśli którekolwiek miejsce jest już zajęte, Cloud zwraca konflikt, a widz dostaje odświeżony plan. Po zapisie Cloud zwraca kod rezerwacji do podania przy kasie. W kiosku offline zostaje ostatni repertuar oraz komunikat, że rezerwacja jest chwilowo niedostępna.

## Wydanie aplikacji

W ręcznym wdrożeniu M3 oba węzły otrzymały obraz wskazany tym samym digestem, z konfiguracją odpowiadającą roli WWW/API albo kiosku. Aplikacja udostępnia `/health`. Baza rezerwacji jest przechowywana osobno od kontenera aplikacji. Rollback jest zaplanowany na M5. Cofnięcie obrazu ma zachować dane, a zmiany schematu muszą działać z poprzednią wersją aplikacji podczas wdrożenia. Automatyczne wdrożenie przewiduje najpierw aktualizację i sprawdzenie Cloud, następnie Edge. Przebieg wdrożeniowy na obu VM pozostaje do potwierdzenia. Wydania są wykonywane pojedynczo. Jeśli któryś test zdrowia nie przejdzie, proces odtwarza poprzedni zapisany digest na każdym już zmienionym węźle i ponownie sprawdza zdrowie. Brak poprzedniej wersji przy pierwszym wdrożeniu oznacza zatrzymanie próbnej wersji na zmienionych węzłach i alert. Log audytu pokazuje kto, kiedy, jaki digest próbował wdrożyć oraz wynik testów i cofnięcia.

## Monitoring i AI

Na M4 planujemy Prometheus, Grafanę i lokalny skrypt AI na Cloud. Grafana ma pokazywać zdrowie obu węzłów, opóźnienia i błędy. Brak odczytu metryk Edge ma uruchamiać zwykły alert dostępności. Obecny plan oceny AI dotyczy pogorszenia działania po aktualizacji. Wykrywanie masowych prób rezerwacji i komunikaty na Discordzie są propozycjami do decyzji zespołu.

Isolation Forest uczymy na normalnych oknach danych laboratoryjnych. Cechy to czas odpowiedzi p95, odsetek odpowiedzi 5xx i liczba żądań. Czas wdrożenia zapisujemy w logu jako kontekst. W osobnych seriach testowych oznaczamy okna normalne oraz z kontrolowanym opóźnieniem lub błędami aplikacji. Dzielimy dane według całych przebiegów, żeby okna z jednego wydania nie trafiły do obu zbiorów. Podajemy precision, recall i F1 klasy anomalii i porównujemy z regułą „p95 powyżej 500 ms lub ponad 5% odpowiedzi 5xx”. Progi zatwierdzamy przed testem. Wyniki opisują zachowanie w laboratorium. Alert pomaga operatorowi sprawdzić wydanie. Opcjonalnie skrypt w Cloud wysyła zbiorcze metryki do OpenRouter, by opisać alert. Klucz zostaje poza Git, a wykrywanie działa lokalnie przy niedostępności OpenRouter.
