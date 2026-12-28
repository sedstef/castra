#!/bin/sh
# Starts Postgres on a restored data directory, dumps it completely (reads
# every row) and checks that it holds users. Arguments: <database> <user table>
set -eu
export PGDATA="/restore/state/$1-postgres" PGHOST=/tmp PGUSER="$1" PGDATABASE="$1"
pg_ctl -w -t 120 -l /tmp/postgres.log -o "-c listen_addresses='' -k /tmp" start \
  || { cat /tmp/postgres.log; exit 1; }
pg_dump > /dev/null
users=$(psql -At -v ON_ERROR_STOP=1 -c "select count(*) from $2")
pg_ctl -w stop
echo "$1: dump ok, $users users"
[ "$users" -gt 0 ]
