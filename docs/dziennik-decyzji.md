# Dziennik decyzji i raport postępu

| Decyzja robocza | Uzasadnienie |
| --- | --- |
| Jeden obraz systemu rezerwacji dla Edge i Cloud | Dwa środowiska mogą odtworzyć tę samą wersję, a Edge może wyświetlać ostatnio zapisany repertuar przy utracie połączenia. |
| Cloud zapisuje wszystkie rezerwacje | Jedna baza pilnuje, by kiosk i WWW nie przydzieliły tego samego miejsca. Potwierdzeniem jest kod do podania przy kasie. |
| Proxmox, Cloud, Edge, Runner, CHR i WireGuard | CHR rozdziela podsieci. WireGuard łączy Cloud i Edge, a Runner wdraża aplikację przez sieć administracyjną. |
| SBOM i wdrożenie po digescie | Wiemy, jakie zależności ma badany obraz i jaki obraz rzeczywiście działa. |
| Detekcja anomalii wdrożeń na Cloud | Isolation Forest porównujemy z prostą regułą. OpenRouter może opcjonalnie opisać alert na podstawie zbiorczych metryk. |
| Automatyczny rollback i ślad `.deploy-history.log` | Przed wdrożeniem zapisujemy `.release.prev.env` i `compose.<rola>.prev.yaml`. Błąd zdrowia na Cloud lub Edge cofa zmienione węzły do poprzedniego digestu z zachowaniem danych PostgreSQL. |

## Raport postępu M1 → M2

Przygotowano kartę projektu z podziałem ról, diagram i przepływ danych, model zagrożeń oraz backlog. Lokalna próba bramki sprawdza reakcję na udany raport, wynik krytyczny i nieudany skan. Skład i role uzupełniono. Prowadzący zaakceptował pięcioosobowy zespół. Karta jest dostępna na GitHubie. Następny etap obejmuje aplikację, CI oraz pierwszy przepływ Edge–Cloud.

## Postęp M3 · 4 grudnia 2026 r.

KINO-04 jest zamknięte. W obecnym demo API i kiosk działają na Cloud, a osobna VM Edge i WireGuard są przygotowane. Do wykonania pozostały uzgodnienie dostępu do wdrożeń, zadania Kamila i Kajetana w CI/CD, przeniesienie kiosku i ponowne próby po migracji. [Stan M3 z 4 grudnia](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/blob/0ceec25/docs/m3/m3-plan-prac.md#stan-na-4-grudnia-2026-r)

## Postęp M3 · 7 grudnia 2026 r.

Obraz z udanego przebiegu GitHub Actions wdrożono ręcznie na obu VM. Cloud korzysta z PostgreSQL, a trasę publicznego kiosku przełączono na Edge. Ręczne przełączenie pozwoliło uruchomić demo przed odbiorem. Po przywróceniu interfejsu WireGuard zespół sprawdził API i `/health`. Do potwierdzenia pozostały automatyczne wdrożenie i próba blokady wydania. [Stan M3](m3/m3-plan-prac.md#stan-na-8-grudnia-2026-r)

## Zamknięcie M3 · 8 grudnia 2026 r.

Potwierdzono automatyczne wdrożenie na Cloud i Edge oraz działanie demo po wydaniu. Próba kontrolowana wykazała, że błąd Trivy zatrzymuje publikację i wdrożenie. Poprawki favicony i komunikatów mogą trafić do kolejnego wydania. [Wdrożenie #10](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/48167906968) · [Próba blokady #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268)

## Postęp M4 · 10 grudnia 2026 r.

Na Cloud uruchomiliśmy Prometheusa, Grafanę i eksporter AI. Prometheus odczytuje metryki z Cloud, Edge i AI. Ocena modelu na danych syntetycznych jest w repozytorium. Do odbioru pozostały pokaz alertu i sprawdzenie, czy eksporter wykonuje kolejne oceny na VM. [Instrukcja i wyniki M4](m4/m4-monitoring-i-ai.md)


## Zamknięcie M4 · 11 grudnia 2026 r.

Na VM Edge zatrzymaliśmy WireGuard. Kiosk pokazał zapisany repertuar, a alert w Prometheusie przeszedł do `Firing`. Po przywróceniu tunelu alert ustąpił, Edge wrócił do `UP`, a kiosk znów wyświetlił plan miejsc. Wykres w Prometheusie potwierdził kolejne oceny AI na Cloud. Sprawdziliśmy też poprawiony wykres błędów 5xx w Grafanie. Następny etap to próba cofnięcia wadliwego wdrożenia i sprawdzenie odmowy dostępu. [Wyniki M4](m4/m4-monitoring-i-ai.md#odbiór-m4--11-grudnia-2026-r) · [Backlog](m2/m2-backlog.md)

## Postęp M5 · 15 grudnia 2026 r.

Przygotowaliśmy mechanizm automatycznego i ręcznego rollbacku (`deploy/release.sh`, `deploy/rollback.sh`, zadanie `rollback` oraz wycofanie Cloud przy błędzie Edge w `.github/workflows/release.yml`), testy odporności i odmowy dostępu (`tests/test_m5_resilience.py`, `tests/smoke-rollback.sh`) oraz dokumentację testów i listę usterek. Do odbioru M5 (15.01) pozostaje wykonanie próbnego rollbacku i kontrolowanej blokady bezpośrednio w GitHub Actions na VM Proxmoxa. [Plan i dowody M5](m5/m5-testy-i-odpornosc.md) · [Backlog](m2/m2-backlog.md)

## Wyniki M5 i przygotowanie M6 · 17 grudnia 2026 r.

Próby #30 i #31 potwierdziły automatyczny powrót Cloud i Edge do poprzedniego wydania po wymuszonym błędzie na Edge. Po poprawce testu rollbacku wdrożenie #33 przeszło wszystkie etapy. W osobnym PR dodaliśmy panel demonstracyjny na Runnerze. Na M6 przygotowaliśmy procedurę odtworzenia i audytu. Wynik odtworzenia zapiszemy po wykonaniu próby. [Dowody M5](m5/m5-testy-i-odpornosc.md) · [Panel Runnera](../scripts/kino-panel-demo/README.md) · [Instrukcja M6](m6/m6-odtworzenie-i-audyt.md)
