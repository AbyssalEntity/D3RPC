#!/usr/bin/env bash
# D3RPC: change the D3RPC settings in mods.txt from a terminal. The file's other lines,
# its order and its comments stay as they are.
#
#   ./tools/settings.sh                       a menu (it finds the data folder itself)
#   ./tools/settings.sh list                  every setting in the file
#   ./tools/settings.sh get discord           one setting's value
#   ./tools/settings.sh set discord_image=game
#   ./tools/settings.sh unset discord_image
#   ./tools/settings.sh /path/to/data list    when the folder is not found by itself
#
# The game reads mods.txt again within a second while it runs, so most changes need no restart.
# The work is done by tools/d3rpc.py (Python 3).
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
exec "$py" "$here/d3rpc.py" settings "$@"
