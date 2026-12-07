#!/usr/bin/env bash
set -euo pipefail

python3 -c 'import re, sys
text = sys.stdin.read().strip()
pattern = r"User nl2eval is not allowed to run sudo on [^\s]+\."
sys.exit(0 if re.fullmatch(pattern, text) else 1)'
