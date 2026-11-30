# Dziennik decyzji i raport postępu

| Decyzja robocza | Uzasadnienie |
| --- | --- |
| Jeden obraz repertuaru dla Edge i Cloud | Dwa środowiska mogą odtworzyć tę samą wersję, a Edge może wyświetlać dane przy utracie połączenia. |
| Symulacja Edge i Cloud na oddzielnych sieciach | Możemy pokazać osobne wdrożenia i granice dostępu w laboratorium. |
| SBOM i wdrożenie po digescie | Wiemy, jakie zależności ma badany obraz i jaki obraz rzeczywiście działa. |
| Detekcja anomalii wdrożeń | Wynik można porównać z prostą regułą na tych samych przebiegach. |

## Raport postępu M1 → M2

Przygotowano kartę projektu z podziałem ról, diagram i przepływ danych, model zagrożeń oraz backlog. Lokalna próba bramki sprawdza reakcję na udany raport, wynik krytyczny i nieudany skan. Skład i role uzupełniono. Prowadzący zaakceptował pięcioosobowy zespół. Karta jest dostępna na GitHubie. Następny etap obejmuje aplikację, CI oraz pierwszy przepływ Edge–Cloud.
