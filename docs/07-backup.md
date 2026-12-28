# Backup and Restore

<!-- NOTES ONLY - write out later -->

## Concept

- the `ims-ci-state` Volume holds the live state and survives teardowns -> backup is only for losing the Volume
- backup before every teardown (`delete_site.yml`) or by hand (`backup.yml`)
- restore as part of `site.yml`, still one command: empty Volume -> latest backup is restored
- role `backup`, everything runs as Kubernetes Jobs in the namespace `backup`

## Tools

- restic: client-side encryption (AES-256), deduplication (only changes are uploaded), snapshots, integrity check
- rclone: restic's transport to Nextcloud over WebDAV (restic has no own WebDAV backend)
- official images pinned by digest, no own image: init container copies the rclone binary next to restic
- alternatives: `tar` + `age`/`gpg` + upload -> no deduplication, no retention, no check; Velero -> needs object storage, too big here

## Consistency

- services are stopped (scaled to 0) during the backup: Jenkins, SonarQube, authentik, then both Postgres
  - all data belongs to one point in time, plain file copy is enough, one mechanism for all services
  - alternative `pg_dump` without downtime: Jenkins files and databases not from the same moment, restore needs a running Postgres
  - downtime doesn't matter: the teardown follows anyway
- script refuses if a database is still running (`postmaster.pid`) or the Volume is empty (empty backup would become the latest)
- backup failed -> services are started again, teardown stops before anything is deleted
- left out: Jenkins plugins (from the image), Elasticsearch indexes, logs, temp -> created again

## Restore

- only if neither database directory has data; script checks again itself
- marker file `.restore-in-progress`: an aborted restore is repeated, not mistaken for existing data
- first service step in `site.yml`, before the TLS certificates are read from the Volume
- no backup in the repository (very first setup) -> starts empty; Nextcloud not reachable -> `site.yml` fails instead of silently starting empty

## Security

- encryption key `backup_restic_password` in the vault -> losing the vault password = losing the backups
- Nextcloud app password: revocable on its own, but gives access to all files of the account -> own Nextcloud user recommended
- first plan was Google Drive (see project description), dropped
  - rclone's shared OAuth client is being retired during 2026, login already fails (`403: rate_limit_exceeded`)
  - own OAuth client: Google Cloud project, consent screen, published app -> too much manual setup for a runbook
- credentials are in the cluster only while a job runs (Secret deleted afterwards)
- jobs need root (files of several users), but only single capabilities
  - backup: `DAC_READ_SEARCH`, Volume mounted read-only
  - restore: `CHOWN`, `DAC_OVERRIDE`, `FOWNER`, `FSETID`
- whoever has the app password can delete the backups, but not read them

## Verification

- `verify_backup.yml`: restores into a scratch directory on `controlplane`, checksums compared by restic
  - Postgres started from both restored directories, complete `pg_dump`, number of users > 0
  - Jenkins config, Jenkins master key and TLS secrets present
- jobs tested locally with podman against a Nextcloud 35 container: backup, second backup, verify, restore
  - restored files identical in content, owner, mode
  - refused: restore over data, backup of a running database, backup of an empty Volume, wrong password (is not mistaken for "no backup yet")
- first backup on the cluster (2026-12-28): 682 MiB, 380 MiB stored after compression, 1:26 min
  - verified with `verify_backup.yml`: 5814 files, both databases readable (authentik 4 users, SonarQube 3)
- TODO: restore drill onto a new Volume

## Open Points

- no scheduled backups: a cluster running for days is only backed up at teardown or by hand
