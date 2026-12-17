#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
src="$root/src/recomp/src"
if [ ! -f "$src/host/d3rpc_discord.inc" ]; then
    echo "socket fail test: no D3RPC Discord source in $src"
    exit 2
fi
if [ -f "$src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$src/compat")
elif [ -n "${D3RPC_UPSTREAM:-}" ] && [ -f "$D3RPC_UPSTREAM/src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$D3RPC_UPSTREAM/src/host" -I "$D3RPC_UPSTREAM/src/compat")
else
    if [ "${D3RPC_REQUIRE_UPSTREAM:-0}" = "1" ]; then
        echo "FAIL: socket fail test needs upstream compat/d3_mod_settings.h (set D3RPC_UPSTREAM)"
        exit 1
    fi
    echo "skip  socket fail test: no compat/d3_mod_settings.h (set D3RPC_UPSTREAM)"
    exit 0
fi
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

g++ -std=c++17 -Wall -DD3_DISCORD_IDLE_SECONDS=1 -DD3_DISCORD_SEND_SECONDS=1 \
    -I "$src/host" "${compat_flags[@]}" \
    "$here/socket_fail.cpp" -x c++ "$src/host/d3rpc_discord.inc" -o "$work/socket_fail"

g++ -std=c++17 -Wall -DD3_DISCORD_IDLE_SECONDS=1 -DD3_DISCORD_SEND_SECONDS=1 \
    -DD3_DISCORD_RETRY_SECONDS=1 \
    -I "$src/host" "${compat_flags[@]}" \
    "$here/socket_fail.cpp" -x c++ "$src/host/d3rpc_discord.inc" -o "$work/socket_fail_once"

if ls /tmp/discord-ipc-* >/dev/null 2>&1; then
    echo "skip  socket fail test: /tmp has discord-ipc-* (a real Discord socket)"
    exit 0
fi

empty="$work/empty"
mkdir -p "$empty"
fail() { echo "FAIL: $1"; exit 1; }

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
