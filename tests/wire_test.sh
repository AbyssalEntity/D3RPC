#!/usr/bin/env bash
# Sends one presence through the real host (src/host/discord.cpp) to a stand-in Discord, and
# reads the JSON that arrived. Proves the whole way from the presence text to the wire: the
# lines, the picture keys, the difficulty's name in a language, the optional buttons (both,
# button 2 alone, and a wrong URL), and the user id the sheet is keyed by.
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
python3 "$here/fake-discord.py" --dir "$work/xdg" --seconds 25 > "$work/fake.log" 2>&1 &
fake=$!
# The stand-in stops by itself after its seconds, so the kill often finds no process.
# `|| true` keeps that from turning a pass into a failed exit status.
trap 'kill "$fake" 2>/dev/null || true; rm -rf "$work"' EXIT
sleep 1
XDG_RUNTIME_DIR="$work/xdg" "$work/wire_test" "$lang" > "$work/client.log"
sleep 1

# The sheet is keyed by Discord's own user id, which the READY frame carries.
if ! grep -qx 'user: 246810121416182022' "$work/client.log"; then
    echo "FAIL: the READY frame's user id did not reach the sheet"
    sed -n '1,10p' "$work/client.log"
    exit 1
fi

# A second run with a button setting that is not https: it must send no button.
WIRE_BUTTONS=bad XDG_RUNTIME_DIR="$work/xdg" "$work/wire_test" "$lang" > "$work/client2.log"
sleep 1

# A third run with only the second button set: the server invite is the useful
# one, and it must arrive alone.
WIRE_BUTTONS=second XDG_RUNTIME_DIR="$work/xdg" "$work/wire_test" "$lang" > "$work/client3.log"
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
if len(frames) < 3:
    print("FAIL: expected three presences, got %d" % len(frames))
    sys.exit(2)
good = frames[0]["args"]["activity"]
no_button = frames[1]["args"]["activity"]
only_second = frames[2]["args"]["activity"]
assets = good.get("assets", {})
print("details:", good.get("details"))
print("state:  ", good.get("state"))
print("picture:", assets.get("small_image"), "  hover:", assets.get("small_text"))
print("buttons:", json.dumps(good.get("buttons")))
want = {"de": "Qual VI", "en": "Torment VI"}.get(lang, "")
problems = []
if assets.get("small_image") != "diff_torment6":
    problems.append("the small picture is not diff_torment6")
if want and assets.get("small_text") != want:
    problems.append("the hover is %r, wanted %r" % (assets.get("small_text"), want))
if good.get("details") != "The Forsaken Nave":
    problems.append("the first line is %r" % good.get("details"))
want_buttons = [{"label": "Invite", "url": "https://example.com/invite"},
                {"label": "Join the server", "url": "https://discord.gg/example"}]
if good.get("buttons") != want_buttons:
    problems.append("the buttons are %r" % (good.get("buttons"),))
if "buttons" in no_button:
    problems.append("a button setting that is not https still sent a button: %r"
                   % (no_button.get("buttons"),))
want_second = [{"label": "Join the server", "url": "https://discord.gg/example"}]
if only_second.get("buttons") != want_second:
    problems.append("button 2 alone is %r" % (only_second.get("buttons"),))
if problems:
    print("FAIL: " + "; ".join(problems))
    sys.exit(1)
print("wire test: ok, %d frame(s), button 2 alone, buttons and the https check" % len(frames))
PY
