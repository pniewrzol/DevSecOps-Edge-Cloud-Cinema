# M3 — plan prac i podział zadań

**Odbiór 11 grudnia 2026.** Celem jest pierwsze działające wydanie systemu rezerwacji miejsc od zmiany kodu, przez testy i skany w CI, aż do uruchomienia tego samego obrazu na symulowanych węzłach Edge i Cloud.

## Kto za co odpowiada

| Osoba | Zadanie w M3 | Co pokazuje na odbiorze |
| --- | --- | --- |
| Patryk Niewrzoł — lider i architekt | Uzgadnia z zespołem adresy usług, zasady rezerwacji i kolejność wdrożenia. Prowadzi backlog, przegląda aplikację i składa instrukcję uruchomienia oraz demo. | Zespół odtwarza wydanie z instrukcji. W README są linki do konfiguracji, testów i dowodów. |
| Kamil Kaplyta — Cloud / DevOps | Realizuje KINO-05. Przygotowuje Dockerfile, dwie oddzielne sieci Docker Compose, GitHub Actions, publikację w GHCR i automatyczne wdrożenie obrazu po digescie do obu symulowanych środowisk. Uruchamia trwałą bazę PostgreSQL w Cloud. | Edge i Cloud uruchamiają obraz z tym samym digestem. Oba punkty `/health` odpowiadają. |
| Kajetan Loska — bezpieczeństwo | Realizuje KINO-06. Dodaje Bandit, skan zależności i obrazu w Trivy oraz zapis SBOM. Razem z Kamilem ustawia minimalne uprawnienia zadań CI i pilnuje, żeby sekrety wydania były dostępne tylko w zadaniu wydania. | Krytyczny wynik lub błąd skanera blokuje publikację i wdrożenie. Log CI pokazuje powód, a SBOM jest przypisany do obrazu wydania. |
| Bartek Klosa — AI i monitoring | Uzgadnia z Kamilem i Michałem format prostych logów z CI, Edge i Cloud. Przygotowuje przykładowe dane z polami czasu, źródła, identyfikatora wydania, wersji i wyniku sprawdzenia zdrowia. | Zdarzenia z trzech źródeł da się powiązać z jednym wydaniem. Dane będą wejściem do monitoringu i modelu w M4. |
| Michał Krupa — aplikacja i QA | Realizuje KINO-04. Tworzy repertuar, plan sali i rezerwację z kodem we Flasku. Dodaje testy rezerwacji, konfliktu miejsc i `/health`. Przegląda wdrożenie Kamila i sprawdza aplikację na obu węzłach. | Widz rezerwuje miejsca przez WWW lub kiosk. Oba adresy zwracają stan zdrowia. Testy działają lokalnie oraz w CI. |

## Kolejność prac

1. **Do 3 grudnia.** Patryk z zespołem ustala ścieżki `/` i `/health`, format danych, API rezerwacji i adresy obu węzłów. Michał zaczyna aplikację. Kamil przygotowuje środowiska, a Kajetan i Bartek przygotowują kontrole CI i format logów.
2. **Do 7 grudnia.** Michał i Kamil uruchamiają rezerwację lokalnie na dwóch węzłach ze wspólną bazą w Cloud. Kamil podpina budowanie i testy w CI. Kajetan dodaje skany i SBOM. Bartek sprawdza, czy źródła zapisują powiązane zdarzenia.
3. **Do 9 grudnia.** Zespół przechodzi całą ścieżkę wydania, robi próbę blokady i zapisuje dowody. Patryk zbiera instrukcję i linki do przebiegów CI do wspólnego przeglądu.
4. **11 grudnia.** Na odbiorze pokazujemy udane wydanie, rezerwację z wyborem miejsca, próbę zajęcia tego samego fotela z dwóch kanałów, zdrowie obu węzłów oraz zatrzymane wydanie po kontrolowanym błędzie skanu.

## Kryteria odbioru

- Udany przebieg CI pokazuje testy, skany, publikację obrazu i wdrożenie na oba węzły.
- Zapisujemy digest obrazu i SBOM. Sprawdzamy ten sam digest i działający system na Edge i Cloud. Widz wybiera seans i miejsca, a po zatwierdzeniu dostaje kod do podania przy kasie.
- Dwie równoczesne próby zajęcia tego samego fotela kończą się jednym zapisem i jednym komunikatem o zajętym miejscu. Kiosk po odłączeniu Cloud pokazuje ostatni repertuar oraz komunikat o niedostępności rezerwacji.
- Po próbie blokady log CI podaje powód zatrzymania, a na obu węzłach pozostaje wcześniejsza wersja.
- Instrukcja pozwala drugiej osobie powtórzyć uruchomienie. Panel, model ML i ocena jego jakości przypadają na M4.
