#!/usr/bin/env bash
set -Eeuo pipefail

: "${PGDATA:=/var/lib/postgresql/data}"
: "${PRIMARY_HOST:=primary}"
: "${PRIMARY_PORT:=5432}"
: "${REPLICATION_USER:=replicator}"
: "${REPLICATION_PASSWORD:?REPLICATION_PASSWORD must be set}"

# Первый запуск: ждём Primary и получаем его базовую копию.
if [ ! -s "$PGDATA/PG_VERSION" ]; then
  echo "Replica data directory is empty. Waiting for primary ${PRIMARY_HOST}:${PRIMARY_PORT}..."
  until pg_isready -h "$PRIMARY_HOST" -p "$PRIMARY_PORT"; do
    sleep 2
  done

  mkdir -p "$PGDATA"
  chown postgres:postgres "$PGDATA"

  # pg_basebackup -R создаёт standby.signal и primary_conninfo.
  # Пароль сначала временно кладём в .pgpass, чтобы он не попал в conninfo.
  install -o postgres -g postgres -m 0600 /dev/null /var/lib/postgresql/.pgpass
  printf '%s:%s:replication:%s:%s\n' \
    "$PRIMARY_HOST" "$PRIMARY_PORT" "$REPLICATION_USER" "$REPLICATION_PASSWORD" \
    > /var/lib/postgresql/.pgpass
  chown postgres:postgres /var/lib/postgresql/.pgpass
  chmod 0600 /var/lib/postgresql/.pgpass

  gosu postgres env PGPASSFILE=/var/lib/postgresql/.pgpass \
    pg_basebackup \
      --host="$PRIMARY_HOST" \
      --port="$PRIMARY_PORT" \
      --username="$REPLICATION_USER" \
      --pgdata="$PGDATA" \
      --format=plain \
      --wal-method=stream \
      --progress \
      --write-recovery-conf

  # Сохраняем пароль внутри постоянного PGDATA volume, чтобы standby
  # могла подключиться к Primary после пересоздания контейнера.
  install -o postgres -g postgres -m 0600 /var/lib/postgresql/.pgpass "$PGDATA/.pgpass"
  echo "Base backup completed. Replica will start in standby mode."
fi

# PGPASSFILE остаётся доступным процессу PostgreSQL и переживает recreation контейнера.
if [ -f "$PGDATA/.pgpass" ]; then
  export PGPASSFILE="$PGDATA/.pgpass"
fi

exec /usr/local/bin/docker-entrypoint.sh "$@"
