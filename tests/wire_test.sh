#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
lang=${2:-de}
src="$root/src/recomp/src"
if [ ! -f "$src/host/d3rpc_discord.inc" ]; then
    echo "wire test: no D3RPC Discord source in $src"
    exit 2
fi
if [ -f "$src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$src/compat")
elif [ -n "${D3RPC_UPSTREAM:-}" ] && [ -f "$D3RPC_UPSTREAM/src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$D3RPC_UPSTREAM/src/host" -I "$D3RPC_UPSTREAM/src/compat")
else
    if [ "${D3RPC_REQUIRE_UPSTREAM:-0}" = "1" ]; then
        echo "FAIL: wire test needs upstream compat/d3_mod_settings.h (set D3RPC_UPSTREAM)"
        exit 1
    fi
    echo "skip  wire test: no compat/d3_mod_settings.h (set D3RPC_UPSTREAM)"
    exit 0
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

g++ -std=c++17 -Wall -DD3_DISCORD_IDLE_SECONDS=2 -DD3_DISCORD_SEND_SECONDS=2 \
    -I "$src/host" "${compat_flags[@]}" \
    "$here/wire_test.cpp" -x c++ "$src/host/d3rpc_discord.inc" -o "$work/wire_test"
g++ -std=c++17 -Wall -DD3_DISCORD_IDLE_SECONDS=2 -DD3_DISCORD_SEND_SECONDS=2 \
    -DD3_DISCORD_RECHECK_SECONDS=2 -I "$src/host" "${compat_flags[@]}" \
    "$here/wire_test.cpp" -x c++ "$src/host/d3rpc_discord.inc" -o "$work/wire_recheck_test"

mkdir -p "$work/xdg"
python3 "$here/fake-discord.py" --dir "$work/xdg" --seconds 25 > "$work/fake.log" 2>&1 &
fake=$!
fake2=""
cleanup()
{
    for pid in "$fake" "$fake2"; do
        [ -n "$pid" ] && kill "$pid" 2>/dev/null || true
    done
    rm -rf "$work"
}
trap cleanup EXIT
sleep 1
XDG_RUNTIME_DIR="$work/xdg" "$work/wire_test" "$lang" > "$work/host.log"
sleep 1

if ! grep -qx 'user: 246810121416182022' "$work/host.log"; then
    echo "FAIL: the READY frame's user id did not reach the sheet"
    sed -n '1,10p' "$work/host.log"
    exit 1
fi

WIRE_BUTTONS=bad XDG_RUNTIME_DIR="$work/xdg" "$work/wire_test" "$lang" > "$work/client2.log"
sleep 1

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

run_reconnect_test()
{
    local mode=$1 label=$2 what=$3 dir="$work/xdg-$2"
    mkdir -p "$dir"
    python3 "$here/fake-discord.py" --dir "$dir" --seconds 16 "$mode" > "$work/fake-$label.log" 2>&1 &
    fake2=$!
    sleep 1
    WIRE_HOLD=8 XDG_RUNTIME_DIR="$dir" "$work/wire_test" "$lang" > "$work/reconnect-$label.log" 2>&1
    sleep 1
    kill "$fake2" 2>/dev/null || true
    wait "$fake2" 2>/dev/null || true
    fake2=""
    if [ "$(grep -c 'discord: connected' "$work/reconnect-$label.log" || true)" -lt 2 ]; then
        echo "FAIL: the host did not reconnect after $what"
        sed -n '1,20p' "$work/reconnect-$label.log"
        exit 1
    fi
    python3 - "$work/fake-$label.log" "$what" <<'PY'
import json
import sys

path, what = sys.argv[1], sys.argv[2]
frames = []
for line in open(path, encoding="utf-8", errors="replace"):
    line = line.strip()
    if line.startswith('{"cmd":"SET_ACTIVITY"'):
        try:
            frames.append(json.loads(line)["args"]["activity"])
        except (ValueError, KeyError):
            pass
if len(frames) < 2:
    print("FAIL: expected at least two presences after reconnect after %s, got %d" % (what, len(frames)))
    sys.exit(1)
if any(frame != frames[0] for frame in frames[1:]):
    print("FAIL: the presence changed across the reconnect after %s" % what)
    sys.exit(1)
print("wire reconnect test: ok, the same presence came back after %s (%d frames)" % (what, len(frames)))
PY
}

run_reconnect_test --close-after-first eof "Discord closed the socket"
run_reconnect_test --close-frame-after-first close-frame "Discord sent a CLOSE frame"

dir="$work/xdg-recheck"
mkdir -p "$dir"
python3 "$here/fake-discord.py" --dir "$dir" --seconds 16 > "$work/fake-recheck.log" 2>&1 &
fake2=$!
sleep 1
WIRE_HOLD=6 XDG_RUNTIME_DIR="$dir" "$work/wire_recheck_test" "$lang" > "$work/recheck.log" 2>&1
sleep 1
kill "$fake2" 2>/dev/null || true
wait "$fake2" 2>/dev/null || true
fake2=""
if [ "$(grep -c 'discord: connected' "$work/recheck.log" || true)" -lt 2 ]; then
    echo "FAIL: the host did not reconnect after the recheck interval"
    sed -n '1,20p' "$work/recheck.log"
    exit 1
fi
python3 - "$work/fake-recheck.log" <<'PY'
import json
import sys

frames = []
for line in open(sys.argv[1], encoding="utf-8", errors="replace"):
    line = line.strip()
    if line.startswith('{"cmd":"SET_ACTIVITY"'):
        try:
            frames.append(json.loads(line)["args"]["activity"])
        except (ValueError, KeyError):
            pass
if len(frames) < 2:
    print("FAIL: expected at least two presences after the recheck, got %d" % len(frames))
    sys.exit(1)
if any(frame != frames[0] for frame in frames[1:]):
    print("FAIL: the presence changed across the recheck")
    sys.exit(1)
print("wire recheck test: ok, the same presence came back after the recheck (%d frames)" % len(frames))
PY
