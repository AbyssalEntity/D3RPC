#!/usr/bin/env bash
# D3RPC: builds and runs the text test against a source tree that has the files.
#
#   ./run.sh /path/to/NSD3Recomp/src/recomp
set -euo pipefail

root=${1:-}
if [ -z "$root" ] || [ ! -f "$root/src/host/presence_activity.h" ]; then
    echo "usage: $0 <path to NSD3Recomp's src/recomp, after the drop>"
    exit 2
fi

here=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d)/presence_text_test
trap 'rm -rf "$(dirname "$out")"' EXIT

g++ -std=c++17 -Wall \
    -I "$root/src/host" -I "$root/src/compat" \
    "$here/presence_text_test.cpp" -o "$out"
"$out"
