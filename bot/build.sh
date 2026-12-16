#!/usr/bin/env bash
# Test the bot and build the local d3rpc-board.zip. Usage: build.sh
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
cd "$here"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
export TMPDIR="$work"
export PYTHONDONTWRITEBYTECODE=1

python3 "$here/board_test.py"
"$here/bot_wire_test.sh"

out="$here/d3rpc-board.zip"
python3 "$here/package.py" "$out"

read -r stamp digest size < <(python3 - "$here/board.py" "$out" <<'PY'
import hashlib, os, sys
board, out = sys.argv[1], sys.argv[2]
stamp = hashlib.sha256(open(board, "rb").read()).hexdigest()[:12]
digest = hashlib.sha256(open(out, "rb").read()).hexdigest()
print(stamp, digest, os.path.getsize(out))
PY
)
echo "build stamp: $stamp"
echo "zip files: bot.py, board.py, requirements.txt, LICENSE, NOTICE.txt, 7 class pictures"
echo "zip bytes: $size"
echo "wrote $out"
echo "zip sha256: $digest"
