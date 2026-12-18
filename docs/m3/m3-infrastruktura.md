# Infrastruktura demonstracyjna Kino Edge–Cloud

Opis sieci opiera się na dokumentacji infrastruktury v1.3.1 i uwzględnia późniejsze zmiany w monitoringu oraz panel Runnera. Szczegóły dostępów i kopii zespół trzyma osobno. Wyniki prób i konfigurację opisaną przez operatora podajemy ze źródłami poniżej.

## Co działa na Proxmoxie

| Element | Zadanie |
| --- | --- |
| VM Cloud (Debian) | Docker Compose uruchamia stronę i API na TCP 5000 oraz PostgreSQL 16 z wolumenem `postgres-data`. Baza jest dostępna dla aplikacji w sieci Compose. |
| VM Edge (Debian) | Kiosk odpowiada na TCP 5001. Łączy się z API Cloud przez WireGuard i zachowuje ostatni repertuar w wolumenie `edge-cache`. Bez połączenia pokazuje repertuar i blokuje rezerwacje. |
| VM Runner (Debian) | GitHub Actions pobiera zadania przez połączenie wychodzące. Runner wdraża przez SSH ten sam obraz z GHCR na Cloud i Edge. Można na nim uruchomić osobną usługę panelu demonstracyjnego. |
| MikroTik CHR | RouterOS 7.25.3 według raportu. Rozdziela sieci VM i strefy DMZ oraz PROXY. |
| Monitoring na Cloud | Osobny Compose uruchamia Prometheusa, Grafanę, eksporter AI i Blackbox. Prometheus pobiera metryki Edge przez WireGuard, a Blackbox sprawdza osiągalność Edge w tunelu. |
| Portainer na Cloud | Jeden serwer pokazuje lokalne kontenery Cloud i środowisko Edge przez agenta. Operator skonfigurował połączenie z agentem przez CHR na TCP 9001 po adresie LAN Edge. |

App Cloud i kiosk działają w kontenerach. Jednostki `cinema-cloud.service`, `cinema-kiosk.service` i `cinema.target` pochodzą z pierwszego dema z Gunicornem. Po przełączeniu sprawdzono, że port 5000 na Cloud należy do Dockera i że stare procesy nie wróciły po restarcie VM. [Wdrożenie M3](m3-wdrozenie.md) · [Monitoring i wyniki M4](../m4/m4-monitoring-i-ai.md)

## Jak biegnie ruch

```mermaid
flowchart LR
    U[Przeglądarka] -->|HTTPS| F[Cloudflare]
    T[Cloudflared w DMZ] -->|Tunel wychodzący| F
    T -->|HTTPS 8443 z weryfikacją certyfikatu| P[Caddy i Basic Auth w PROXY]
    P -->|HTTP 5000| A[Cloud: strona i API]
    P -->|HTTP 5001| K[Edge: kiosk]
    A --> D[(PostgreSQL)]
    K --> L[(Kopia repertuaru)]
    K -->|API po WireGuard| A
    M[Prometheus na Cloud] -->|Metryki lokalne| A
    M -->|Metryki 5001 po WireGuard| K
    R[VM Runner] -->|HTTPS| G[GitHub Actions]
    R -->|SSH przez CHR| A
    R -->|SSH przez CHR| K
```

VM mają osobne segmenty i rezerwacje DHCP. Zaufany LAN i VPN mają trasy administracyjne przez router nadrzędny. Opcja DHCP 121 dostarcza trasę wybranym klientom. Dostęp nadal podlega regułom zapory. CHR odrzuca ruch między segmentami poza opisanymi wyjątkami i używa maskarady w kierunku WAN.

