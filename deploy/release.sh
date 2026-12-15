#!/usr/bin/env bash
set -euo pipefail
if ! declare -F release_state >/dev/null; then
  source "$(dirname -- "${BASH_SOURCE[0]}")/release-state.sh"
fi

release_state "$1"
shift
valid_release "$@" || { echo "Expected a pinned image, revision and release ID." >&2; exit 1; }
requested=("$@")
previous=()
if [[ -r .release.env ]]; then
  record_current || { echo "Cannot confirm current healthy release on $role." >&2; exit 1; }
  previous=("$saved_image" "$saved_revision" "$saved_release")
fi

release_env "${requested[@]}"
temporary=$(mktemp .deploy.XXXXXX)
trap 'rm -f -- "$temporary"' EXIT
printf '%s\n' "$CINEMA_COMPOSE" > "$temporary"

wait_timeout=120
if [[ ${CINEMA_TEST_EDGE_HEALTH_FAILURE:-0} == 1 ]]; then
  [[ $role == edge ]] || exit 1
  wait_timeout=20
fi

if ! apply_compose "$temporary" "$wait_timeout"; then
  audit_log deploy failed
  failure_code=1
  if [[ ${CINEMA_TEST_EDGE_HEALTH_FAILURE:-0} == 1 ]]; then
    # Distinguish the demo health failure from errors before the candidate container started.
    container=$(node_app -q || true)
    observed=""
    if [[ -n $container ]]; then
      observed=$(docker inspect --format '{{.State.Health.Status}} {{.Config.Image}} {{index .Config.Labels "project.cinema.release"}}' "$container" || true)
    fi
    if [[ $observed == "starting $CINEMA_IMAGE $CINEMA_RELEASE" ||
          $observed == "unhealthy $CINEMA_IMAGE $CINEMA_RELEASE" ]]; then
      audit_log deploy simulated_edge_health_failure
      failure_code=10
    fi
  fi
  if (( ${#previous[@]} > 0 )); then
    if restore_record auto_rollback "${previous[@]}"; then
      printf 'role=%s status=rolled_back restored_release=%s image=%s\n' \
        "$role" "$CINEMA_RELEASE" "$CINEMA_IMAGE" >&2
      exit "$failure_code"
    fi
    echo "Automatic rollback failed on role=$role" >&2
  else
    echo "No healthy release available for rollback on role=$role" >&2
  fi
  exit 2
fi

write_current
record_current
if [[ ${CINEMA_COORDINATED:-false} != true ]] && (( ${#previous[@]} > 0 )); then
  remember_release "${previous[@]}"
fi
audit_log deploy ok
printf 'role=%s release=%s revision=%s image=%s health=ok\n' \
  "$role" "$CINEMA_RELEASE" "$CINEMA_REVISION" "$CINEMA_IMAGE"
