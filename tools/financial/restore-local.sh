#!/usr/bin/env bash
set -euo pipefail
# Assignment-owned disposable server. Never targets an existing database.
image=3036197201/bird-mini-dev-postgresql@sha256:55338a993e12a17776921b537997a73b1e54779f419068de5d91d20156308c9c
name=${FINANCIAL_CONTAINER:-nl2data-wp03-financial}
root=$(cd "$(dirname "$0")/../.." && pwd)
tmp=$(mktemp -d /tmp/wp03-financial.XXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
if docker inspect "$name" >/dev/null 2>&1; then
  echo "Container $name already exists; refusing to change it." >&2; exit 1
fi
docker run --pull=never --rm --network none --entrypoint /bin/cat "$image" /opt/dii/seed.sql.gz > "$tmp/seed.sql.gz"
printf '%s  %s\n' 6d111d08ed187649c550e42e91d7615b5a3f7fa809e5c9ccb18a555f1c8b34c7 "$tmp/seed.sql.gz" | sha256sum -c -
docker run --pull=never -d --user postgres --name "$name" -p 127.0.0.1::5432 --entrypoint /bin/sleep "$image" infinity >/dev/null
docker exec "$name" /usr/lib/postgresql/14/bin/initdb -D /tmp/financial-pg --encoding=UTF8 --locale=en_US.utf8 -A trust >/dev/null
docker exec "$name" sh -c "echo 'host financial financial_runtime 0.0.0.0/0 trust' >> /tmp/financial-pg/pg_hba.conf"
docker exec "$name" /usr/lib/postgresql/14/bin/pg_ctl -D /tmp/financial-pg -l /tmp/financial-pg.log -o '-c listen_addresses=* -k /tmp' -w start >/dev/null
docker exec "$name" createdb -h /tmp -U postgres financial
docker exec "$name" pg_dump -h /tmp -U postgres -w -Fc -f /tmp/financial-before-import.dump financial
gzip -dc "$tmp/seed.sql.gz" | docker exec -i "$name" psql -h /tmp -U postgres -X -w -q -v ON_ERROR_STOP=1 --single-transaction -d financial
docker exec "$name" pg_dump -h /tmp -U postgres -w -d financial --schema=public --schema-only --no-owner --no-privileges --no-comments | sed -e '${/^$/d;}' | cmp "$root/data/financial/schema/schema.sql" -
python3 "$root/data/financial/dataset/verify-snapshot.py" -- docker exec -i "$name" psql -h /tmp -U postgres -d financial
docker exec -i "$name" psql -h /tmp -U postgres -X -w -v ON_ERROR_STOP=1 -d financial <<'SQL'
CREATE ROLE financial_runtime LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION;
REVOKE ALL ON DATABASE financial FROM PUBLIC;
GRANT CONNECT ON DATABASE financial TO financial_runtime;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO financial_runtime;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO financial_runtime;
ALTER ROLE financial_runtime SET default_transaction_read_only = on;
SQL
docker port "$name" 5432/tcp