| Kierunek | Reguła wg dokumentacji operatora |
| --- | --- |
| Edge → Cloud poza tunelem | UDP 51820 dla WireGuard. Bezpośredni TCP 5000 jest blokowany. |
| Edge → Cloud w tunelu | TCP 5000 do API. Filtr `nftables` na Cloud przed przekierowaniem Dockera dopuszcza właściwego peera, odpowiedzi i ograniczony ICMP. |
| Cloud → Edge w tunelu | Prometheus czyta chronione `/metrics` kiosku na TCP 5001. Dostęp administracyjny odbywa się osobną trasą. |
| Cloud → agent Portainera na Edge | TCP 9001 po adresie LAN Edge przez CHR. |
| Runner → Cloud i Edge | TCP 22 przez CHR. Dostęp do pozostałych projektów jest blokowany. |
| Runner → WAN | HTTPS do GitHuba i GHCR, DNS do wyznaczonych resolverów oraz wyjątki dla RustDesk. |
| Cloudflared → WAN i PROXY | Połączenie wychodzące do Cloudflare na TCP/UDP 7844. Do Caddy w PROXY prowadzi TCP 8443. |
| Caddy → Cloud i Edge | TCP 5000 do strony/API i TCP 5001 do kiosku. |
| Zaufany LAN/VPN → VM | Dostęp administracyjny według reguł CHR, w tym SSH i Portainer tam, gdzie jest używany. |

Cloudflare Tunnel działa bez publicznego przekierowania portów. Cloudflared weryfikuje certyfikat Caddy i nazwę serwera. Caddy wymaga Basic Auth, przechowuje skróty haseł bcrypt i usuwa nagłówek `Authorization` przed wysłaniem żądania do aplikacji. Ostatni odcinek Caddy → aplikacja używa HTTP w wydzielonej sieci. Bezpośrednie wejście z LAN/VPN podlega regułom dostępu tej sieci.

Na CHR skrypty `CINEMA-STATUS`, `CINEMA-DISABLE` i `CINEMA-ENABLE` odczytują lub zmieniają reguły publikacji między DMZ i PROXY. Status `ONLINE` opisuje stan reguł. Stan aplikacji sprawdza się osobno przez publiczną trasę, z logowaniem i bez niego.

## Uruchomienie i sprawdzenie

1. Przygotuj na Proxmoxie VM Cloud, Edge i Runner, rezerwacje DHCP oraz trasy administracyjne. Przy klonowaniu sprawdź unikalne nazwy, MAC, `machine-id` oraz klucze hostów SSH. Na Cloud i Edge potrzebne są Docker Engine z poleceniem `docker compose`, WireGuard, `nftables` i `flock`.
2. Skonfiguruj filtr hosta i tunel. Na Cloud usługę `devsecops-wireguard-firewall.service` uruchamia się przed `wg-quick@wg0.service`. Sprawdź aktywność tunelu i dostęp do API. Odciski kluczy SSH potwierdź przez konsolę VM przed aktualizacją `CINEMA_KNOWN_HOSTS`.
3. Przygotuj `/opt/cinema/.env` na obu VM zgodnie z instrukcją wdrożenia. Dla monitoringu oba węzły potrzebują tego samego `METRICS_TOKEN`, a Edge dodatkowo `CINEMA_EDGE_WIREGUARD_BIND`. Konto wdrożeniowe zapisuje w `/opt/cinema` i obsługuje Dockera. Dostęp do grupy `docker` daje uprawnienia równoważne rootowi. Ogranicz użycie runnera do zaufanych wdrożeń. Etykieta służy do wyboru maszyny, a dostęp kontrolują ustawienia repozytorium i środowiska wdrożeniowego.
4. Wdróż Cloud, potem Edge. Na Cloud `/health` sprawdza też połączenie z bazą. Na Edge sprawdź `/health` i `online: true` w `/api/repertoire`. Porównaj digest obrazu na obu VM, po czym sprawdź publiczne trasy i zrób próbną rezerwację.
5. Na Cloud uruchom osobno monitoring. Sprawdź cele Prometheusa, pomiar ICMP do adresu Edge w WireGuardzie i HTTP 401 przy próbie odczytu `/metrics` bez tokenu. Grafana i Prometheus domyślnie słuchają na pętli zwrotnej Cloud. Operator korzysta z tunelu SSH. Panel Runnera ma osobne przekierowanie na port 8765. [Konfiguracja panelu i tuneli](../../scripts/kino-panel-demo/README.md)

[Instrukcja wdrożenia aplikacji i runnera](m3-wdrozenie.md) · [Instrukcja monitoringu i tunelu do Grafany](../m4/m4-monitoring-i-ai.md) · [Workflow wydania](../../.github/workflows/release.yml)

## Wyniki sprawdzeń i źródła

