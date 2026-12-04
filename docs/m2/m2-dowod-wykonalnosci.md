# M2 — dowód wykonalności bramki wydania

Sprawdziliśmy, czy wynik skanu może być warunkiem następnego kroku. Skrypt [m2-bramka-wydania.py](../../poc/m2-bramka-wydania.py) czyta syntetyczny JSON i zwraca kod 0, gdy wydanie może iść dalej, lub 1, gdy potok ma się zatrzymać. Wymaga tylko Pythona 3. Pole `status` opisuje ukończenie skanu, a `poziomy` zawiera poziomy znalezisk.

Uruchom z głównego katalogu repozytorium w Bashu.

```bash
printf '%s\n' '{"status":"ok","poziomy":["LOW"]}' | python3 poc/m2-bramka-wydania.py
echo "$?"
printf '%s\n' '{"status":"ok","poziomy":["CRITICAL"]}' | python3 poc/m2-bramka-wydania.py
echo "$?"
printf '%s\n' '{"status":"error"}' | python3 poc/m2-bramka-wydania.py
echo "$?"
```

## Wynik próby lokalnej

| Wejście | Kod | Wynik |
| --- | --- | --- |
| Udany skan, znalezisko LOW | 0 | Dopuszczenie wydania |
| Udany skan, znalezisko CRITICAL | 1 | Blokada przez krytyczne znalezisko |
| Błąd skanera | 1 | Blokada przez nieudany skan |
| Brak listy wyników | 1 | Blokada przez niepoprawną listę |
| Uszkodzony JSON | 1 | Blokada przez błąd odczytu |

Próba używa danych syntetycznych. Integracja z Trivy jest zaplanowana na M3. Skrypt przyjmuje przykładowy format testowy, a potok ma podejmować decyzję na podstawie rzeczywistego wyniku skanera. Wtedy CI sprawdzi kod procesu skanera i raport dla konkretnego obrazu, a test integracyjny potwierdzi, że po błędzie pominięto publikację i wdrożenie.
