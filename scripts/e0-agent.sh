#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $(id -un) != nl2eval || ${HOME:-} != /var/lib/nl2data-e0 ]]; then
  echo 'Run as nl2eval with its dedicated HOME.' >&2
  exit 1
fi
agent_home="$HOME/.codex-e0"
codex_bin="$HOME/tools/node_modules/.bin/codex"
if [[ ! -d $agent_home || ! -x $codex_bin || ! -d $HOME/repo/.git ]]; then
  echo 'E0 agent setup is incomplete; consult the owner setup guide.' >&2
  exit 1
fi
cd "$HOME/repo"
exec env -i HOME="$HOME" USER=nl2eval LOGNAME=nl2eval \
  CODEX_HOME="$agent_home" PATH="$HOME/tools/node_modules/.bin:$HOME/bin:/usr/bin:/bin" \
  LANG=C.UTF-8 TERM="${TERM:-xterm-256color}" \
  "$codex_bin" -c 'cli_auth_credentials_store="file"' -C "$HOME/repo" -s workspace-write "$@"
