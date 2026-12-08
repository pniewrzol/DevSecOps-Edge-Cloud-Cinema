# M1 — karta projektu

## Tytuł, problem i cel

**Kino Edge–Cloud — bezpieczne wydawanie systemu rezerwacji miejsc w kinie**

Widzowie chcą sprawdzić repertuar, wybrać seans i zarezerwować miejsce na stronie WWW albo w kiosku w holu. Wadliwa aktualizacja może zatrzymać rezerwacje w obu kanałach. Chcemy automatycznie sprawdzić każdą wersję przed wydaniem i szybko wrócić do ostatniej działającej wersji, jeśli aktualizacja się nie powiedzie.

**Odbiorcy:** widzowie i obsługa kina. Demonstrację przygotujemy także dla osoby, która sprawdza przebieg wydań i alerty.

## Zakres MVP

Poniżej opisano zakres docelowy. [Bieżący stan prac](../m3/m3-plan-prac.md#stan-na-8-grudnia-2026-r)

- Widz wybiera seans, widzi wolne i zajęte miejsca na planie sali, zaznacza jedno lub więcej miejsc i dostaje kod rezerwacji do podania przy kasie. Strona WWW (Cloud) i kiosk w holu (Edge) korzystają z jednego źródła dostępności miejsc w Cloud. Przy utracie połączenia kiosk pokazuje ostatni zapisany repertuar i informuje o niedostępności rezerwacji. Dane do demo są fikcyjne. Panel obsługi do dodawania seansów, wyszukiwanie i anulowanie rezerwacji to kolejne kroki po pierwszym przepływie. Płatności są poza pierwszą wersją.
- GitHub Actions uruchamia testy, SAST i skan zależności (SCA), buduje obraz, skanuje go i zapisuje SBOM. Krytyczne znalezisko lub błąd skanera zatrzymuje promocję wersji.
- Po zatwierdzeniu przez bramkę potok publikuje obraz w GHCR i wdraża go na Edge oraz Cloud po digescie. Test zdrowia przerywa nieudane wydanie. Wersję można cofnąć na oba węzły i potwierdzić to w logach.
- Monitoring zbiera informacje z CI, Edge i Cloud. Model ML oznacza anomalie wdrożeń i porównujemy go z prostym progiem czasu odpowiedzi.

## Technologia i przepływ

Aplikacja używa Pythona i Flaska. Na Cloud planujemy PostgreSQL do przechowywania rezerwacji. W pierwszej wersji fikcyjne seanse są zapisane w kodzie. Plan wdrożenia obejmuje Docker Compose do uruchamiania usług na dwóch VM z Debianem na Proxmoxie, GitHub Actions do CI/CD, Bandit do SAST, Trivy do skanów i SBOM. MikroTik CHR rozdziela podsieci, a WireGuard łączy oba Debiany. Na Cloud planujemy Prometheus, Grafanę i analizę anomalii w scikit-learn.

Repozytorium → testy i skany → zatwierdzony obraz w GHCR → Edge i Cloud → monitoring i alerty. Szczegóły są na [diagramie M2](../m2/m2-architektura.md).

## Najważniejsze ryzyka

Dwie osoby mogą wybrać ten sam fotel, więc baza w Cloud wymusza unikalność miejsca w danym seansie. Wadliwy obraz może wyłączyć aplikację, więc testujemy zdrowie po wdrożeniu i zachowujemy poprzedni digest. Przejęty proces CI może dostać za dużo uprawnień, więc rozdzielamy sprawdzanie zmian od wydawania. Zbyt mało danych do ML ograniczy ocenę modelu, więc przygotujemy oznaczone serie prób laboratoryjnych i zapiszemy ograniczenia.

## Skład i role

| Osoba | Imię i nazwisko | Rola i zakres |
| --- | --- | --- |
| O1 | Patryk Niewrzoł | Lider, architekt i infrastruktura. Przygotowuje środowisko Proxmox, sieć CHR i tunel WireGuard. Koordynuje sprinty i integrację. |
| O2 | Kamil Kaplyta | DevOps. Przygotowuje obrazy, rejestr, CI/CD, wdrożenia i rollback. |
| O3 | Kajetan Loska | Bezpieczeństwo. Prowadzi analizę ryzyka, ustawia skany, uprawnienia i obsługę sekretów. |
| O4 | Bartek Klosa | AI / monitoring. Zbiera dane, przygotowuje panel, alerty i ocenę modelu. |
| O5 | Michał Krupa | Aplikacja / QA. Buduje system rezerwacji, pisze testy aplikacji i prowadzi scenariusz demo. |


Prowadzący zaakceptował pięcioosobowy skład zespołu.
