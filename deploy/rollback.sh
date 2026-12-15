#!/usr/bin/env bash
set -euo pipefail

role=$1
target_image=${2:-}
target_revision=${3:-}
target_release=${4:-}

case "$role" in
  cloud|edge) ;;
  *) echo "Invalid rollback target" >&2; exit 1 ;;
esac

umask 077
state_dir=${CINEMA_STATE_DIR:-/opt/cinema}
cd "$state_dir"
test -r .env
exec 9>.deploy.lock
flock -w 120 9

audit_log() {
  local action=$1 status=$2 rel=$3 rev=$4 img=$5
  local ts
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  printf '%s action=%s role=%s status=%s release=%s revision=%s image=%s\n' \
    "$ts" "$action" "$role" "$status" "$rel" "$rev" "$img" >> .deploy-history.log
}

read_release_env() {
  local file=$1 key val
  parsed_image="" parsed_revision="" parsed_release=""
  while IFS='=' read -r key val; do
    case "$key" in
      CINEMA_IMAGE) parsed_image=$val ;;
      CINEMA_REVISION) parsed_revision=$val ;;
      CINEMA_RELEASE) parsed_release=$val ;;
    esac
  done < "$file"
  [[ $parsed_image =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]]
  [[ $parsed_revision =~ ^[0-9a-f]{40}$ ]]
  [[ $parsed_release =~ ^[0-9]+-[0-9]+$ ]]
}

compose_file="compose.$role.yaml"
prev_compose_file="compose.$role.prev.yaml"

if [[ -z $target_image ]]; then
  test -r .release.prev.env
  read_release_env .release.prev.env
  target_image=$parsed_image
  target_revision=$parsed_revision
  target_release=$parsed_release
else
  [[ $target_image =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]]
  [[ $target_revision =~ ^[0-9a-f]{40}$ ]]
  [[ $target_release =~ ^[0-9]+-[0-9]+$ ]]
fi

if [[ -r $prev_compose_file ]]; then
  source_compose=$prev_compose_file
elif [[ -r $compose_file ]]; then
  source_compose=$compose_file
else
  echo "No compose file found for rollback on role=$role" >&2
  exit 1
fi

export CINEMA_IMAGE="$target_image" CINEMA_REVISION="$target_revision" CINEMA_RELEASE="$target_release"
tmp_compose=$(mktemp .rollback.XXXXXX)
trap 'rm -f -- "$tmp_compose"' EXIT
cp -- "$source_compose" "$tmp_compose"
docker compose --env-file .env -f "$tmp_compose" config --quiet
docker compose --env-file .env -f "$tmp_compose" pull app
mv -- "$tmp_compose" "$compose_file"

compose=(docker compose --env-file .env -f "$compose_file")
if ! "${compose[@]}" up -d --wait --wait-timeout 120; then
  audit_log manual_rollback failed "$target_release" "$target_revision" "$target_image"
  exit 1
fi

container=$("${compose[@]}" ps -q app || true)
running=""
if [[ -n $container ]]; then
  running=$(docker inspect --format '{{.Config.Image}}' "$container" || true)
fi
if [[ $running != "$target_image" ]]; then
  audit_log manual_rollback digest_mismatch "$target_release" "$target_revision" "$target_image"
  exit 1
fi

tmp_env=$(mktemp .release.XXXXXX)
printf 'CINEMA_IMAGE=%s\nCINEMA_REVISION=%s\nCINEMA_RELEASE=%s\n' \
  "$target_image" "$target_revision" "$target_release" > "$tmp_env"
mv -- "$tmp_env" .release.env

audit_log manual_rollback restored "$target_release" "$target_revision" "$running"
printf 'role=%s release=%s revision=%s image=%s status=rolled_back\n' \
  "$role" "$target_release" "$target_revision" "$running"
