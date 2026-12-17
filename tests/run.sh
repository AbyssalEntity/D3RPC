#!/usr/bin/env bash
set -euo pipefail

root=${1:-}
if [ -z "$root" ] || [ ! -f "$root/src/host/presence_activity.h" ] || \
   [ ! -f "$root/src/host/sheet_json.h" ]; then
    echo "usage: $0 <path to NSD3Recomp's src/recomp, after the drop>"
    exit 2
fi

here=$(cd "$(dirname "$0")" && pwd)
src="$root/src"
out=$(mktemp -d)
trap 'rm -rf "$out"' EXIT

if [ -f "$src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$src/compat")
elif [ -n "${D3RPC_UPSTREAM:-}" ] && [ -f "$D3RPC_UPSTREAM/src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$D3RPC_UPSTREAM/src/compat" -I "$D3RPC_UPSTREAM/src/host")
else
    if [ "${D3RPC_REQUIRE_UPSTREAM:-0}" = "1" ]; then
        echo "FAIL: presence_text_test needs d3_mod_settings.h (set D3RPC_UPSTREAM)"
        exit 1
    fi
    compat_flags=()
    echo "skip  presence_text_test: no d3_mod_settings.h (set D3RPC_UPSTREAM)"
fi

if [ ${#compat_flags[@]} -gt 0 ]; then
    g++ -std=c++17 -Wall \
        -I "$root/src/host" "${compat_flags[@]}" \
        "$here/presence_text_test.cpp" -o "$out/presence_text_test"
    "$out/presence_text_test"
fi

g++ -std=c++17 -Wall \
    -I "$root/src/host" \
    "$here/sheet_json_test.cpp" -o "$out/sheet_json_test"
"$out/sheet_json_test"
