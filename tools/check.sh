#!/usr/bin/env bash
# D3RPC: what the game asks Discord to show, and the picture key each name needs.
# Compare the key names with Rich Presence -> Art Assets on the Discord developer page.
# Also prints the last discord and sheet lines of the game's log.
#
#   ./check.sh /path/to/data [path to the NSD3Recomp folder]
#
# With the second path it also lists the seven files and their short checksums, so you
# can compare them with MANIFEST.txt in the zip, and it says whether the Discord
# program is open. The work is done by tools/d3rpc.py (Python 3).
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
py=${D3RPC_PYTHON:-}
if [ -z "$py" ]; then
    if command -v python3 >/dev/null 2>&1; then
        py=python3
    elif [ -x "$here/../../toolchain/python/bin/python3" ]; then
        py="$here/../../toolchain/python/bin/python3"
    elif [ -x "$here/../../toolchain/python/bin/python" ]; then
        py="$here/../../toolchain/python/bin/python"
    fi
fi
if [ -z "$py" ]; then
    echo "D3RPC: Python 3 was not found. Install python3, use the NSD3Recomp toolchain, or set D3RPC_PYTHON." >&2
    exit 1
fi
export D3RPC_TOOL_NAME="$0"
exec "$py" "$here/d3rpc.py" check "$@"
