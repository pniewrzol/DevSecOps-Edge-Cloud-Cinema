"""Sprawdza decyzję o wydaniu na podstawie syntetycznego raportu skanu."""

import json
import sys


def ocena(raport):
    if not isinstance(raport, dict):
        return "STOP: raport musi być obiektem JSON"
    if raport.get("status") != "ok":
        return "STOP: skan nie zakończył się poprawnie"

    wyniki = raport.get("poziomy")
    dozwolone = {"UNKNOWN", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
    if not isinstance(wyniki, list) or any(
        not isinstance(poziom, str) or poziom not in dozwolone for poziom in wyniki
    ):
        return "STOP: niepoprawna lista wyników"
    if "CRITICAL" in wyniki:
        return "STOP: wykryto krytyczne znalezisko"
    return None


def main():
    try:
        raport = json.load(sys.stdin)
    except (ValueError, UnicodeError):
        print("STOP: nie można odczytać raportu JSON")
        return 1

    powod = ocena(raport)
    if powod:
        print(powod)
        return 1
    print("OK: bramka dopuszcza wydanie")
    return 0


if __name__ == "__main__":
    sys.exit(main())
