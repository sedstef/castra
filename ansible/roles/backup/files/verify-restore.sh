#!/bin/sh
# Restores the latest backup into a scratch directory and checks the files;
# the databases are checked afterwards by verify-db.sh.
set -eu
restic snapshots --host castra --latest 1
restic restore latest --host castra --target /restore --verify
cd /restore/state
[ -s jenkins-home/config.xml ] || { echo "Jenkins config missing"; exit 1; }
[ -s jenkins-home/secrets/master.key ] || { echo "Jenkins master key missing"; exit 1; }
ls tls/*.json >/dev/null || { echo "TLS certificates missing"; exit 1; }
echo "Jenkins jobs: $(ls jenkins-home/jobs | wc -l), TLS secrets: $(ls tls/*.json | wc -l)"
