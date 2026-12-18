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
    # The add-only overlay adds the helper block to d3_mod_settings.h on install.
    # Add the same block to a copy of the upstream header so the test checks it.
    if ! command -v python3 >/dev/null 2>&1; then
        echo "FAIL: presence_text_test with raw upstream needs python3"
        exit 1
    fi
    mkdir -p "$out/compat"
    python3 - "$here/../PATCHES.json" "$D3RPC_UPSTREAM/src/compat/d3_mod_settings.h" \
        "$out/compat/d3_mod_settings.h" <<'PY'
import importlib.util, pathlib, sys
manifest_path = pathlib.Path(sys.argv[1]).resolve()
src = pathlib.Path(sys.argv[2])
dst = pathlib.Path(sys.argv[3])
spec = importlib.util.spec_from_file_location("d3rpc_overlay", manifest_path.parent / "tools" / "overlay.py")
overlay = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlay)
manifest = overlay.load_manifest(manifest_path, manifest_path.parent)
block = manifest["block"]["settings-helper"]
anchor = manifest["anchor"][block["anchor"]]
if anchor["path"] != block["path"]:
    raise SystemExit("settings-helper anchor is in a different file")
target = anchor["target"]
before = anchor["context_before"]
after = anchor["context_after"]
lines = src.read_text(encoding="utf-8").splitlines()
hits = []
for i in range(len(lines) - len(target) + 1):
    if lines[i:i + len(target)] != target:
        continue
    if before and (i < len(before) or lines[i - len(before):i] != before):
        continue
    if after and lines[i + len(target):i + len(target) + len(after)] != after:
        continue
    hits.append(i)
if len(hits) != 1:
    raise SystemExit("settings-helper anchor matched %d places in %s" % (len(hits), src))
at = hits[0] + (len(target) if anchor["placement"] == "after" else 0)
lines[at:at] = block["lines"]
dst.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
    compat_flags=(-I "$out/compat" -I "$D3RPC_UPSTREAM/src/host")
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
