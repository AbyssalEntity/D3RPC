#!/usr/bin/env bash
# D3RPC: make one support report that a player can paste into an issue.
# It only reads files and checks the Discord socket. It never changes anything.
#
#   ./tools/doctor.sh [path to data folder] [path to NSD3Recomp folder]
#
# With no paths it finds the data folder the same way check.sh does. The second
# path is optional; when given, the report lists the seven drop files and their
# short checksums. The sheet_key value is never printed. The work is done by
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
exec "$py" "$here/d3rpc.py" doctor "$@"