| Sprawdzenie | Wynik |
| --- | --- |
| Sieć administracyjna, segmentacja, SSH i Portainer | Raport operatora opisuje pozytywny wynik na badanych ścieżkach. Próby objęły też dostęp do API przez WireGuard oraz blokadę SSH i Portainera przez ten tunel. |
| Publiczne trasy | W raporcie operatora obie trasy bez Basic Auth zwróciły HTTP 401, a po zalogowaniu potwierdzono rezerwację. |
| CI/CD | W przebiegu #21 pierwsza próba `deploy` zakończyła się błędem. Raport operatora wskazuje nieaktualne `known_hosts`. W ostatniej próbie GitHub Actions potwierdza powodzenie `verify`, `publish` i `deploy`. [Przebieg #21](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/48886052911) |
| Blokada wydania | Celowy błąd Trivy zatrzymał zadanie `verify`, a publikacja i wdrożenie zostały pominięte. [Przebieg #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268) |
| Monitoring i AI | Przy odłączeniu WireGuard kiosk pokazał kopię repertuaru, a alert przeszedł do `Firing`. Po powrocie tunelu ustąpił. Potwierdzono kolejne oceny modelu na Cloud. [Odbiór M4](../m4/m4-monitoring-i-ai.md#odbiór-m4--11-grudnia-2026-r) |
| Kopie zapasowe | Operator potwierdził wykonanie kopii. Raport nie zawiera wyniku próbnego odtworzenia. |

## Utrzymanie i odzyskiwanie

- **Próba utraty połączenia.** Z konsoli Proxmoxa na Edge najpierw otwórz repertuar kiosku. Zatrzymaj `wg-quick@wg0.service`, odśwież kiosk i sprawdź komunikat offline oraz alert w Prometheusie. Włącz usługę ponownie i sprawdź `online: true`, `cinema-edge` w stanie `UP` i ustąpienie alertu.
- **Tunel po usunięciu interfejsu.** Jeśli właściwy `/etc/wireguard/wg0.conf` istnieje, przywróć interfejs przez `sudo systemctl restart wg-quick@wg0.service`. Brakujący plik odtwórz z kopii przeznaczonej dla tej VM.
- **Błąd klucza hosta SSH.** Porównaj odcisk z konsolą VM i zaktualizuj zweryfikowany wpis w `CINEMA_KNOWN_HOSTS`. Zachowaj ścisłą weryfikację hosta w potoku.
- **Błąd 502 albo brak metryk Edge.** Dla 502 sprawdź backend, Caddy, Cloudflared i reguły publikacji CHR. Dla braku metryk sprawdź WireGuard, port kiosku w tunelu i zgodność tokenu.
- **Kopie.** Według raportu obejmują CHR wraz z dodatkowym dyskiem, VM aplikacyjne i runnera, dane PostgreSQL, kiosku i monitoringu oraz konfigurację. Sam tekstowy eksport RouterOS nie obejmuje danych kontenerów, plików konfiguracji i certyfikatów. Kopie z kluczami i sekretami przechowuj poza repozytorium. Próbne odzyskiwanie zacznij w odizolowanej sieci od CHR, potem odtwórz Cloud z bazą, Edge, monitoring i runnera.
- **Rollback wydania.** Potok w `.github/workflows/release.yml` oraz skrypty `deploy/release.sh` i `deploy/rollback.sh` zapisują poprzedni stan (`.release.prev.env`, `compose.<rola>.prev.yaml`) i przy błędzie kontroli zdrowia przywracają poprzedni obraz oraz Compose na zmienionych węzłach (z zachowaniem wolumenów danych i wpisem w `.deploy-history.log`). Dostępny jest również ręczny rollback przez `workflow_dispatch` (`rollback=true`). Procedura i testy M5 są opisane w [dokumencie M5](../m5/m5-testy-i-odpornosc.md), a awaryjne wdrożenie ręczne w [instrukcji M3](m3-wdrozenie.md).

W M6 druga osoba odtwarza środowisko w odizolowanej sieci i sprawdza dostęp do usług oraz ślady wdrożeń. Zakres potwierdzonej izolacji dotyczy reguł sprawdzonych w próbach. Aktualny stan panelu Cloudflare może potwierdzić operator. [Procedura M6](../m6/m6-odtworzenie-i-audyt.md)

[Plan M3](m3-plan-prac.md) · [Architektura](../m2/m2-architektura.md) · [Backlog M5–M7](../m2/m2-backlog.md)
