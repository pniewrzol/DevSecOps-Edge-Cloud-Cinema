# M2 — architektura i przepływ danych

```mermaid
flowchart LR
    U[Widz lub ekran w holu]
    subgraph G["GitHub — granica dostępu do kodu i wydań"]
        R[Repozytorium]
        C[CI — testy, Bandit, Trivy, SBOM]
        B[Bramka wydania]
        H[GHCR]
        R --> C --> B
        B -->|zatwierdzony obraz| H
    end
    subgraph E["Edge — oddzielna sieć laboratoryjna"]
        A[Aplikacja repertuaru Edge]
    end
    subgraph L["Cloud — osobna sieć, symulacja"]
        W[Aplikacja repertuaru Cloud]
        P[Kolektor i panel monitoringu]
        M[Model anomalii i alert]
        P --> M
    end
    H -->|obraz po digescie| A
    H -->|obraz po digescie| W
    U -->|HTTPS| A
    U -->|HTTPS| W
    C -->|wyniki i logi wydania| P
    A -->|metryki i logi| P
    W -->|metryki i logi| P
```

| Przepływ | Dane i zabezpieczenie |
| --- | --- |
| Repozytorium → CI | PR uruchamia testy, Bandit i skan zależności. Runner PR ma dostęp tylko do odczytu, bez sekretów wydania. |
| CI → GHCR | Chroniona gałąź uruchamia wydanie na osobnym krótkotrwałym runnerze. Skan obrazu i SBOM powstają przed publikacją. Zadanie publikacji używa uprawnienia zapisu wyłącznie do właściwego pakietu. |
| GHCR → Edge i Cloud | Osobne zadanie wdrożenia z zatwierdzeniem środowiska odczytuje obraz przez HTTPS i używa przypiętego digestu. Edge i Cloud mają odrębne tożsamości do odczytu. W symulacji używamy osobnych sieci Compose i oddzielnych punktów wejścia. |
| Widz → aplikacja | Odczyt syntetycznego repertuaru przez HTTPS. Panel operatora i punkty monitoringu wymagają uwierzytelnienia i są dostępne w sieci administracyjnej. |
| CI, Edge i Cloud → kolektor | Uwierzytelniony HTTPS. Zapisujemy wynik skanu, czas wdrożenia, wersję, wynik testu zdrowia, czas odpowiedzi i błędy HTTP. Każdy wpis ma czas, źródło i identyfikator wydania, bez sekretów i danych widzów. |

Aplikacja udostępnia repertuar oraz `/health`. Wydanie najpierw aktualizuje Cloud, sprawdza zdrowie, potem robi to samo na Edge. Wydania są wykonywane pojedynczo. Jeśli któryś test zdrowia nie przejdzie, proces odtwarza poprzedni zapisany digest na każdym już zmienionym węźle i ponownie sprawdza zdrowie. Brak poprzedniej wersji przy pierwszym wdrożeniu oznacza zatrzymanie próbnej wersji na zmienionych węzłach i alert. Log audytu pokazuje kto, kiedy, jaki digest próbował wdrożyć oraz wynik testów i cofnięcia.

## Monitoring i AI

Panel pokazuje wersję i zdrowie obu węzłów, czasy odpowiedzi oraz wynik ostatniego wydania. Przykładowy alert dotyczy skoku czasu odpowiedzi i liczby błędów po kontrolowanym wdrożeniu. Wersje i czasy dostajemy z CI, a odpowiedzi i błędy z Edge i Cloud.

Isolation Forest uczymy na normalnych oknach danych laboratoryjnych. Cechy to czas wdrożenia, czas odpowiedzi p95 i udział błędów HTTP. W osobnych seriach testowych oznaczamy okna normalne oraz z kontrolowanym opóźnieniem lub błędami aplikacji. Dzielimy dane według całych przebiegów, żeby okna z jednego wydania nie trafiły do obu zbiorów. Podajemy precision, recall i F1 klasy anomalii i porównujemy z regułą „p95 powyżej 500 ms”. Próg ustalamy przed testem. Wyniki opisują zachowanie w laboratorium. Alert pomaga operatorowi sprawdzić wydanie.
