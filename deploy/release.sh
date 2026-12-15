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
  prev_image="" prev_revision="" prev_release=""
  while IFS='=' read -r key val; do
    case "$key" in
      CINEMA_IMAGE) prev_image=$val ;;
      CINEMA_REVISION) prev_revision=$val ;;
      CINEMA_RELEASE) prev_release=$val ;;
    esac
  done < "$file"
  [[ $prev_image =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ ]]
  [[ $prev_revision =~ ^[0-9a-f]{40}$ ]]
  [[ $prev_release =~ ^[0-9]+-[0-9]+$ ]]
}

compose_file="compose.$role.yaml"
prev_compose_file="compose.$role.prev.yaml"
has_prev=false

if [[ -r .release.env && -r $compose_file ]]; then
  if read_release_env .release.env; then
    tmp_prev_env=$(mktemp .prev-env.XXXXXX)
    cp -- .release.env "$tmp_prev_env"
    mv -- "$tmp_prev_env" .release.prev.env

    tmp_prev_compose=$(mktemp .prev-compose.XXXXXX)
    cp -- "$compose_file" "$tmp_prev_compose"
    mv -- "$tmp_prev_compose" "$prev_compose_file"
    has_prev=true
  fi
fi

export CINEMA_IMAGE="$image" CINEMA_REVISION="$revision" CINEMA_RELEASE="$release"
temporary=$(mktemp .deploy.XXXXXX)
trap 'rm -f -- "$temporary"' EXIT
printf '%s\n' "$CINEMA_COMPOSE" > "$temporary"

if ! docker compose --env-file .env -f "$temporary" config --quiet; then
  audit_log deploy config_failed "$release" "$revision" "$image"
  exit 1
fi
if ! docker compose --env-file .env -f "$temporary" pull app; then
  audit_log deploy pull_failed "$release" "$revision" "$image"
  exit 1
fi
mv -- "$temporary" "$compose_file"

compose=(docker compose --env-file .env -f "$compose_file")
deploy_ok=true
running=""
if "${compose[@]}" up -d --wait --wait-timeout 120; then
  container=$("${compose[@]}" ps -q app || true)
  if [[ -n $container ]]; then
    running=$(docker inspect --format '{{.Config.Image}}' "$container" || true)
  fi
  if [[ $running != "$image" ]]; then
    deploy_ok=false
  fi
else
  deploy_ok=false
fi

if [[ $deploy_ok != true ]]; then
  audit_log deploy health_failed "$release" "$revision" "$image"
  if [[ $has_prev == true && -r .release.prev.env && -r $prev_compose_file ]]; then
    read_release_env .release.prev.env
    tmp_restore=$(mktemp .restore.XXXXXX)
    cp -- "$prev_compose_file" "$tmp_restore"
    mv -- "$tmp_restore" "$compose_file"
    export CINEMA_IMAGE="$prev_image" CINEMA_REVISION="$prev_revision" CINEMA_RELEASE="$prev_release"
    if "${compose[@]}" up -d --wait --wait-timeout 120; then
      restored_container=$("${compose[@]}" ps -q app || true)
      restored_running=""
      if [[ -n $restored_container ]]; then
        restored_running=$(docker inspect --format '{{.Config.Image}}' "$restored_container" || true)
      fi
      if [[ $restored_running == "$prev_image" ]]; then
        tmp_env=$(mktemp .release.XXXXXX)
        printf 'CINEMA_IMAGE=%s\nCINEMA_REVISION=%s\nCINEMA_RELEASE=%s\n' \
          "$prev_image" "$prev_revision" "$prev_release" > "$tmp_env"
        mv -- "$tmp_env" .release.env
        audit_log auto_rollback restored "$prev_release" "$prev_revision" "$prev_image"
        printf 'role=%s status=rolled_back failed_release=%s restored_release=%s image=%s\n' \
          "$role" "$release" "$prev_release" "$prev_image" >&2
        exit 1
      fi
    fi
    audit_log auto_rollback failed "$prev_release" "$prev_revision" "$prev_image"
    echo "Automatic rollback failed on role=$role" >&2
    exit 2
  fi
  echo "Deployment failed on role=$role and no previous release is available for rollback" >&2
  exit 1
fi

tmp_env=$(mktemp .release.XXXXXX)
printf 'CINEMA_IMAGE=%s\nCINEMA_REVISION=%s\nCINEMA_RELEASE=%s\n' "$image" "$revision" "$release" > "$tmp_env"
mv -- "$tmp_env" .release.env
audit_log deploy ok "$release" "$revision" "$running"
printf 'role=%s release=%s revision=%s image=%s health=ok\n' "$role" "$release" "$revision" "$running"
