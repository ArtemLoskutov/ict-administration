#!/usr/bin/env bash
set -Eeuo pipefail

psql --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
  --set=ON_ERROR_STOP=1 \
  --set=app_password="$APP_PASSWORD" \
  --set=replication_password="$REPLICATION_PASSWORD" \
  --set=monitor_password="$MONITOR_PASSWORD" \
  --set=database_name="$POSTGRES_DB" <<'SQL'
CREATE ROLE app_user LOGIN PASSWORD :'app_password';
CREATE ROLE replicator WITH REPLICATION LOGIN PASSWORD :'replication_password';
CREATE ROLE monitor_user LOGIN PASSWORD :'monitor_password';
GRANT pg_monitor TO monitor_user;

GRANT CONNECT ON DATABASE :"database_name" TO app_user;
GRANT USAGE ON SCHEMA public TO app_user;
CREATE TABLE records (
    id BIGSERIAL PRIMARY KEY,
    message TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX records_created_at_idx ON records (created_at DESC);
GRANT SELECT, INSERT ON records TO app_user;
GRANT USAGE, SELECT ON SEQUENCE records_id_seq TO app_user;
SQL

cat >> "$PGDATA/pg_hba.conf" <<'HBA'
host replication replicator 0.0.0.0/0 scram-sha-256
host all app_user 0.0.0.0/0 scram-sha-256
host all monitor_user 0.0.0.0/0 scram-sha-256
HBA

echo "Database roles and records table are ready."
