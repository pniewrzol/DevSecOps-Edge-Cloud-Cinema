#!/usr/bin/env bash
# Tworzy plik z tokenem Bearer dla Prometheusa z minimalnymi uprawnieniami (UID 65534 / chmod 0400).
# Uruchamiaj wyłącznie na VM Cloud poza kontrolą wersji.
set -euo pipefail

token_file="${1:-monitoring/secrets/metrics_token}"
token_value="${METRICS_TOKEN:-}"

if [[ -z $token_value ]]; then
  echo "Ustaw zmienną środowiskową METRICS_TOKEN (ten sam token co na Cloud i Edge)." >&2
  exit 1
fi

umask 077
mkdir -p "$(dirname "$token_file")"
tmp_file=$(mktemp "${token_file}.XXXXXX")
trap 'rm -f -- "$tmp_file"' EXIT
printf '%s' "$token_value" > "$tmp_file"
chmod 0400 "$tmp_file"
if [[ $(id -u) -eq 0 ]]; then
  chown 65534:65534 "$tmp_file"
fi
mv -- "$tmp_file" "$token_file"
echo "Zapisano plik sekretu Prometheusa: $token_file (uprawnienia 0400)."
