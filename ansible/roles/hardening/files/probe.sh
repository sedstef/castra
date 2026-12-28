#!/bin/bash
# Runs in a pod like a build agent and tries to reach what an attacker in a
# build would go for. Arguments: open:<host>:<port> or blocked:<host>:<port>.
failed=0
check() {
  IFS=: read -r expected host port <<< "$1"
  # an unknown name would look like "blocked"
  getent ahosts "$host" > /dev/null || { echo "FAIL  $host does not resolve"; return 1; }
  actual=blocked
  for _ in 1 2; do
    if timeout 5 bash -c "exec 3<>/dev/tcp/$host/$port" 2> /dev/null; then actual=open; break; fi
  done
  result=ok
  [ "$actual" = "$expected" ] || result=FAIL
  printf '%-5s %-55s %s (expected: %s)\n' "$result" "$host:$port" "$actual" "$expected"
  [ "$result" = ok ]
}
# all at once: every blocked target only ends with a timeout
pids=()
for target in "$@"; do check "$target" & pids+=($!); done
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
if [ -e /var/run/secrets/kubernetes.io/serviceaccount/token ]; then
  echo "FAIL  Kubernetes API token mounted"; failed=1
else
  echo "ok    no Kubernetes API token"
fi
[ "$(id -u)" != 0 ] && echo "ok    not root (uid $(id -u))" || { echo "FAIL  root"; failed=1; }
exit $failed
