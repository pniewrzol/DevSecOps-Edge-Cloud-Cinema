#!/usr/bin/env bash
set -euo pipefail
if ! declare -F release_state >/dev/null; then
  source "$(dirname -- "${BASH_SOURCE[0]}")/release-state.sh"
fi

release_state "$1"
shift
case "${1:-previous}" in
  current)
    if [[ ! -e .release.env ]]; then
      containers=$(node_app -aq)
      [[ -z $containers ]] || { echo "Application exists without release metadata on $role." >&2; exit 1; }
      echo none
      exit 0
    fi
    record_current
    printf '%s %s %s\n' "$saved_image" "$saved_revision" "$saved_release"
    ;;
  online)
    [[ $role == edge ]]
    container=$(node_app -q)
    [[ -n $container ]]
    if docker exec "$container" python -c       'import json, urllib.request; data = json.load(urllib.request.urlopen("http://127.0.0.1:5000/api/repertoire", timeout=5)); raise SystemExit(data.get("online") is not True)'; then
      echo "Edge kiosk confirmed online."
    else
      echo "Edge kiosk could not read the Cloud repertoire." >&2
      exit 1
    fi
    ;;
  inspect-previous)
    read_release .release.prev.env
    release_record "$saved_image" "$saved_revision" "$saved_release"
    printf '%s %s %s\n' "$saved_image" "$saved_revision" "$saved_release"
    ;;
  remember)
    shift
    remember_release "$@"
    ;;
  record-event)
    shift
    [[ $# == 4 ]]
    record_monitoring_event "$@"
    ;;
  restore)
    shift
    restore_record coordinated_rollback "$@"
    ;;
  previous)
    read_release .release.prev.env
    # The first coordinated release seeds the known-good state of existing deployments.
    restore_record manual_rollback "$saved_image" "$saved_revision" "$saved_release"
    printf 'role=%s release=%s revision=%s image=%s status=rolled_back\n' \
      "$role" "$CINEMA_RELEASE" "$CINEMA_REVISION" "$CINEMA_IMAGE"
    ;;
  *) echo "Unknown rollback operation" >&2; exit 1 ;;
esac
