#!/usr/bin/env bash
# D3RPC: builds and runs the text test and the sheet test against a source tree that has the files.
#
#   ./run.sh /path/to/NSD3Recomp/src/recomp
set -euo pipefail

root=${1:-}
if [ -z "$root" ] || [ ! -f "$root/src/host/presence_activity.h" ] || \
   [ ! -f "$root/src/host/sheet_json.h" ]; then
    echo "usage: $0 <path to NSD3Recomp's src/recomp, after the drop>"
    exit 2
fi

here=$(cd "$(dirname "$0")" && pwd)
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

g++ -std=c++17 -Wall \
    -I "$root/src/host" -I "$root/src/compat" \
    "$here/presence_text_test.cpp" -o "$out/presence_text_test"
"$out/presence_text_test"

g++ -std=c++17 -Wall \
    -I "$root/src/host" -I "$root/src/compat" \
    "$here/sheet_json_test.cpp" -o "$out/sheet_json_test"
"$out/sheet_json_test"
