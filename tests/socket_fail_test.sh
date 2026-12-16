#!/usr/bin/env bash
# The host's one-line connect-failure logs (src/host/discord.cpp), without a game or a real
# Discord. Each case uses its own XDG_RUNTIME_DIR: no socket, a stale socket file that
# refuses connections, a socket that gives no answer, a non-Discord reply, and a CLOSE
# handshake frame. The line must say which one it was and be written once.
#
#   ./tests/socket_fail_test.sh [root, default: this repo]
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
src="$root/src/recomp/src"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

g++ -std=c++17 -Wall -DD3_DISCORD_IDLE_SECONDS=1 -DD3_DISCORD_SEND_SECONDS=1 \
    -I "$src/host" -I "$src/compat" \
    "$here/socket_fail.cpp" "$src/host/discord.cpp" -o "$work/socket_fail"
# A second build with a one-second retry, so a repeated failure can be watched.
g++ -std=c++17 -Wall -DD3_DISCORD_IDLE_SECONDS=1 -DD3_DISCORD_SEND_SECONDS=1 \
    -DD3_DISCORD_RETRY_SECONDS=1 \
    -I "$src/host" -I "$src/compat" \
    "$here/socket_fail.cpp" "$src/host/discord.cpp" -o "$work/socket_fail_once"

# Open() always looks in /tmp last; a real Discord socket there would spoil the failure cases.
if ls /tmp/discord-ipc-* >/dev/null 2>&1; then
    echo "skip  socket fail test: /tmp has discord-ipc-* (a real Discord socket)"
    exit 0
fi

empty="$work/empty"
mkdir -p "$empty"
fail() { echo "FAIL: $1"; exit 1; }

# A stand-in server in the folder: bind and leave (stale), accept and close (empty), answer
# with a non-handshake frame (taken), or answer with a CLOSE frame (Discord refused it).
start_server() {
    local path=$1 kind=$2
    python3 - "$path" "$kind" <<'PY' >/dev/null 2>&1 &
import socket, struct, sys
path, kind = sys.argv[1], sys.argv[2]
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.bind(path)
s.listen(1)
if kind == "stale":
    s.close()
    sys.exit(0)
conn, _ = s.accept()
if kind == "empty":
    conn.close()
elif kind == "taken":
    head = conn.recv(8)
    if len(head) == 8:
        n = struct.unpack("<II", head)[1]
        conn.recv(n)
    body = b'{"cmd":"NOPE"}'
    conn.sendall(struct.pack("<II", 5, len(body)) + body)
elif kind == "closed":
    head = conn.recv(8)
    if len(head) == 8:
        n = struct.unpack("<II", head)[1]
        conn.recv(n)
    body = b'{"code":4000,"message":"Invalid Client ID"}'
    conn.sendall(struct.pack("<II", 2, len(body)) + body)
conn.close()
s.close()
PY
}

# Each emitted line is also put in a game log for the doctor, which must name the same
# problem and print its fix: the log text and the doctor must agree.
run_case() {
    local name=$1 want=$2 kind=$3 fix=$4
    local dir="$work/xdg-$name" log="$work/$name.log"
    mkdir -p "$dir"
    [ "$name" = "nosocket" ] || start_server "$dir/discord-ipc-0" "$name"
    sleep 0.4
    XDG_RUNTIME_DIR="$dir" TMPDIR="$empty" TMP="$empty" TEMP="$empty" \
        "$work/socket_fail" > "$log" 2>&1 || true
    grep -Fq "discord: cannot connect: $want" "$log" || {
        echo "FAIL: $name: wanted a line with: $want"
        sed -n '1,5p' "$log"
        exit 1
    }
    [ "$(grep -c '^discord: cannot connect:' "$log")" -eq 1 ] || fail "$name: the line was not written exactly once"
    doc_data="$work/doctor-data"
    mkdir -p "$doc_data/saves" "$doc_data/logs"
    printf 'discord = 1\n' > "$doc_data/saves/mods.txt"
    cp "$log" "$doc_data/logs/d3.log"
    doc_out=$("$root/tools/doctor.sh" "$doc_data")
    printf '%s\n' "$doc_out" | grep -Fq "log: $kind" || {
        echo "FAIL: $name: doctor log state is not: $kind"
        printf '%s\n' "$doc_out" | sed -n '/Discord log check:/,/^$/p'
        exit 1
    }
    printf '%s\n' "$doc_out" | grep -Fq "Fix: $fix" || {
        echo "FAIL: $name: doctor fix does not start: $fix"
        printf '%s\n' "$doc_out" | sed -n '/Discord log check:/,/^$/p'
        exit 1
    }
    echo "ok   $name: $(grep '^discord: cannot connect:' "$log" | cut -c1-70)..."
}

run_case nosocket "no Discord socket found (is Discord open?)" \
    "no Discord socket" "Discord is closed or has no socket"
run_case stale "the Discord socket refused the connection (stale socket file)" \
    "Discord refused connection" "The Discord socket refused the connection"
run_case empty "the Discord socket gave no answer (empty reply)" \
    "Discord socket empty" "The Discord socket gave no answer"
run_case taken "the Discord socket is taken or busy" \
    "Discord socket taken" "Another program may hold the Discord socket"
run_case closed 'Discord closed the handshake: {"code":4000,"message":"Invalid Client ID"}' \
    "Discord refused handshake" "Discord refused the game's connection"

# The same failure over several retries is written once, not once per retry.
once_dir="$work/xdg-once"
mkdir -p "$once_dir"
XDG_RUNTIME_DIR="$once_dir" TMPDIR="$empty" TMP="$empty" TEMP="$empty" SOCKET_FAIL_MS=3500 \
    "$work/socket_fail_once" > "$work/once.log" 2>&1 || true
[ "$(grep -c '^discord: cannot connect: no Discord socket found' "$work/once.log")" -eq 1 ] || {
    echo "FAIL: once: the same failure was not written exactly once over several retries"
    sed -n '1,5p' "$work/once.log"
    exit 1
}
echo "ok   once: the same failure over retries is written once"
echo "socket fail test: all checks passed"
