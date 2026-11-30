# M2 — model zagrożeń

Chronimy kod, poświadczenia CI, obraz i jego digest, dostępność repertuaru oraz wiarygodność logów. [Diagram](m2-architektura.md) pokazuje granice między GitHubem, Edge i Cloud. Ryzyko oceniamy przed wdrożeniem zabezpieczeń na podstawie prawdopodobieństwa i wpływu.

| Zagrożenie | Szansa / wpływ | Zabezpieczenie | Plan sprawdzenia |
| --- | --- | --- | --- |
| Krytyczna luka w zależności lub obrazie | Średnia / duży | SCA i skan obrazu. Krytyczny wynik albo błąd skanu zatrzymuje wydanie. | Wprowadzić syntetyczny raport krytyczny i przerwać próbny skan. Sprawdzić log CI oraz digest obu węzłów. |
| Nieufny kod z PR uzyskuje dostęp do tokenu wydania | Średnia / duży | Runner PR jest krótkotrwały i oddzielony od wdrożeń. Minimum uprawnień, sekrety poza Git, chroniona gałąź i zatwierdzenie środowiska. | Sprawdzić uprawnienia i zadania PR na koncie testowym oraz potwierdzić, że PR nie uruchamia publikacji. |
| Podmieniony tag kieruje wdrożenie na inny obraz | Niska / duży | Prywatny rejestr, role odczytu i zapisu, wdrożenia po digescie. Łączymy SBOM z digestem i archiwizujemy wynik skanu. | Porównać digest zapisany w wydaniu z digestem uruchomionym na dwóch węzłach. |
| Nowa wersja wyłącza repertuar | Średnia / duży | Test zdrowia, kolejność Cloud → Edge, zapis poprzedniego digestu i rollback. | Wdrożyć wersję testową ze zwracającym błąd `/health`. Potwierdzić powrót obu węzłów i ślad audytu. |
| Osoba spoza zespołu odczytuje panel lub wysyła fałszywe metryki | Średnia / średni | HTTPS, tożsamości źródeł, odrębna sieć administracyjna, walidacja danych. | Wysłać żądanie bez uwierzytelnienia i sprawdzić odmowę oraz wpis w logu. |
| Edge traci dostęp do Cloud | Średnia / średni | Edge ma dane w obrazie oraz ostatnią działającą wersję lokalnie. Kolektor wykrywa zanik danych z Edge. | Odłączyć sieć Cloud w symulacji i sprawdzić widok Edge oraz alert o braku metryk. |

**Scenariusz bezpieczeństwa do demo:** potok otrzymuje kontrolowany wynik skanu z krytycznym znaleziskiem. Bramkę widać w logu CI, publikacja i wdrożenie są pominięte, a oba węzły nadal pokazują wcześniejszy digest. Test rollbacku robimy osobno na wersji, która przechodzi skany, lecz zwraca błąd na `/health`.
