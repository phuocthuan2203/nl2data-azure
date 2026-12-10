#!/usr/bin/env bash
set -euo pipefail
: "${SOURCE_ROOT:?Set SOURCE_ROOT to the integrated backend and T3 frontend source}"
: "${PROJECT_PYTHON:?Set PROJECT_PYTHON to the project Python environment}"
: "${ACCEPT_OUTPUT:?Set ACCEPT_OUTPUT to a new output path}"
t2_repo=${T2_ACCEPTANCE_REPOSITORY:-/tmp/nl2data-product-t2}
t2_commit=${T2_ACCEPTANCE_COMMIT:-760d748}
test_dir=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d /tmp/t1-admin-evidence-acceptance-XXXXXX)
trap 'rm -rf "$tmp"' EXIT
for name in run_product_acceptance.sh product_server.py product_browser.cjs; do
  git -C "$t2_repo" show "$t2_commit:tests/acceptance/$name" > "$tmp/$name"
done
chmod +x "$tmp/run_product_acceptance.sh"
cp "$test_dir/admin-evidence-browser.cjs" "$tmp/"
patch -s -d "$tmp" -p1 < "$test_dir/admin-evidence-fixture.patch"
cat >> "$tmp/run_product_acceptance.sh" <<'RUN'
timeout 120 node "$script_dir/admin-evidence-browser.cjs" "$run_dir/chrome/DevToolsActivePort"
RUN
"$tmp/run_product_acceptance.sh"
