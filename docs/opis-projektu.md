# Kino Edge–Cloud prostymi słowami

Budujemy system, w którym można zarezerwować miejsce w fikcyjnym kinie. Widz może zrobić to na stronie internetowej albo w kiosku w holu. Pokazujemy też, jak bezpiecznie aktualizować ten system i jak zauważyć, że po aktualizacji coś działa gorzej.

## Jak widz rezerwuje miejsce

1. Wybiera film i godzinę seansu.
2. Na planie sali widzi wolne i zajęte fotele. Zaznacza miejsca i klika **Rezerwuj**.
3. Po zapisaniu rezerwacji dostaje kod do podania przy kasie. Jeśli ktoś właśnie zajął wybrane miejsce, widz dostaje komunikat i może wybrać inne.

Strona i kiosk korzystają z jednej bazy rezerwacji. Jeśli dwie osoby jednocześnie wybiorą fotel B5 na tym samym seansie, baza zapisze tylko jedną rezerwację tego fotela. Na pierwsze demo używamy fikcyjnych seansów. Panel pracownika do dodawania seansów, wyszukiwania i anulowania rezerwacji to dalszy krok. Płatności są poza pierwszą wersją.

## Gdzie działa system

**Proxmox** pozwala uruchomić kilka oddzielnych komputerów wirtualnych na jednym serwerze. W projekcie użyjemy dwóch takich komputerów z systemem Debian.

| Element | Co robi |
| --- | --- |
| **Edge** | Udaje komputer w kiosku w holu. Łączy się z Cloud, żeby pobrać repertuar, sprawdzić miejsca i przesłać rezerwację. Zachowuje ostatni pobrany repertuar. |
| **Cloud** | Udostępnia stronę kina i przyjmuje rezerwacje ze strony oraz z kiosku. PostgreSQL, czyli baza danych na tej maszynie, zapisuje seanse i rezerwacje. Cloud to w tym projekcie nazwa roli drugiej maszyny na Proxmoxie. |
| **MikroTik CHR i WireGuard** | CHR działa jako wirtualny router rozdzielający sieci. WireGuard tworzy szyfrowane połączenie między Debianami. Kiosk używa go do rozmowy z Cloud, a Cloud do pobierania pomiarów z kiosku. |

Jeśli tunel przestanie działać, kiosk pokaże zapisany repertuar i informację, że rezerwacja jest chwilowo niedostępna. Strona w Cloud nadal będzie mogła przyjmować rezerwacje.

## Jak trafia nowa wersja

**DevSecOps** oznacza tu, że sprawdzamy bezpieczeństwo przy każdej aktualizacji. GitHub Actions automatycznie uruchamia testy, sprawdza kod i biblioteki, a potem buduje i skanuje obraz aplikacji. Obraz to paczka z aplikacją i tym, czego potrzebuje ona do uruchomienia. Potok zapisuje też listę komponentów tej paczki, czyli SBOM.

Po udanych kontrolach paczka trafia do rejestru GitHuba (GHCR). Obie maszyny dostają tę samą, dokładnie wskazaną wersję obrazu. Krytyczna luka lub błąd skanowania zatrzymuje publikację. Jeśli już wdrożona wersja okaże się niesprawna, plan przewiduje przywrócenie poprzedniej działającej wersji. To nazywamy rollbackiem.

W repozytorium jest już [próba bramki wydania](m2/m2-dowod-wykonalnosci.md). Skrypt w Pythonie dostaje przykładowy wynik skanu i pokazuje decyzję „przepuść” albo „zatrzymaj”. Docelowa kontrola w M3 będzie korzystać z rzeczywistego skanu Trivy.

## Jak zauważymy awarię lub spowolnienie

Na Cloud **Prometheus** będzie zbierał pomiary z obu komputerów, a **Grafana** pokaże je na wykresach. Będzie można zobaczyć, czy kiosk odpowiada, ile czasu trwa odpowiedź i jak często aplikacja zwraca błędy. Utrata połączenia z kioskiem wywoła prosty alert dostępności.

Lokalny model **Isolation Forest** dostanie przykłady normalnej pracy. Później zaznaczy nietypowe okresy, na przykład gdy system po aktualizacji nadal odpowiada, ale robi to wolniej i częściej zgłasza błędy. Na tych samych próbach porównamy go z prostą regułą, która alarmuje po przekroczeniu ustalonych progów. Sprawdzimy, ile rzeczywistych problemów wykryła każda metoda i ile razy alarmowała bez powodu. Opcjonalnie **OpenRouter** może ułożyć krótki opis alertu z samych zbiorczych pomiarów. Wykrywanie będzie działać lokalnie na Cloud.

## Kto co robi i co pokażemy

| Osoba | Zadanie |
| --- | --- |
| **Patryk Niewrzoł** | Prowadzi projekt, projektuje układ usług i przygotowuje Proxmoxa, maszyny, router i tunel. |
| **Kamil Kaplyta** | Pakuje aplikację i automatyzuje jej publikację oraz wdrażanie na obu maszynach. |
| **Kajetan Loska** | Przygotowuje kontrole bezpieczeństwa i sprawdza, czy nieudany skan zatrzymuje wydanie. |
| **Michał Krupa** | Buduje aplikację rezerwacji i testuje m.in. wybór tego samego fotela oraz zachowanie kiosku po utracie połączenia. |
| **Bartek Klosa** | Przygotowuje pomiary i zapisy z systemu, a później panel, alerty i ocenę modelu. |

Na odbiorze **M3** pokażemy udane wdrożenie, rezerwację tego samego fotela z dwóch ekranów, zachowanie kiosku po przerwaniu tunelu i wydanie zatrzymane przez skan. W **M4** uruchomiliśmy monitoring i eksporter AI na Cloud. Prometheus odczytuje dane z obu VM i eksportera. Na odbiorze pokażemy alert i wyniki porównania modelu z prostą regułą. [Instrukcja M4](m4/m4-monitoring-i-ai.md) Strona i baza działają na VM Cloud, a kiosk na VM Edge. Na koniec M3 GitHub Actions wdrożył ten sam sprawdzony obraz na obie maszyny. [Plan M3](m3/m3-plan-prac.md) · [Architektura i monitoring](m2/m2-architektura.md) · [Zadania kolejnych etapów](m2/m2-backlog.md)
