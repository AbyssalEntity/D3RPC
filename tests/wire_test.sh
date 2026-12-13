#!/usr/bin/env bash
# Sends one presence through the real host (src/host/discord.cpp) to a stand-in Discord, and
# reads the JSON that arrived. Proves the whole way from the presence text to the wire: the
# lines, the picture keys, and the difficulty's name in a language.
#
#   ./tests/wire_test.sh [root, default: this repo] [language, default: de]
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
lang=${2:-de}
src="$root/src/recomp/src"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

g++ -std=c++17 -Wall \
    -I "$src/host" -I "$src/compat" \
    "$here/wire_test.cpp" "$src/host/discord.cpp" -o "$work/wire_test"

mkdir -p "$work/xdg"
python3 "$here/fake-discord.py" --dir "$work/xdg" --seconds 8 > "$work/fake.log" 2>&1 &
fake=$!
# The stand-in stops by itself after its seconds, so the kill often finds no process.
# `|| true` keeps that from turning a pass into a failed exit status.
trap 'kill "$fake" 2>/dev/null || true; rm -rf "$work"' EXIT
sleep 1
XDG_RUNTIME_DIR="$work/xdg" "$work/wire_test" "$lang" > /dev/null
sleep 1

python3 - "$work/fake.log" "$lang" <<'PY'
import json
import sys

path, lang = sys.argv[1], sys.argv[2]
frames = []
for line in open(path, encoding="utf-8", errors="replace"):
    line = line.strip()
    if line.startswith('{"cmd":"SET_ACTIVITY"'):
        try:
            frames.append(json.loads(line))
        except ValueError:
            pass
if not frames:
    print("FAIL: nothing reached the stand-in Discord")
    sys.exit(2)
activity = frames[-1]["args"]["activity"]
assets = activity.get("assets", {})
print("details:", activity.get("details"))
print("state:  ", activity.get("state"))
print("picture:", assets.get("small_image"), "  hover:", assets.get("small_text"))
want = {"de": "Qual VI", "en": "Torment VI"}.get(lang, "")
bad = []
if assets.get("small_image") != "diff_torment6":
    bad.append("the small picture is not diff_torment6")
if want and assets.get("small_text") != want:
    bad.append("the hover is %r, wanted %r" % (assets.get("small_text"), want))
if activity.get("details") != "The Forsaken Nave":
    bad.append("the first line is %r" % activity.get("details"))
if bad:
    print("FAIL: " + "; ".join(bad))
    sys.exit(1)
print("wire test: ok, %d frame(s)" % len(frames))
PY
