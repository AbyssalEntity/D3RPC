#!/usr/bin/env bash
# D3RPC: find the game's data folder (the one that holds saves/ and logs/).
#
#   ./tools/find-data.sh                 search the likely places
#   ./tools/find-data.sh /path/to/games  search these folders instead
#   D3_DATA=/path ./tools/find-data.sh   this path wins, no search
#
# It prints the folder it picked. Exit 0: found. Exit 1: not found.
#
# A data folder is one with saves/ and one of saves/mods.txt, logs/d3.log or build/d3.
# A folder with our settings in it wins over one without. The work is done by
# tools/d3rpc.py (Python 3).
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
exec "$py" "$here/d3rpc.py" find-data "$@"
