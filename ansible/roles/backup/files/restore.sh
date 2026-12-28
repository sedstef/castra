#!/bin/sh
# Restores the latest backup onto an empty state volume (/state).
set -eu
marker=/state/.restore-in-progress

if [ ! -e "$marker" ]; then
  for db in authentik-postgres sonarqube-postgres; do
    [ ! -f "/state/$db/PG_VERSION" ] || { echo "$db already has data, not restoring"; exit 1; }
  done
fi

# exit code 10: the repository does not exist, i.e. there was never a backup
rc=0; snapshots=$(restic snapshots --host castra --json) || rc=$?
if [ "$rc" = 10 ] || { [ "$rc" = 0 ] && [ "$(echo "$snapshots" | jq length)" = 0 ]; }; then
  echo "no backup found, starting with an empty volume"
  exit 0
fi
[ "$rc" = 0 ] || exit "$rc"

# the marker lets an aborted restore be repeated instead of being mistaken
# for a volume with data
touch "$marker"
restic restore latest --host castra --target / --verify
rm "$marker"
echo "restore finished"
