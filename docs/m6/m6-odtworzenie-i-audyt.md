# M6 — odtworzenie środowiska i audyt

Odbiór techniczny jest zaplanowany na **16 stycznia 2027 r.** Według planu przedmiotu w M6 pokazujemy działający prototyp i przeglądamy konfigurację. W ramach KINO-10 druga osoba powtarza uruchomienie z instrukcji i zapisuje wynik. Próba odtworzenia z kopii jest do wykonania. [Plan przedmiotu](../WSTI_PZBI_plan_przedmiotu.pdf) · [Backlog](../m2/m2-backlog.md)

## Który wariant wybrać

| Wariant | Co odtwarzamy | Co sprawdzamy |
| --- | --- | --- |
| **Pełne odtworzenie na Proxmoxie** | Kopie VM CHR, Cloud, Edge i Runner wraz z danymi i konfiguracją. | Czy z kopii wracają rezerwacje, kiosk, tunel, monitoring i dostęp administracyjny. |
| **Świeże uruchomienie Cloud i Edge** | Dwie nowe VM z Debianem na Proxmoxie, VMware lub innym hypervisorze. Na obu używamy obrazu z tego samego wydania. | Czy druga osoba umie uruchomić stronę, bazę i kiosk według dokumentacji. W tym wariancie sprawdzamy aplikację i zachowanie offline. CHR, monitoring i Runner nadal wymagają osobnego przeglądu podczas audytu. |

Pełne odtworzenie pokazuje odzyskanie danych i konfiguracji. Świeże uruchomienie pokazuje, że instrukcja wystarcza do uruchomienia aplikacji na innym środowisku. Można wykonać oba warianty, a w raporcie podać zakres każdego.

## A. Odtworzenie kopii na Proxmoxie

1. Wybierz zestaw kopii z tego samego okresu. Zapisz datę kopii, identyfikatory VM, wydanie aplikacji i godzinę rozpoczęcia. Sprawdź, czy kopie obejmują dane PostgreSQL, konfigurację sieci i dodatkowy dysk CHR. [Co obejmują kopie](../m3/m3-infrastruktura.md#utrzymanie-i-odzyskiwanie)
2. Przygotuj odizolowaną sieć testową i przywróć VM pod innymi identyfikatorami. Przed startem przypisz ich karty do sieci testowej. Kopie mogą zawierać te same adresy, klucze WireGuard i dane dostępowe. Zostaw wyłączone połączenia do produkcyjnej sieci, publicznego tunelu i GitHub Actions. Runner uruchom w laboratorium z wyłączoną usługą rejestracji zadań GitHuba.
3. Uruchom po kolei CHR, Cloud z PostgreSQL, Edge i monitoring. Z konsoli Proxmoxa sprawdź adresy i dostęp SSH. Porównaj stan WireGuarda z oczekiwanym, uruchom panel Runnera, jeśli jest częścią próby, i sprawdź połączenia z Cloud i Edge.
4. Wykonaj testy z listy poniżej. Jeśli w kopii była zapisana rezerwacja demonstracyjna, potwierdź zajętość tego miejsca przed utworzeniem nowej rezerwacji.
5. Zapisz czas do pierwszej udanej rezerwacji i czas do uruchomienia całego sprawdzanego zestawu. Po próbie zatrzymaj kopie. Jeżeli zespół planuje przełączenie adresów używanych na co dzień, zrób to jako osobną operację po zatrzymaniu oryginałów i sprawdzeniu docelowych połączeń.

## B. Świeże uruchomienie Cloud i Edge

1. Przygotuj dwie VM z Debianem i Docker Compose w jednej odizolowanej sieci testowej. Wybierz udane wydanie w Actions i zapisz pełny adres obrazu z GHCR razem z digestem. Pobierz pliki Compose z tego samego commita.
2. Przygotuj konfigurację obu VM według [instrukcji ręcznego wdrożenia](../m3/m3-wdrozenie.md#ręczne-wdrożenie-awaryjne). Cloud skonfiguruj do nasłuchu na swoim adresie w sieci testowej. Na Edge ustaw `CINEMA_CLOUD_URL` na testowy adres Cloud i port 5000. W tym wariancie przykład wykorzystuje połączenie w sieci testowej. WireGuard sprawdź osobno, jeśli należy do zakresu próby.
3. Uruchom Cloud i poczekaj na `/health`. Uruchom Edge. Otwórz kiosk na porcie 5001, sprawdź repertuar, testową rezerwację i zachowanie po chwilowym zatrzymaniu aplikacji Cloud. Po ponownym uruchomieniu Cloud sprawdź, czy kiosk wrócił do trybu online.
4. Zapisz użyty hypervisor, commit, digest i wyniki. Świeży PostgreSQL wystarcza do demonstracji nowych rezerwacji. Jeśli celem próby jest również odzyskanie danych, użyj testowej kopii bazy i odnotuj to w raporcie.

## Co sprawdzić

| Sprawdzenie | Oczekiwany wynik |
| --- | --- |
| Zdrowie i wersja | Oba `/health` zwracają HTTP 200 i właściwą rolę. Kontenery aplikacji wskazują ten sam digest obrazu. |
| Rezerwacja | Widz dostaje kod testowej rezerwacji. To samo miejsce jest zajęte na stronie i w kiosku. |
| Kiosk offline i powrót | Po krótkiej przerwie kiosk pokazuje ostatni repertuar i blokuje rezerwację. Gdy API wróci, `/api/repertoire` kiosku ponownie zwraca `online: true`. |
| Monitoring, jeśli objęty próbą | Cele Cloud, Edge i AI odpowiadają. Po przerwaniu i przywróceniu tunelu widać zmianę pomiaru WireGuarda i ustąpienie alertu Edge. |
| Dostęp i ślad wydania | Porównaj reguły CHR z diagramem, sprawdź ustawienia ochrony `main`, środowiska `cinema-m3`, runnera i dostępu do GHCR. Wskaż przykładowy przebieg, SBOM, digest i wpis z historii wdrożeń. [Model zagrożeń](../m2/m2-model-zagrozen.md) · [Ślady audytowe](../m5/m5-testy-i-odpornosc.md#ślady-audytowe-wydań-i-odmów) |

## Co zapisać po próbie

- Data, osoba wykonująca próbę, wariant, źródło kopii lub commit i digest.
- Dla każdej kontroli wynik **OK**, **błąd** albo **poza zakresem**. Dodaj link do przebiegu, log lub zrzut ekranu bez sekretów i kodów rezerwacji.
- Czas odtworzenia, napotkane usterki oraz osoba odpowiedzialna za każdą poprawkę. Po próbie uzupełnij backlog i dziennik decyzji.

[Infrastruktura](../m3/m3-infrastruktura.md) · [Wdrożenie Cloud i Edge](../m3/m3-wdrozenie.md) · [Monitoring i Grafana](../m4/m4-monitoring-i-ai.md) · [Dziennik decyzji](../dziennik-decyzji.md)
