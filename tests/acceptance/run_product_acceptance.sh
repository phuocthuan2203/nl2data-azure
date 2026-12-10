#!/usr/bin/env bash
set -euo pipefail
: "${SOURCE_ROOT:?Set SOURCE_ROOT to the source revision to test}"
: "${PROJECT_PYTHON:?Set PROJECT_PYTHON to a Python environment with declared dependencies}"
: "${ACCEPT_OUTPUT:?Set ACCEPT_OUTPUT to a new JSON output path}"
SOURCE_ROOT=$(realpath "$SOURCE_ROOT")
ACCEPT_MODE=${ACCEPT_MODE:-integration}
export SOURCE_ROOT ACCEPT_MODE PYTHONDONTWRITEBYTECODE=1
script_dir=$(cd "$(dirname "$0")" && pwd)
run_dir=$(mktemp -d /tmp/t2-product-accept-XXXXXX)
container="t2-accept-$(basename "$run_dir")"
server_pid= chrome_pid= xvfb_pid=
cleanup() {
  if [[ -n "$chrome_pid" ]]; then kill "$chrome_pid" 2>/dev/null || true; wait "$chrome_pid" 2>/dev/null || true; fi
  if [[ -n "$server_pid" ]]; then kill "$server_pid" 2>/dev/null || true; wait "$server_pid" 2>/dev/null || true; fi
  if [[ -n "$xvfb_pid" ]]; then kill "$xvfb_pid" 2>/dev/null || true; wait "$xvfb_pid" 2>/dev/null || true; fi
  docker rm -f "$container" >/dev/null 2>&1 || true
  rm -rf "$run_dir"
}
trap cleanup EXIT
docker run -d --name "$container" -p 127.0.0.1::5432 -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16 >/dev/null
for attempt in {1..30}; do docker exec "$container" pg_isready -U postgres -q && break; sleep 1; done
docker exec "$container" pg_isready -U postgres -q
docker exec "$container" pg_dump -U postgres -Fc postgres > "$run_dir/server-empty.dump"
docker exec "$container" createdb -U postgres product_dev_disposable
docker exec "$container" createdb -U postgres financial
docker exec "$container" createdb -U postgres admin_http_test
docker exec "$container" pg_dump -U postgres -Fc product_dev_disposable > "$run_dir/product-empty.dump"
docker exec "$container" pg_dump -U postgres -Fc financial > "$run_dir/financial-empty.dump"
docker exec "$container" pg_dump -U postgres -Fc admin_http_test > "$run_dir/admin-empty.dump"
docker exec "$container" psql -X -v ON_ERROR_STOP=1 -U postgres -d financial -c 'CREATE ROLE wp07_reader LOGIN; CREATE TABLE example(amount integer); GRANT SELECT ON example TO wp07_reader;' >/dev/null
docker exec "$container" pg_dump -U postgres -Fc financial > "$run_dir/financial-schema.dump"
docker exec "$container" psql -X -v ON_ERROR_STOP=1 -U postgres -d financial -c 'INSERT INTO example VALUES (2),(3);' >/dev/null
SYNTHETIC_PG_PORT=$(docker port "$container" 5432/tcp | awk -F: 'NR==1 {print $NF}')
SYNTHETIC_UI_PORT=$("$PROJECT_PYTHON" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1]); s.close()')
SYNTHETIC_DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:${SYNTHETIC_PG_PORT}/product_dev_disposable"
export SYNTHETIC_PG_PORT SYNTHETIC_UI_PORT SYNTHETIC_DATABASE_URL
export PYTHONPATH="$SOURCE_ROOT"
cd "$SOURCE_ROOT"
"$PROJECT_PYTHON" -c 'import os; from alembic import command; from alembic.config import Config; c=Config(); c.set_main_option("script_location","migrations"); c.set_main_option("sqlalchemy.url",os.environ["SYNTHETIC_DATABASE_URL"]); command.upgrade(c,"head")'
docker exec "$container" pg_dump -U postgres -Fc product_dev_disposable > "$run_dir/product-migrated.dump"
T0_ADMIN_DATABASE_URL="postgresql+psycopg://postgres@127.0.0.1:${SYNTHETIC_PG_PORT}/admin_http_test"
export T0_ADMIN_DATABASE_URL
"$PROJECT_PYTHON" -c 'import os; from alembic import command; from alembic.config import Config; c=Config(); c.set_main_option("script_location","migrations"); c.set_main_option("sqlalchemy.url",os.environ["T0_ADMIN_DATABASE_URL"]); command.upgrade(c,"head")'
docker exec "$container" pg_dump -U postgres -Fc admin_http_test > "$run_dir/admin-migrated.dump"
"$PROJECT_PYTHON" -m pytest -q tests/product/test_admin_integration.py

"$PROJECT_PYTHON" "$script_dir/product_server.py" >"$run_dir/server.log" 2>&1 & server_pid=$!
for attempt in {1..30}; do curl -fsS "http://127.0.0.1:${SYNTHETIC_UI_PORT}/" >/dev/null 2>&1 && break; kill -0 "$server_pid" || { cat "$run_dir/server.log"; exit 1; }; sleep 1; done
curl -fsS "http://127.0.0.1:${SYNTHETIC_UI_PORT}/" >/dev/null
chrome_flags=(--headless)
if [[ ${UX_REAL_ZOOM:-0} == 1 ]]; then
  [[ ! -e /tmp/.X11-unix/X178 ]] || { echo 'Display :178 already in use' >&2; exit 1; }
  Xvfb :178 -screen 0 1440x900x24 -nolisten tcp >"$run_dir/xvfb.log" 2>&1 & xvfb_pid=$!
  export DISPLAY=:178
  for attempt in {1..30}; do [[ -S /tmp/.X11-unix/X178 ]] && break; sleep 1; done
  [[ -S /tmp/.X11-unix/X178 ]]
  chrome_flags=(--disable-dev-shm-usage --no-first-run --no-default-browser-check --ozone-platform=x11)
fi
google-chrome "${chrome_flags[@]}" --no-sandbox --disable-gpu --disable-background-networking --remote-allow-origins='*' --remote-debugging-port=0 --user-data-dir="$run_dir/chrome" "http://127.0.0.1:${SYNTHETIC_UI_PORT}/product/user" >"$run_dir/chrome.log" 2>&1 & chrome_pid=$!
for attempt in {1..30}; do [[ -s "$run_dir/chrome/DevToolsActivePort" ]] && break; sleep 1; done
test -s "$run_dir/chrome/DevToolsActivePort"
timeout 90 node "$script_dir/product_browser.cjs" "$run_dir/chrome/DevToolsActivePort" "$ACCEPT_OUTPUT" "${ACCEPT_MODE:-integration}" "${ACCEPT_PARITY:-0}"

if [[ ${UX20:-0} == 1 ]]; then
  timeout 90 node "$script_dir/ux20_integrated_browser.cjs" "$run_dir/chrome/DevToolsActivePort"
fi

if [[ ${UX_AUDIT:-0} == 1 ]]; then
  : "${UX_AUDIT_OUTPUT:?Set UX_AUDIT_OUTPUT to an artifact directory}"
  timeout 120 node "$script_dir/ux_visual_audit.cjs" "$run_dir/chrome/DevToolsActivePort" "$UX_AUDIT_OUTPUT"
fi
