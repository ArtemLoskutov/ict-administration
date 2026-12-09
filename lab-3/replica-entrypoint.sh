#!/usr/bin/env bash
set -Eeuo pipefail

: "${PGDATA:=/var/lib/postgresql/data}"
: "${PRIMARY_HOST:=primary}"
: "${PRIMARY_PORT:=5432}"
: "${REPLICATION_USER:=replicator}"
: "${REPLICATION_PASSWORD:?REPLICATION_PASSWORD must be set}"

TEMP_PASSFILE="/var/lib/postgresql/.pgpass"
DATA_PASSFILE="${PGDATA}/.pgpass"

escape_pgpass_field() {
  local value="$1"
  value="${value//\\/\\\\}"
  value="${value//:/\\:}"
  printf '%s' "$value"
}

write_pgpass() {
  local path="$1"

  install -o postgres -g postgres -m 0600 /dev/null "$path"
  printf '%s:%s:replication:%s:%s\n' \
    "$(escape_pgpass_field "$PRIMARY_HOST")" \
    "$(escape_pgpass_field "$PRIMARY_PORT")" \
    "$(escape_pgpass_field "$REPLICATION_USER")" \
    "$(escape_pgpass_field "$REPLICATION_PASSWORD")" \
    > "$path"
  chown postgres:postgres "$path"
  chmod 0600 "$path"
}

if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "Replica data directory is empty. Waiting for primary ${PRIMARY_HOST}:${PRIMARY_PORT}..."
  until pg_isready -h "$PRIMARY_HOST" -p "$PRIMARY_PORT"; do
    sleep 2
  done

  mkdir -p "$PGDATA"
  chown postgres:postgres "$PGDATA"

  write_pgpass "$TEMP_PASSFILE"

  gosu postgres env PGPASSFILE="$TEMP_PASSFILE" \
    pg_basebackup \
      --host="$PRIMARY_HOST" \
      --port="$PRIMARY_PORT" \
      --username="$REPLICATION_USER" \
      --pgdata="$PGDATA" \
      --format=plain \
      --wal-method=stream \
      --progress \
      --write-recovery-conf

  echo "Base backup completed. Replica will start in standby mode."
fi

write_pgpass "$DATA_PASSFILE"
export PGPASSFILE="$DATA_PASSFILE"

rm -f "$TEMP_PASSFILE"

if [ -f "$PGDATA/postgresql.auto.conf" ]; then
    sed -i "s|/var/lib/postgresql/\.pgpass|${PGDATA}/.pgpass|g" \
        "$PGDATA/postgresql.auto.conf"
fi

exec /usr/local/bin/docker-entrypoint.sh "$@"
