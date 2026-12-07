#!/usr/bin/env bash
set -euo pipefail
umask 077

if [[ $(id -un) != nl2eval || $HOME != /var/lib/nl2data-e0 ]]; then
  echo 'Run as the dedicated nl2eval identity with its own HOME.' >&2
  exit 1
fi
cd "$HOME/repo"
if [[ ! -x .venv/bin/nl2eval ]]; then
  echo 'Evaluator dependencies are not installed; see the owner setup instructions.' >&2
  exit 1
fi
if [[ $# -eq 0 ]]; then
  echo 'Pass explicit nl2eval arguments. Use --help to see the synthetic-only interface.' >&2
  exit 2
fi
exec .venv/bin/nl2eval "$@"
