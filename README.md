# Kino Edge–Cloud

Projekt WSTI PZBI, temat 04 „DevSecOps: bezpieczne wdrażanie aplikacji Edge–Cloud”.
Budujemy proces bezpiecznego wydawania systemu rezerwacji miejsc w fikcyjnym kinie. Na tym etapie repozytorium zawiera opis środowiska demonstracyjnego na Proxmoxie (Debian Edge i Cloud, MikroTik CHR oraz WireGuard), dokumentację M1 i M2, próbę bramki wydania oraz plan M3.

[Opis projektu prostymi słowami](docs/opis-projektu.md)

| Etap | Materiały |
| --- | --- |
| M1 | [Karta projektu i skład zespołu](docs/m1/m1-karta-projektu.md) |
| M2 | [Architektura i przepływ danych](docs/m2/m2-architektura.md) · [Model zagrożeń](docs/m2/m2-model-zagrozen.md) · [Backlog](docs/m2/m2-backlog.md) · [Dowód wykonalności](docs/m2/m2-dowod-wykonalnosci.md) |
| M3 | [Plan prac i podział zadań](docs/m3/m3-plan-prac.md) · [Infrastruktura demonstracyjna](docs/m3/m3-infrastruktura.md) |
| Praca zespołu | [Dziennik decyzji i raport postępu](docs/dziennik-decyzji.md) |

Dokumenty etapów trzymamy w `docs/mN/` i nazywamy `mN-nazwa-dokumentu.md`. Używamy małych liter, myślników i nazw bez polskich znaków. Kod próby jest w `poc/`. Numery zadań mają format `KINO-01`. Gałąź robocza może mieć nazwę `kino-01-repertuar`. Każde zadanie ma właściciela, kryterium odbioru i przegląd drugiej osoby. Przed spotkaniami aktualizujemy backlog i dziennik decyzji oraz udostępniamy materiały do przeglądu.

Wymagania projektu opracowano na podstawie katalogu tematów (temat 04) i planu przedmiotu (sekcje 2–7 i 9).
