#!/usr/bin/env bash
# Shared by the node scripts. Actions sends these functions and the script over SSH.

release_state() {
  role=$1
  case "$role" in cloud|edge) ;; *) echo "Invalid role" >&2; return 1 ;; esac
  umask 077
  cd "${CINEMA_STATE_DIR:-/opt/cinema}"
  test -r .env
  exec 9>.deploy.lock
  flock -w 120 9
  compose_file="compose.$role.yaml"
}

valid_release() {
  [[ $1 =~ ^ghcr\.io/[a-z0-9._/-]+@sha256:[0-9a-f]{64}$ &&
     $2 =~ ^[0-9a-f]{40}$ && $3 =~ ^[0-9]+-[0-9]+$ ]]
}

read_release() {
  local key value
  saved_image= saved_revision= saved_release=
  while IFS='=' read -r key value; do
    case "$key" in
      CINEMA_IMAGE) saved_image=$value ;;
      CINEMA_REVISION) saved_revision=$value ;;
      CINEMA_RELEASE) saved_release=$value ;;
    esac
  done < "$1"
  valid_release "$saved_image" "$saved_revision" "$saved_release"
}

release_env() {
  export CINEMA_IMAGE="$1" CINEMA_REVISION="$2" CINEMA_RELEASE="$3"
}

write_current() {
  local temporary
  temporary=$(mktemp .release.XXXXXX)
  printf 'CINEMA_IMAGE=%s\nCINEMA_REVISION=%s\nCINEMA_RELEASE=%s\n' \
    "$CINEMA_IMAGE" "$CINEMA_REVISION" "$CINEMA_RELEASE" > "$temporary"
  mv -- "$temporary" .release.env
}

audit_log() {
  printf '%s action=%s role=%s status=%s release=%s revision=%s image=%s\n' \
    "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$1" "$role" "$2" "$CINEMA_RELEASE" \
    "$CINEMA_REVISION" "$CINEMA_IMAGE" >> .deploy-history.log
}

record_monitoring_event() {
  local event=$1 release=$2 run=$3 attempt=$4
  case "$event" in deploy_started|rollback_completed) ;; *) return 1 ;; esac
  [[ $role == cloud && $release =~ ^[0-9]+-[0-9]+$ && $run =~ ^[0-9]+$ && $attempt =~ ^[0-9]+$ ]] ||
    return 1
  local directory=.monitoring-events
  mkdir -p -m 0755 "$directory" &&
    touch "$directory/events" &&
    chmod 0644 "$directory/events" &&
    printf '%s %s %s %s %s\n' "$(date -u +%s)" "$event" "$release" "$run" "$attempt" >> "$directory/events"
}

node_app() {
  docker ps "$1" --filter "label=com.docker.compose.project=cinema-$role" \
    --filter label=com.docker.compose.service=app
}

live_matches() {
  local container live
  container=$(node_app -q) && [[ -n $container ]] || return 1
  live=$(docker inspect --format '{{.State.Health.Status}} {{.Config.Image}} {{index .Config.Labels "org.opencontainers.image.revision"}} {{index .Config.Labels "project.cinema.release"}}' "$container") ||
    return 1
  [[ $live == "healthy $1 $2 $3" ]]
}

record_current() {
  read_release .release.env || return 1
  live_matches "$saved_image" "$saved_revision" "$saved_release" || return 1
  local record=".releases/$saved_release" stage
  if [[ ! -d $record ]]; then
    mkdir -p .releases || return 1
    stage=$(mktemp -d .releases/.save.XXXXXX) || return 1
    if ! cp -- .release.env "$stage/release.env" ||
      ! cp -- "$compose_file" "$stage/compose.yaml" || ! mv -T -- "$stage" "$record"; then
      rm -f -- "$stage/release.env" "$stage/compose.yaml"
      rmdir -- "$stage"
      return 1
    fi
  fi
}

release_record() {
  valid_release "$@" || return 1
  record=".releases/$3"
  [[ -r $record/compose.yaml && -r $record/release.env ]] || return 1
  read_release "$record/release.env" &&
    [[ "$saved_image $saved_revision $saved_release" == "$1 $2 $3" ]]
}

remember_release() {
  release_record "$@"
  local temp_env temp_compose
  temp_env=$(mktemp .prev-env.XXXXXX)
  temp_compose=$(mktemp .prev-compose.XXXXXX)
  cp -- "$record/release.env" "$temp_env"
  cp -- "$record/compose.yaml" "$temp_compose"
  mv -- "$temp_env" .release.prev.env
  mv -- "$temp_compose" "compose.$role.prev.yaml"
}

apply_compose() {
  local temporary=$1 wait_timeout=$2
  docker compose --env-file .env -f "$temporary" config --quiet &&
    docker compose --env-file .env -f "$temporary" pull app &&
    mv -- "$temporary" "$compose_file" &&
    docker compose --env-file .env -f "$compose_file" up -d --wait --wait-timeout "$wait_timeout" &&
    live_matches "$CINEMA_IMAGE" "$CINEMA_REVISION" "$CINEMA_RELEASE"
}

restore_record() {
  local action=$1
  shift
  release_record "$@" || { echo "No matching saved release for $role" >&2; return 1; }
  release_env "$@"
  export CINEMA_TEST_EDGE_HEALTH_FAILURE=0
  local temporary
  if live_matches "$@" && read_release .release.env &&
    [[ "$saved_image $saved_revision $saved_release" == "$1 $2 $3" ]] &&
    cmp -s -- "$record/compose.yaml" "$compose_file"; then
    audit_log "$action" already_healthy
    return 0
  fi
  temporary=$(mktemp .restore.XXXXXX) || return 1
  if ! cp -- "$record/compose.yaml" "$temporary" || ! apply_compose "$temporary" 120; then
    rm -f -- "$temporary"
    audit_log "$action" failed
    return 1
  fi
  write_current && audit_log "$action" restored
}
