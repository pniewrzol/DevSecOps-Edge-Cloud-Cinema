# M3 — infrastruktura demonstracyjna

Stan na **7 grudnia 2026 r.** Opis uwzględnia wcześniejszy raport infrastruktury (wersja 1.1) oraz ręczne wdrożenie i przełączenie kiosku na Edge.

## Co już działa

Na Proxmoxie działają dwie VM z Debianem. MikroTik CHR rozdziela podsieci, a WireGuard łączy maszyny. Zespół potwierdził działanie demo po przełączeniu kiosku. Aplikację na obu VM uruchomiono przez Docker Compose z obrazu opublikowanego przez GitHub Actions.

| Element | Stan po przełączeniu |
| --- | --- |
| Strona i API | Kontener na VM Cloud, TCP 5000 |
| PostgreSQL | Kontener na VM Cloud z trwałym wolumenem, dostępny dla aplikacji w sieci Compose |
| Kiosk | Kontener na VM Edge, TCP 5001, z wolumenem na kopię repertuaru |
| WireGuard | Kiosk pobiera repertuar i wysyła rezerwacje do API Cloud przez tunel |
| Dostęp z przeglądarki | Chroniona trasa strony prowadzi przez Caddy do Cloud, a trasa kiosku do Edge |

W poprzednim układzie obie usługi Gunicorn działały pod systemd na Cloud. Po udanym przełączeniu należy upewnić się, że poprzedni proces kiosku jest zatrzymany, a wyjątek Caddy → Cloud na porcie 5001 usunięty.

## Jak biegnie ruch

```mermaid
flowchart LR
    U[Przeglądarka] -->|HTTPS| F[Cloudflare]
    F ---|tunel wychodzący| T[Łącznik w wydzielonej strefie]
    T -->|HTTPS z weryfikacją certyfikatu| P[Caddy i Basic Auth]
    subgraph C["VM Cloud"]
        A[Strona i API 5000]
        D[(PostgreSQL)]
        A --> D
    end
    subgraph E["VM Edge"]
        K[Kiosk i kopia repertuaru 5001]
    end
    K -->|API po HTTP wewnątrz WireGuard| A
    P -->|HTTP w wydzielonej sieci| A
    P -->|HTTP w wydzielonej sieci| K
```

MikroTik CHR domyślnie odrzuca ruch między segmentami i dopuszcza określone wyjątki. Router widzi pakiety WireGuard na UDP 51820. Ruch po odszyfrowaniu filtruje zapora `nftables` na VM Cloud, przed przekierowaniem do kontenerów. Reguła dostępu do API ogranicza ruch do właściwych adresów obu końców tunelu.

| Kierunek | Zasada |
| --- | --- |
| Edge → Cloud poza tunelem | Dozwolony transport WireGuard na UDP 51820. Bezpośredni HTTP i SSH są blokowane |
| Edge → Cloud przez tunel | Dozwolony dostęp do API na TCP 5000. Dopuszczono też ograniczony ruch diagnostyczny i odpowiedzi na istniejące połączenia. Porty administracyjne są blokowane |
| Caddy → VM Cloud | Dostęp do strony/API na TCP 5000 |
| Caddy → VM Edge | Po przełączeniu dostęp do kiosku na TCP 5001 |
| VM → Internet i sieci prywatne | Ruch wychodzący do Internetu jest ograniczony zgodnie z polityką. Nowe połączenia do sieci prywatnych i zarządzania routerem są blokowane z wyjątkiem diagnostyki bramy |

## Uruchamianie i dostęp do demo

Docker Compose uruchamia aplikację, bazę i kiosk. Usługi `cinema-cloud.service` i `cinema-kiosk.service` należą do poprzedniego wariantu demonstracyjnego. Na VM Cloud `wg-quick@wg0.service` uruchamia tunel, a `devsecops-wireguard-firewall.service` ładuje reguły ograniczające ruch VPN.

Cloudflare Tunnel pozwala udostępnić demo bez przekierowywania portów na CHR i routerze nadrzędnym. Łącznik kontaktuje się z Caddy po HTTPS i sprawdza certyfikat wystawiony przez prywatny urząd certyfikacji. Caddy wymaga Basic Auth, weryfikuje hasła zapisane jako skróty bcrypt i usuwa nagłówek `Authorization` przed przekazaniem żądania do aplikacji. Odcinek Caddy → kontenery aplikacji używa HTTP w wydzielonej sieci. Basic Auth jest rozwiązaniem dla demo. W przyszłości można zastosować dostęp z uwierzytelnianiem wieloskładnikowym.

## Wyniki z raportu przed przełączeniem

| Próba | Wynik opisany w raporcie |
| --- | --- |
| Internet, DNS i HTTPS z obu VM | Działały |
| Izolacja od sieci prywatnych i ruch poza tunelem | Badane ścieżki były blokowane |
| Łączność WireGuard w obu kierunkach | 0% utraty pakietów w próbie ICMP |
| API przez tunel oraz obie aplikacje lokalnie | `/health` zwrócił `status: ok` |
| SSH i porty Portainera przez tunel | Blokada potwierdzona próbami i licznikami zapory |
| Publiczne `/health` strony i kiosku bez logowania | Obie trasy zwróciły HTTP 401 |

Te wyniki dotyczą wcześniejszego układu. Zachowanie kiosku bez dostępu do API sprawdzono przed migracją. Po przełączeniu kiosk działa na osobnej VM. Po odtworzeniu interfejsu WireGuard zespół potwierdził działanie API oraz poprawne odpowiedzi `/health`. To wynik sprawdzenia po przywróceniu łączności. Odtwarzanie środowiska z kopii pozostaje osobną próbą.

## Przeniesienie kiosku na Edge

1. Uruchomiono kiosk na VM Edge i wskazano API Cloud w tunelu WireGuard.
2. Na CHR dopuszczono ruch Caddy → Edge na TCP 5001. Upstream kiosku w Caddy przełączono na Edge. Zespół potwierdził działanie demo.
3. Po przełączeniu sprawdź, czy poprzedni proces kiosku jest zatrzymany i czy trasa Caddy → Cloud jest ograniczona do portu 5000.
4. Jeżeli podczas przełączenia publiczny kiosk zwraca błąd, przed zamknięciem poprzedniej trasy można przywrócić upstream Cloud na porcie 5001. Próba rollbacku wersji aplikacji jest zaplanowana na M5.

## Próba utraty połączenia i odtworzenie tunelu

Próbę wykonuj z konsoli Proxmoxa na Edge. Najpierw otwórz repertuar kiosku. Zatrzymaj usługę `wg-quick@wg0.service`, odśwież kiosk i sprawdź jego zachowanie offline. Potem przywróć usługę i sprawdź `/api/repertoire` z wynikiem `online: true` oraz odpowiedzi `/health`. Plik konfiguracji tunelu zachowaj przez całą próbę.

Jeżeli usunięto sam interfejs, a `/etc/wireguard/wg0.conf` istnieje, przywróć interfejs przez `sudo systemctl restart wg-quick@wg0.service`. Jeśli brakuje pliku, przywróć kopię konfiguracji tej VM. Do repozytorium zapisujemy wyłącznie wyniki prób, bez konfiguracji zawierającej klucze.

[Plan M3](m3-plan-prac.md) · [Architektura docelowa](../m2/m2-architektura.md) · [Backlog](../m2/m2-backlog.md)
