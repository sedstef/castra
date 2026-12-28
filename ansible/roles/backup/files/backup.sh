#!/bin/sh
# Encrypts the state volume (/state, read-only) into the restic repository.
# The services must be stopped: the databases are copied as plain files.
set -eu

for db in authentik-postgres sonarqube-postgres; do
  # an empty volume must never become the latest backup
  [ -f "/state/$db/PG_VERSION" ] || { echo "no database in $db, refusing to back up"; exit 1; }
  # removed by Postgres on a clean shutdown
  [ ! -e "/state/$db/postmaster.pid" ] || { echo "$db is still running or crashed, refusing to back up"; exit 1; }
done

# exit code 10: the repository does not exist yet
rc=0; restic cat config >/dev/null || rc=$?
case $rc in
  0) ;;
  10) restic init ;;
  *) exit "$rc" ;;
esac
# removes only stale locks, left by an aborted run
restic unlock

# left out: what the services create again by themselves (plugins come from
# the Jenkins image, search indexes from SonarQube's database)
restic backup /state --host castra \
  --exclude /state/lost+found \
  --exclude /state/jenkins-home/plugins \
  --exclude /state/jenkins-home/war \
  --exclude /state/jenkins-home/caches \
  --exclude '/state/sonarqube-data/es*' \
  --exclude '/state/sonarqube-data/data/es*' \
  --exclude /state/sonarqube-data/web \
  --exclude /state/sonarqube-data/logs \
  --exclude /state/sonarqube-data/temp
restic forget --host castra --keep-last "$KEEP_LAST" --prune
restic check
restic snapshots --host castra
