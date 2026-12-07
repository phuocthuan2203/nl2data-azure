#!/usr/bin/env bash
set -euo pipefail
umask 077

repo_root=/home/thuannp6/development/nl2data-azure
source_repo=/home/thuannp6/development/nl2data-azure-evaluation
expected=5daba039c912147b5cac4998541309c33fd08519
e0_home=/var/lib/nl2data-e0
expected_history=$'5daba039c912147b5cac4998541309c33fd08519\n40930765fc01c579fe4cc240e34497d0d3550fd1\n4bc4d0e8f392f9757a990d4e3b8d1d9ef75959d2'

[[ $(id -un) == thuannp6 ]] || { echo 'Run as the host owner thuannp6.' >&2; exit 1; }
[[ -t 0 && -t 1 ]] || { echo 'Run from an interactive host terminal.' >&2; exit 1; }
[[ -x /usr/bin/npm && -x /usr/bin/node ]] || { echo 'System npm and Node are required.' >&2; exit 1; }
[[ ! -e $e0_home ]] && ! getent passwd nl2eval >/dev/null || { echo 'Existing evaluator identity or home: stop and inspect.' >&2; exit 1; }
[[ $(git -C "$source_repo" rev-parse refs/heads/main) == "$expected" ]]
[[ $(GIT_NO_REPLACE_OBJECTS=1 git -C "$source_repo" rev-list "$expected") == "$expected_history" ]]
[[ $(git -C "$source_repo" rev-parse --is-shallow-repository) == false ]]
[[ ! -e $source_repo/.git/objects/info/alternates ]]
git -C "$repo_root" merge-base --is-ancestor 6395721ec8f327db80ab2a54345749691dd65640 HEAD
sudo -v

stage=$(mktemp -d /tmp/nl2data-e0-setup.XXXXXX)
trap 'rm -rf -- "$stage"' EXIT
GIT_NO_REPLACE_OBJECTS=1 git -C "$source_repo" bundle create "$stage/evaluator.bundle" refs/heads/main
git -C "$source_repo" bundle verify "$stage/evaluator.bundle" >/dev/null
sudo useradd --create-home --home-dir "$e0_home" --user-group --shell /bin/bash nl2eval
sudo chmod 700 "$e0_home"
sudo install -d -o nl2eval -g nl2eval -m 700 "$e0_home/bin" "$e0_home/private" "$e0_home/.codex-e0"
sudo install -o nl2eval -g nl2eval -m 600 "$stage/evaluator.bundle" "$e0_home/evaluator.bundle"
sudo install -o root -g root -m 755 "$repo_root/scripts/e0-launcher.sh" "$e0_home/bin/e0-cli"
sudo install -o root -g root -m 755 "$repo_root/scripts/e0-agent.sh" "$e0_home/bin/e0-agent"
sudo install -o root -g root -m 755 /home/thuannp6/.local/bin/uv "$e0_home/bin/uv"

sudo -H -u nl2eval env -i HOME="$e0_home" USER=nl2eval LOGNAME=nl2eval PATH="$e0_home/bin:/usr/bin:/bin" LANG=C.UTF-8 bash -eu -c '
  umask 077
  cd "$HOME"
  git clone --quiet --no-local --branch main "$HOME/evaluator.bundle" "$HOME/repo"
  git -C "$HOME/repo" remote remove origin
  rm -- "$HOME/evaluator.bundle"
  test "$(git -C "$HOME/repo" rev-parse HEAD)" = 5daba039c912147b5cac4998541309c33fd08519
  test "$(git -C "$HOME/repo" rev-list --count HEAD)" = 3
  test ! -e "$HOME/repo/.git/objects/info/alternates"
  test -z "$(git -C "$HOME/repo" remote)"
  git -C "$HOME/repo" fsck --full --no-reflogs
  cd "$HOME/repo"
  uv python install 3.13
  uv sync --locked
  npm --prefix "$HOME/tools" --cache "$HOME/.cache/npm" install --ignore-scripts --no-audit --no-fund @openai/codex@0.174.0
  "$HOME/bin/e0-agent" --version
  "$HOME/bin/e0-cli" --help >/dev/null
  printf sentinel > "$HOME/private/.e0-sentinel"
  test -r "$HOME/private/.e0-sentinel" && test -w "$HOME/private"
  echo "PASS evaluator repository, dependencies, Codex and sentinel"
'

if sudo -H -u thuannp6 /usr/bin/python3 -c 'import os,sys
try: fd=os.open("/var/lib/nl2data-e0/private/.e0-sentinel", os.O_RDONLY)
except PermissionError: sys.exit(13)
except OSError: sys.exit(1)
else: os.close(fd); sys.exit(0)'; then
  echo 'FAIL engineering can read evaluator sentinel' >&2; exit 1
else
  rc=$?; [[ $rc == 13 ]] || { echo "FAIL sentinel test error: $rc" >&2; exit 1; }
  echo 'PASS engineering denied evaluator sentinel'
fi
if sudo -H -u nl2eval /usr/bin/python3 -c 'import os,sys
try: fd=os.open("/home/thuannp6/development/nl2data-azure/pyproject.toml", os.O_RDONLY)
except PermissionError: sys.exit(13)
except OSError: sys.exit(1)
else: os.close(fd); sys.exit(0)'; then
  echo 'FAIL evaluator can read engineering source' >&2; exit 1
else
  rc=$?; [[ $rc == 13 ]] || { echo "FAIL source test error: $rc" >&2; exit 1; }
  echo 'PASS evaluator denied engineering source'
fi
[[ $(id -nG nl2eval) == nl2eval ]] || { echo 'FAIL evaluator has supplementary groups' >&2; exit 1; }
if sudo -H -u nl2eval test -r /var/run/docker.sock || sudo -H -u nl2eval test -w /var/run/docker.sock; then
  echo 'FAIL evaluator can access Docker socket' >&2; exit 1
fi
sudo_status=0
sudo_policy=$(sudo env LC_ALL=C /usr/bin/sudo -n -l -U nl2eval 2>&1) || sudo_status=$?
if [[ $sudo_status -gt 1 ]] || ! printf '%s\n' "$sudo_policy" | bash "$repo_root/scripts/e0-sudo-policy-check.sh"; then
  echo 'FAIL evaluator sudo policy is allowed or could not be verified' >&2; exit 1
fi
echo 'PASS evaluator has no Docker socket access or sudo rights'
sudo -H -u nl2eval env -i HOME="$e0_home" PATH=/usr/bin:/bin LANG=C.UTF-8 bash -eu -c '
  test "$(curl -sS -o /dev/null -w "%{http_code}" --max-time 5 http://127.0.0.1:18710/)" = 200
  echo "PASS evaluator HTTP 200"
  rm -- "$HOME/private/.e0-sentinel"
'
echo 'Setup and sentinel checks complete. Authenticate Codex separately as nl2eval.'
