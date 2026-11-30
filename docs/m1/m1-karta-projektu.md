# M1 — karta projektu

## Tytuł, problem i cel

**Kino Edge–Cloud — bezpieczne wydawanie aplikacji z repertuarem kina**

Obsługa kina potrzebuje repertuaru na ekranie w holu i na stronie WWW. Wadliwa aktualizacja może wyłączyć oba widoki. Chcemy automatycznie sprawdzić każdą wersję przed wydaniem i szybko wrócić do ostatniej działającej wersji, jeśli aktualizacja się nie powiedzie.

**Odbiorcy:** widzowie i obsługa kina. Demonstrację przygotujemy także dla osoby, która sprawdza przebieg wydań i alerty.

## Zakres MVP

- Prosta aplikacja pokazuje fikcyjne tytuły, godziny i sale. W holu działa kopia Edge, a stronę WWW udostępnia osobna kopia Cloud. Obie używają tego samego obrazu i danych testowych zawartych w wydaniu. Edge zachowuje ostatni repertuar, gdy traci łączność z Cloud.
- GitHub Actions uruchamia testy, SAST i skan zależności (SCA), buduje obraz, skanuje go i zapisuje SBOM. Krytyczne znalezisko lub błąd skanera zatrzymuje promocję wersji.
- Po zatwierdzeniu przez bramkę potok publikuje obraz w GHCR i wdraża go na Edge oraz Cloud po digescie. Test zdrowia przerywa nieudane wydanie. Wersję można cofnąć na oba węzły i potwierdzić to w logach.
- Monitoring zbiera informacje z CI, Edge i Cloud. Model ML oznacza anomalie wdrożeń i porównujemy go z prostym progiem czasu odpowiedzi.

## Technologia i przepływ

Python i Flask do repertuaru, Docker Compose do symulacji dwóch węzłów, GitHub Actions do CI/CD, Bandit do SAST, Trivy do skanów i SBOM. Do monitoringu planujemy centralny kolektor z metrykami Prometheus i widokiem Grafana, a do analizy anomalii scikit-learn.

Repozytorium → testy i skany → zatwierdzony obraz w GHCR → Edge i Cloud → monitoring i alerty. Szczegóły są na [diagramie M2](../m2/m2-architektura.md).

## Najważniejsze ryzyka

Wadliwy obraz może wyłączyć aplikację, więc testujemy zdrowie po wdrożeniu i zachowujemy poprzedni digest. Przejęty proces CI może dostać za dużo uprawnień, więc rozdzielamy sprawdzanie zmian od wydawania. Zbyt mało danych do ML ograniczy ocenę modelu, więc przygotujemy oznaczone serie prób laboratoryjnych i zapiszemy ograniczenia.

## Skład i role

| Osoba | Imię i nazwisko | Rola i zakres |
| --- | --- | --- |
| O1 | Do uzupełnienia | Lider i architekt. Koordynuje sprinty, trzyma aktualny diagram oraz integruje pracę zespołu. |
| O2 | Do uzupełnienia | Cloud / DevOps. Przygotowuje obrazy, rejestr, CI/CD, wdrożenia i rollback. |
| O3 | Do uzupełnienia | Bezpieczeństwo. Prowadzi analizę ryzyka, ustawia skany, uprawnienia i obsługę sekretów. |
| O4 | Do uzupełnienia | AI / monitoring. Zbiera dane, przygotowuje panel, alerty i ocenę modelu. |
| O5 | Do uzupełnienia | Aplikacja / QA. Buduje repertuar, pisze testy aplikacji i prowadzi scenariusz demo. |

Pięć osób to skład zadany przez grupę. Plan przedmiotu opisuje zespoły czteroosobowe, więc liczebność wymaga uzgodnienia z prowadzącym. Każdy zapisuje wkład w zadaniach, przeglądach i historii Git.
