#!/usr/bin/env bash
# D3RPC board: test the bot and build its deploy zip (d3rpc-board.zip).
#
#   ./build.sh
#
# The zip holds only bot.py, board.py, requirements.txt, LICENSE, NOTICE.txt
# and classes/*.png. It never holds bot.txt, tests or extra files. The release
# build uses bot/package.py directly through tools/package.sh.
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

stamp=$(python3 - "$here/board.py" <<'PY'
import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest()[:12])
PY
)
digest=$(python3 - "$out" <<'PY'
import hashlib, sys
print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())
PY
)
size=$(python3 - "$out" <<'PY'
import os, sys
print(os.path.getsize(sys.argv[1]))
PY
)
echo "build stamp: $stamp"
echo "zip files: bot.py, board.py, requirements.txt, LICENSE, NOTICE.txt, 7 class pictures"
echo "zip bytes: $size"
echo "wrote $out"
echo "zip sha256: $digest"
