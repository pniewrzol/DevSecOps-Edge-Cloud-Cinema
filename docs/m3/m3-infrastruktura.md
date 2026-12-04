# M3 — infrastruktura demonstracyjna

Stan na **4 grudnia 2026 r.** Opis na podstawie publicznej dokumentacji infrastruktury, wersja 1.1.

## Co już działa

Na Proxmoxie są dwie maszyny wirtualne z Debianem. MikroTik CHR rozdziela ich podsieci, a WireGuard łączy obie maszyny szyfrowanym tunelem. VM Edge jest przygotowana, a dostęp z niej do API przez tunel został sprawdzony.

**W obecnym demo strona/API i kiosk działają na VM Cloud.** Są to dwie usługi Gunicorn uruchamiane przez systemd. API odpowiada na lokalnym porcie 5000. Kiosk na porcie 5001 nasłuchuje na adresie VM w podsieci Cloud. Po restarcie usług sprawdzono działanie API oraz strony kiosku, repertuaru i planu miejsc. Przeniesienie kiosku na VM Edge to następny krok. Wyniki opisane niżej dotyczą środowiska demonstracyjnego i zbadanych ścieżek.

| Element | Stan obecny | Po przeniesieniu kiosku |
| --- | --- | --- |
| Strona i API | Gunicorn na VM Cloud, TCP 5000 | Pozostają na VM Cloud |
| Kiosk | Gunicorn na VM Cloud, TCP 5001 | Działa na VM Edge, TCP 5001 |
| WireGuard | Tunel między VM działa. Zweryfikowano dostęp Edge do API | Kiosk pobiera repertuar i wysyła rezerwacje przez tunel |
| Dostęp z przeglądarki | Dwie chronione trasy demo prowadzą przez Caddy do Cloud | Trasa strony zostaje na Cloud, trasa kiosku prowadzi na Edge |

## Jak biegnie ruch

```mermaid
flowchart LR
    U[Przeglądarka] -->|HTTPS| F[Cloudflare]
    F ---|tunel wychodzący| T[Łącznik w wydzielonej strefie]
    T -->|HTTPS z weryfikacją certyfikatu| P[Caddy i Basic Auth]
    subgraph C["VM Cloud"]
        A[Strona i API 5000]
        K[Kiosk 5001]
    end
    E[VM Edge przygotowana do migracji] -->|API po HTTP wewnątrz WireGuard| A
    P -->|HTTP w wydzielonej sieci| A
    P -->|HTTP w wydzielonej sieci| K
```

MikroTik CHR domyślnie odrzuca ruch między segmentami i dopuszcza określone wyjątki. Router widzi pakiety WireGuard na UDP 51820. Ruch po odszyfrowaniu filtruje zapora `nftables` na VM Cloud, przed przekierowaniem do kontenerów. Reguła dostępu do API ogranicza ruch do właściwych adresów obu końców tunelu.

| Kierunek | Zasada |
| --- | --- |
| Edge → Cloud poza tunelem | Dozwolony transport WireGuard na UDP 51820. Bezpośredni HTTP i SSH są blokowane |
| Edge → Cloud przez tunel | Dozwolony dostęp do API na TCP 5000. Dopuszczono też ograniczony ruch diagnostyczny i odpowiedzi na istniejące połączenia. Porty administracyjne są blokowane |
| Caddy → VM Cloud | Dozwolony dostęp do procesu strony/API na TCP 5000 i obecnego kiosku na TCP 5001 |
| VM → Internet i sieci prywatne | Ruch wychodzący do Internetu jest ograniczony zgodnie z polityką. Nowe połączenia do sieci prywatnych i zarządzania routerem są blokowane z wyjątkiem diagnostyki bramy |

## Uruchamianie i dostęp do demo

`systemd` uruchamia `cinema-cloud.service` i `cinema-kiosk.service`. Obie usługi są zgrupowane pod `cinema.target`. Na VM Cloud `wg-quick@wg0.service` uruchamia tunel, a `devsecops-wireguard-firewall.service` ładuje reguły ograniczające ruch VPN.

Cloudflare Tunnel pozwala udostępnić demo bez przekierowywania portów na CHR i routerze nadrzędnym. Łącznik kontaktuje się z Caddy po HTTPS i sprawdza certyfikat wystawiony przez prywatny urząd certyfikacji. Caddy wymaga Basic Auth, weryfikuje hasła zapisane jako skróty bcrypt i usuwa nagłówek `Authorization` przed przekazaniem żądania do aplikacji. Odcinek Caddy → Gunicorn używa HTTP w wydzielonej sieci. Basic Auth jest rozwiązaniem dla demo. W przyszłości można zastosować dostęp z uwierzytelnianiem wieloskładnikowym.

## Wyniki sprawdzeń

| Próba | Wynik opisany w raporcie |
| --- | --- |
| Internet, DNS i HTTPS z obu VM | Działały |
| Izolacja od sieci prywatnych i ruch poza tunelem | Badane ścieżki były blokowane |
| Łączność WireGuard w obu kierunkach | 0% utraty pakietów w próbie ICMP |
| API przez tunel oraz obie aplikacje lokalnie | `/health` zwrócił `status: ok` |
| SSH i porty Portainera przez tunel | Blokada potwierdzona próbami i licznikami zapory |
| Publiczne `/health` strony i kiosku bez logowania | Obie trasy zwróciły HTTP 401 |

Raport infrastruktury potwierdza testy sieciowe w badanym zakresie. W obecnym demo zespół sprawdził również rezerwację z kodem, konflikt o fotel i zachowanie kiosku po utracie oraz odzyskaniu połączenia z API. Próby na dwóch VM po migracji kiosku oraz odtwarzanie środowiska z kopii pozostają do wykonania.

## Przeniesienie kiosku na Edge

1. Uruchomić usługę kiosku na VM Edge i wskazać adres API Cloud w tunelu WireGuard.
2. Sprawdzić `/health`, odczyt repertuaru i rezerwację. Przerwać tunel i potwierdzić, że kiosk pokazuje ostatni repertuar oraz blokuje rezerwację, a strona nadal działa. Po przywróceniu tunelu powtórzyć rezerwację.
3. Dopuścić ruch Caddy → kiosk na Edge na TCP 5001 i przełączyć trasę kiosku. Potwierdzić odpowiedź 401 bez logowania i działanie po zalogowaniu.
4. Usunąć wyjątek Caddy → Cloud na porcie 5001, zatrzymać poprzedni proces kiosku i ponownie sprawdzić izolację. Przećwiczyć cofnięcie przełączenia.

[Plan M3](m3-plan-prac.md) · [Architektura docelowa](../m2/m2-architektura.md) · [Backlog](../m2/m2-backlog.md)
