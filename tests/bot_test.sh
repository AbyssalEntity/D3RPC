#!/usr/bin/env bash
# Runs the D3RPC board bot tests and checks its parser against the mod's exact
# sheet JSON fixtures. The tests need Python 3 with aiohttp and websockets;
# the bot itself needs only aiohttp.
set -euo pipefail

root=$(cd "$(dirname "$0")/.." && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export TMPDIR="$work"
export PYTHONDONTWRITEBYTECODE=1

python3 - <<'PY' || {
import aiohttp, websockets
PY
  echo "bot tests need the Python modules aiohttp and websockets" >&2
  exit 1
}
python3 "$root/bot/board_test.py"
"$root/bot/bot_wire_test.sh"
python3 "$root/tests/bot_contract_test.py"
echo "bot test: ok"
