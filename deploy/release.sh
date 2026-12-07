#!/usr/bin/env bash
set -euo pipefail

role=$1
image=$2
revision=$3
release=$4

case "$role" in
  cloud|edge) ;;
  *) echo "Invalid deployment target" >&2; exit 1 ;;
esac
[[ $image =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]]
[[ $revision =~ ^[0-9a-f]{40}$ ]]
[[ $release =~ ^[0-9]+-[0-9]+$ ]]

umask 077
cd /opt/cinema
test -r .env
exec 9>.deploy.lock
flock -w 120 9

export CINEMA_IMAGE="$image" CINEMA_REVISION="$revision" CINEMA_RELEASE="$release"
compose_file="compose.$role.yaml"
temporary=$(mktemp .deploy.XXXXXX)
trap 'rm -f -- "$temporary"' EXIT
printf '%s\n' "$CINEMA_COMPOSE" > "$temporary"
docker compose --env-file .env -f "$temporary" config --quiet
docker compose --env-file .env -f "$temporary" pull app
mv -- "$temporary" "$compose_file"

compose=(docker compose --env-file .env -f "$compose_file")
"${compose[@]}" up -d --wait --wait-timeout 120
container=$("${compose[@]}" ps -q app)
running=$(docker inspect --format '{{.Config.Image}}' "$container")
[[ $running == "$image" ]]

temporary=$(mktemp .deploy.XXXXXX)
printf 'CINEMA_IMAGE=%s\nCINEMA_REVISION=%s\nCINEMA_RELEASE=%s\n' "$image" "$revision" "$release" > "$temporary"
mv -- "$temporary" .release.env
printf 'role=%s release=%s revision=%s image=%s health=ok\n' "$role" "$release" "$revision" "$running"
