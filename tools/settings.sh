#!/usr/bin/env bash
# Read or change D3RPC settings. Usage: settings.sh [data folder] list|get|set|unset|menu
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
