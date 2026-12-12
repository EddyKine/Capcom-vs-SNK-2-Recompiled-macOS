#!/bin/bash
set -euo pipefail
dir="$(cd -- "$(dirname -- "$0")" && pwd)"
export PATH="/opt/homebrew/bin:$PATH"
exec python3 -u "$dir/validar.py" "$@"
