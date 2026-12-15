# M2 — backlog

Plan kolejnych sprintów bazuje na harmonogramie z planu przedmiotu. Właściciel prowadzi zadanie, a druga osoba wykonuje przegląd przed odbiorem.

| ID | Etap | Zadanie | Właściciel / przegląd | Kryterium odbioru | Stan |
| --- | --- | --- | --- | --- | --- |
| KINO-01 | M1 | Karta, skład i repozytorium | O1 / O5 | Karta zawiera zakres i role, a zespół uzupełnił nazwiska i zatwierdził skład z prowadzącym. | Zakończone |
| KINO-02 | M2 | Diagram, ryzyka i backlog | O1 / O3 | Zaznaczone granice zaufania, opisane przepływy i ryzyka. Każde zadanie ma kryterium odbioru. | Przygotowane |
| KINO-03 | M2 | Próba bramki wydania | O3 / O2 | Bramka rozróżnia poprawny raport, krytyczny wynik i nieudany skan. | Sprawdzone lokalnie |
| KINO-04 | M3 · 11.12 | Aplikacja i testy | O5 / O1 | Repertuar, plan sali, rezerwacja z kodem, odmowa podwójnej rezerwacji, zachowanie kiosku po utracie połączenia z API, `/health` i testy na fikcyjnych danych. | Zakończone |
| KINO-05 | M3 · 11.12 | Kontenery i wydanie | O2 / O5 | CI buduje i promuje obraz, oba węzły uruchamiają ten sam digest, a rezerwacje są zapisywane w PostgreSQL na Cloud. Test obejmuje rezerwację i zachowanie po utracie łączności. | Zakończone. [Wdrożenie #10](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/48167906968) |
| KINO-13 | M3 · 11.12 | Infrastruktura Proxmox i sieć | O1 / O3 | Dwie VM Debian, podsieci rozdzielone przez CHR, działający WireGuard i dostęp uzgodniony z DevOps. | Zakończone. Dwie VM, CHR, WireGuard i dostęp runnera potwierdzone podczas wdrożenia |
| KINO-06 | M3 · 11.12 | Skany i uprawnienia | O3 / O2 | SAST, SCA, skan obrazu, SBOM. Krytyczna podatność lub błąd skanera blokuje publikację obrazu i wdrożenie. Zweryfikowany podział uprawnień. | Zakończone. Skany i SBOM potwierdzone. [Próba blokady #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268) |
| KINO-07 | M4 · 12.12 | Panel i alert | O4 / O2 | Panel pokazuje dane Cloud i Edge oraz wersje wdrożone przez CI. Pokazujemy jeden alert. | Zakończone. Alert wszedł w stan `Firing` po odłączeniu tunelu i ustąpił po jego przywróceniu. [Odbiór M4](../m4/m4-monitoring-i-ai.md#odbiór-m4--11-grudnia-2026-r) |
| KINO-08 | M4 · 12.12 | Model i ocena | O4 / O5 | Oznaczone serie testowe, precision, recall i F1 dla modelu i reguły bazowej. | Zakończone. Potwierdziliśmy kolejne oceny na Cloud. [Raport porównania modelu](../../ai/artifacts/evaluation_report.json) |
| KINO-09 | M5 · 15.01 | Rollback i testy odmowy | O2 / O3 | Raporty z kontrolowanego błędu budowy lub skanu, cofnięcia po błędzie zdrowia i odmowy dostępu. | Przygotowane w repozytorium. Zaimplementowano rollback (`release.sh`, `rollback.sh`, `release.yml`), testy odmowy i odporności (`test_m5_resilience.py`, `smoke-rollback.sh`) oraz listę usterek; próba na VM Proxmoxa przed odbiorem 15.01. [Plan i wyniki M5](../m5/m5-testy-i-odpornosc.md) |
| KINO-10 | M6 · 16.01 | Odtwarzalność i audyt | O3 / O1 | Druga osoba odtwarza wdrożenie z instrukcji, potwierdza ślady audytowe i zapisuje usterki. | Do zrobienia |
| KINO-11 | M7 · 31.01 | Demo i obrona | O1 / O5 | Demo całej ścieżki, dokumentacja, prezentacja i opis wkładu wszystkich osób. | Do zrobienia |
| KINO-12 | Po pierwszym przepływie | Panel obsługi kina | O5 / O3 | Pracownik po zalogowaniu może dodać seans, wyszukać rezerwację po kodzie i ją anulować. Zwolnione miejsce wraca na plan sali. | Do zrobienia |

Zależności: wdrożenie korzysta z gotowej infrastruktury, aplikacji i bramek CI. Panel monitoringu potrzebuje zdarzeń z wdrożenia, a test modelu potrzebuje zebranych i oznaczonych serii. Rollback wymaga pierwszego poprawnego wydania i zapisania digestu.
