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

Próba M2 nadal używa danych syntetycznych. W M3 GitHub Actions uruchamia już Trivy na zależnościach i obrazie. Potok korzysta bezpośrednio z kodu wyjścia Trivy. Błąd skanowania albo krytyczne znalezisko zatrzymuje zadanie weryfikacji. Skrypt z `poc/` pozostaje przykładem z M2. Udany przebieg wygenerował SBOM i opublikował obraz. Kontrolowana próba zatrzymała `verify` w kroku Trivy. Publikacja i wdrożenie zostały pominięte. [Próba blokady #6](https://github.com/pniewrzol/DevSecOps-Edge-Cloud-Cinema/actions/runs/47924472268)
