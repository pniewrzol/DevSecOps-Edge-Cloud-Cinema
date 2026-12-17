# Kino Edge–Cloud prostymi słowami

Budujemy system, w którym można zarezerwować miejsce w fikcyjnym kinie. Widz może zrobić to na stronie internetowej albo w kiosku w holu. Pokazujemy też, jak bezpiecznie aktualizować ten system i jak zauważyć, że po aktualizacji coś działa gorzej.

## Jak widz rezerwuje miejsce

1. Wybiera film i godzinę seansu.
2. Na planie sali widzi wolne i zajęte fotele. Zaznacza miejsca i klika **Rezerwuj**.
3. Po zapisaniu rezerwacji dostaje kod do podania przy kasie. Jeśli ktoś właśnie zajął wybrane miejsce, widz dostaje komunikat i może wybrać inne.

Strona i kiosk korzystają z jednej bazy rezerwacji. Jeśli dwie osoby jednocześnie wybiorą fotel B5 na tym samym seansie, baza zapisze tylko jedną rezerwację tego fotela. W pokazie używamy fikcyjnych seansów. Panel kasjera i płatności pozostają poza obecnym zakresem.

## Gdzie działa system

**Proxmox** uruchamia trzy maszyny wirtualne z Debianem. Cloud i Edge obsługują widzów, a Runner wykonuje zadania wdrożeniowe.

| Element | Co robi |
| --- | --- |
| **Edge** | Udaje komputer w kiosku w holu. Łączy się z Cloud, żeby pobrać repertuar, sprawdzić miejsca i przesłać rezerwację. Zachowuje ostatni pobrany repertuar. |
| **Cloud** | Udostępnia stronę kina i przyjmuje rezerwacje ze strony oraz z kiosku. PostgreSQL, czyli baza danych na tej maszynie, zapisuje seanse i rezerwacje. Cloud to w tym projekcie nazwa roli drugiej maszyny na Proxmoxie. |
| **Runner** | Łączy się przez SSH z Cloud i Edge podczas wdrożenia. Na tej maszynie działa też panel, z którego można sprawdzić gotowość pokazu i wywołać kontrolowaną awarię. |
| **MikroTik CHR i WireGuard** | CHR działa jako wirtualny router rozdzielający sieci. WireGuard tworzy szyfrowane połączenie między Debianami. Kiosk używa go do rozmowy z Cloud, a Cloud do pobierania pomiarów z kiosku. |

Jeśli tunel przestanie działać, kiosk pokaże zapisany repertuar i informację, że rezerwacja jest chwilowo niedostępna. Strona w Cloud nadal będzie mogła przyjmować rezerwacje.

## Jak trafia nowa wersja

**DevSecOps** oznacza tu, że sprawdzamy bezpieczeństwo przy każdej aktualizacji. GitHub Actions automatycznie uruchamia testy, sprawdza kod i biblioteki, a potem buduje i skanuje obraz aplikacji. Obraz to paczka z aplikacją i tym, czego potrzebuje ona do uruchomienia. Potok zapisuje też listę komponentów tej paczki, czyli SBOM.

Po udanych kontrolach paczka trafia do rejestru GitHuba (GHCR). Obie maszyny dostają tę samą, dokładnie wskazaną wersję obrazu. Krytyczna luka lub błąd skanowania zatrzymuje publikację. Jeśli kontrola po wdrożeniu wykryje problem, potok próbuje przywrócić poprzednie wydanie na obu VM. To nazywamy rollbackiem.

Potok wydania używa Trivy do skanowania zależności i obrazu aplikacji. W przebiegu #6 wywołaliśmy kontrolowany błąd skanera. GitHub Actions pominął publikację i wdrożenie. W repozytorium zachowaliśmy też próbę bramki z M2, w której prosty skrypt oceniał przykładowy raport. [Próba #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268) · [Próba z M2](m2/m2-dowod-wykonalnosci.md)

## Jak zauważymy awarię lub spowolnienie

Na Cloud **Prometheus** zbiera pomiary z obu maszyn, a **Grafana** pokazuje dostępność, czas odpowiedzi i odsetek błędów. Po przerwaniu tunelu WireGuard Prometheus wykrywa brak metryk z kiosku i uruchamia alert.

Lokalny model **Isolation Forest** wykrywa nietypowe połączenia opóźnień, błędów i natężenia ruchu. Porównaliśmy go z prostą regułą progową na przygotowanych danych testowych. Na Cloud potwierdziliśmy kolejne oceny modelu. Po wykryciu anomalii OpenRouter może przygotować krótki opis na podstawie zbiorczych pomiarów. Opis pojawia się w Grafanie. [Wyniki M4](m4/m4-monitoring-i-ai.md)

## Kto co robi i co pokażemy

| Osoba | Zadanie |
| --- | --- |
| **Patryk Niewrzoł** | Prowadzi projekt, projektuje układ usług i przygotowuje Proxmoxa, maszyny, router i tunel. |
| **Kamil Kaplyta** | Pakuje aplikację i automatyzuje jej publikację oraz wdrażanie na obu maszynach. |
| **Kajetan Loska** | Przygotowuje kontrole bezpieczeństwa i sprawdza, czy nieudany skan zatrzymuje wydanie. |
| **Michał Krupa** | Buduje aplikację rezerwacji i testuje m.in. wybór tego samego fotela oraz zachowanie kiosku po utracie połączenia. |
| **Bartek Klosa** | Przygotowuje pomiary i zapisy z systemu, a później panel, alerty i ocenę modelu. |

W **M3** sprawdziliśmy rezerwację, konflikt o fotel, pracę kiosku bez tunelu, automatyczne wdrożenie i blokadę wydania przez skan. W **M4** potwierdziliśmy alert po odłączeniu tunelu, jego ustąpienie po powrocie połączenia i kolejne oceny modelu na Cloud. W **M5** celowa awaria kontroli zdrowia Edge potwierdziła powrót do poprzedniej wersji na obu VM. W **M6** druga osoba odtwarza środowisko i zapisuje wynik audytu. [Dowody M5](m5/m5-testy-i-odpornosc.md) · [Instrukcja M6](m6/m6-odtworzenie-i-audyt.md) · [Panel na Runnerze](../scripts/kino-panel-demo/README.md)
