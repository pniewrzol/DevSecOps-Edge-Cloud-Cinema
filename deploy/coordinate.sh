#!/usr/bin/env bash
# Runs on the trusted deployment runner from the repository root.
set -euo pipefail

mode=$1
case "$mode" in deploy|rollback) ;; *) exit 2 ;; esac
source deploy/release-state.sh

current_main=$(git ls-remote origin refs/heads/main | cut -f1)
[[ $current_main == "$GITHUB_SHA" ]] || { echo "Operation requires the current commit on main." >&2; exit 1; }
for target in "$CLOUD_TARGET" "$EDGE_TARGET"; do
  [[ $target =~ ^[a-z_][a-z0-9_-]*@[a-zA-Z0-9][a-zA-Z0-9.-]*$ ]]
done
[[ -n $DEPLOY_KEY && -n $KNOWN_HOSTS ]]
umask 077
ssh_dir=$(mktemp -d)
trap 'rm -f -- "$ssh_dir/key" "$ssh_dir/known_hosts"; rmdir -- "$ssh_dir"' EXIT
printf '%s\n' "$DEPLOY_KEY" > "$ssh_dir/key"
printf '%s\n' "$KNOWN_HOSTS" > "$ssh_dir/known_hosts"

ssh_node() {
  local node=$1 target=$CLOUD_TARGET
  shift
  if [[ $node == edge ]]; then target=$EDGE_TARGET; fi
  ssh -T -i "$ssh_dir/key" -o BatchMode=yes -o IdentitiesOnly=yes \
    -o ConnectTimeout=15 -o StrictHostKeyChecking=yes \
    -o "UserKnownHostsFile=$ssh_dir/known_hosts" "$target" bash -s -- "$node" "$@"
}

node_state() {
  {
    cat deploy/release-state.sh
    cat deploy/rollback.sh
  } | ssh_node "$@"
}

monitoring_event() {
  if ! node_state cloud record-event "$1" "$2" "$GITHUB_RUN_ID" "$GITHUB_RUN_ATTEMPT"; then
    echo "::warning::Could not record monitoring event $1 for release $2."
  fi
}

deploy_node() {
  local node=$1 fail_health=0
  if [[ $node == edge && ${SIMULATE_EDGE_HEALTH_FAILURE:-false} == true ]]; then
    fail_health=1
  fi
  {
    printf 'export CINEMA_COORDINATED=true CINEMA_TEST_EDGE_HEALTH_FAILURE=%s\n' "$fail_health"
    printf '%s\n' "CINEMA_COMPOSE=\$(cat <<'CINEMA_COMPOSE_EOF'"
    cat "deploy/compose.$node.yaml"
    printf '%s\n' 'CINEMA_COMPOSE_EOF' ')'
    cat deploy/release-state.sh
    cat deploy/release.sh
  } | ssh_node "$node" "${requested[@]}"
}

verify_pair() {
  local expected="$*" cloud edge
  cloud=$(node_state cloud current) && edge=$(node_state edge current) &&
    [[ $cloud == "$expected" && $edge == "$expected" ]] && node_state edge online
}

restore_pair() {
  # Attempt both nodes even when one connection or restore fails.
  local failed=0
  node_state cloud restore "$@" || failed=1
  node_state edge restore "$@" || failed=1
  if (( failed )) || ! verify_pair "$@"; then
    printf 'Rollback incomplete. Expected healthy Cloud and Edge on `%s` (release `%s`).\n' \
      "$1" "$3" >> "$GITHUB_STEP_SUMMARY"
    return 1
  fi
  printf 'Cloud and Edge verified healthy on `%s` (release `%s`). Edge kiosk online.\n' \
    "$1" "$3" >> "$GITHUB_STEP_SUMMARY"
}

current_cloud=$(node_state cloud current)
current_edge=$(node_state edge current)
if [[ $current_cloud != "$current_edge" ]]; then
  echo "Cloud and Edge have different current releases. Reconcile them before changing either node." >&2
  exit 1
fi
read -r -a current <<< "$current_cloud"

if [[ $mode == rollback ]]; then
  [[ ${#current[@]} == 3 ]]
  valid_release "${current[@]}"
  previous_cloud=$(node_state cloud inspect-previous)
  previous_edge=$(node_state edge inspect-previous)
  if [[ $previous_cloud != "$previous_edge" ]]; then
    echo "The nodes have different previous releases. No rollback was started." >&2
    exit 1
  fi
  read -r -a requested <<< "$previous_cloud"
  [[ ${#requested[@]} == 3 ]]
  valid_release "${requested[@]}"
  if restore_pair "${requested[@]}"; then
    monitoring_event rollback_completed "${requested[2]}"
    exit 0
  fi
  printf 'Requested rollback failed. Restoring the starting release on both nodes.\n' >> "$GITHUB_STEP_SUMMARY"
  restore_pair "${current[@]}" || exit 2
  exit 1
fi

requested=("$CINEMA_IMAGE" "$GITHUB_SHA" "$GITHUB_RUN_ID-$GITHUB_RUN_ATTEMPT")
valid_release "${requested[@]}"
if [[ $current_cloud == none && ${SIMULATE_EDGE_HEALTH_FAILURE:-false} == true ]]; then
  echo "The test needs a healthy starting release on both nodes." >&2
  exit 1
fi
deploy_status=0
monitoring_event deploy_started "${requested[2]}"
if deploy_node cloud; then
  deploy_node edge || deploy_status=$?
else
  deploy_status=1
fi
if (( deploy_status == 0 )) && verify_pair "${requested[@]}"; then
  if [[ $current_cloud != none ]]; then
    # Update the shared previous release only after both nodes are verified.
    node_state cloud remember "${current[@]}"
    node_state edge remember "${current[@]}"
  fi
  printf 'Cloud and Edge verified healthy on `%s` (release `%s`). Edge kiosk online.\n' \
    "${requested[0]}" "${requested[2]}" >> "$GITHUB_STEP_SUMMARY"
  exit 0
fi

if [[ $current_cloud == none ]]; then
  printf 'First deployment failed. No previous release is available.\n' >> "$GITHUB_STEP_SUMMARY"
  exit 1
fi
printf 'Deployment failed for `%s`. Checking recovery of both nodes.\n' \
  "${requested[0]}" >> "$GITHUB_STEP_SUMMARY"
restore_pair "${current[@]}" || exit 2
monitoring_event rollback_completed "${current[2]}"
if (( deploy_status == 10 )) && [[ ${SIMULATE_EDGE_HEALTH_FAILURE:-false} == true ]]; then
  printf 'edge_failure_recovered=true\n' >> "$GITHUB_OUTPUT"
fi
exit 1
