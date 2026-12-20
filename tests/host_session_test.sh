#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
src="$root/src/recomp/src"
if [ ! -d "$src" ] && [ -d "$root/src/mods" ]; then
    src="$root/src"
fi
work=$(mktemp -d)
server=""
cleanup()
{
    if [ -n "$server" ]; then
        kill "$server" 2>/dev/null || true
        wait "$server" 2>/dev/null || true
    fi
    rm -rf "$work"
}
trap cleanup EXIT

for tool in openssl python3; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        if [ "${D3RPC_REQUIRE_TOOLS:-0}" = "1" ]; then
            echo "FAIL: no $tool here"
            exit 1
        fi
        echo "skip: no $tool here"
        exit 0
    fi
done
if [ ! -f "$src/mods/host_session.cpp" ] || [ ! -f "$src/host/sheet_post.h" ]; then
    echo "usage: $0 <path to NSD3Recomp's src/recomp, after the drop>"
    exit 2
fi

mkdir -p "$work/stub" "$work/compat"
cat > "$work/compat/d3_mod_settings.h" <<'EOF'
#ifndef D3_MOD_SETTINGS_H
#define D3_MOD_SETTINGS_H
#ifdef __cplusplus
extern "C" {
#endif
const char * d3_mod_str(const char * name);
int d3_mod_on(const char * name);
#ifdef __cplusplus
}
#endif
#endif
EOF

g++ -std=c++17 -Wall -Wextra -pthread -DD3_HOST_SESSION_HEARTBEAT_SECONDS=1 \
    -I "$src/host" -I "$src/mods" -I "$work/stub" \
    "$here/host_session_test.cpp" "$src/mods/host_session.cpp" -o "$work/host_session_test" -ldl

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=localhost \
    -addext subjectAltName=DNS:localhost \
    -keyout "$work/key.pem" -out "$work/cert.pem" > /dev/null 2>&1

python3 "$here/fake-sheet.py" --host --cert "$work/cert.pem" --key "$work/key.pem" \
    --port-file "$work/port" --log "$work/requests.log" --seconds 20 > "$work/server.log" 2>&1 &
server=$!
for _ in $(seq 1 50); do
    if [ -s "$work/port" ]; then
        break
    fi
    sleep 0.1
done
if [ ! -s "$work/port" ]; then
    echo "FAIL: the host stand-in did not start"
    sed -n '1,20p' "$work/server.log"
    exit 1
fi
port=$(cat "$work/port")

TEST_HOST_URL="https://localhost:$port/" TEST_HOST_KEY="host-key-test" \
    TEST_DISCORD_USER="246810121416182022" SSL_CERT_FILE="$work/cert.pem" \
    "$work/host_session_test" > "$work/client.out" 2> "$work/client.log"
stop_server()
{
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    server=""
}
stop_server

if grep -Eq '246810121416182022|upnp-ok|fp-host' "$work/client.log"; then
    echo "FAIL: the client log contains private host data"
    cat "$work/client.log"
    exit 1
fi

python3 - "$work/requests.log" <<'PY'
import hashlib
import hmac
import json
import sys

requests = []
for line in open(sys.argv[1], encoding="utf-8"):
    if line.strip():
        requests.append(json.loads(line))
problems = []
key = "host-key-test"
starts = []
heartbeats = []
stops = []
joins = []
for request in requests:
    path = request["path"]
    headers = request["headers"]
    if path in ("/host/start", "/host/heartbeat", "/host/stop"):
        stamp = headers.get("x-host-time", "")
        signature = headers.get("x-host-signature", "")
        if headers.get("x-host-key") != key:
            problems.append("%s has the wrong X-Host-Key" % path)
        if not stamp.isdigit():
            problems.append("%s has a bad X-Host-Time" % path)
            continue
        expected = hmac.new(key.encode("utf-8"), (stamp + "\n").encode("ascii") +
                            request["body"].encode("utf-8"), hashlib.sha256).hexdigest()
        if signature != expected:
            problems.append("%s has a bad X-Host-Signature" % path)
    elif path == "/host/join":
        if "x-host-key" in headers or "x-host-time" in headers or "x-host-signature" in headers:
            problems.append("/host/join must not send the host key or signature")
    if path == "/host/start":
        starts.append(json.loads(request["body"]))
    elif path == "/host/heartbeat":
        heartbeats.append(json.loads(request["body"]))
    elif path == "/host/stop":
        stops.append(json.loads(request["body"]))
    elif path == "/host/join":
        joins.append(json.loads(request["body"]))
OWNER = "b7ce872da9424b9a41a1c2fe53be11a691b45d1641b13ff3e48a8acca2dd9bb3"
if len(starts) != 4:
    problems.append("wanted 4 starts, got %d" % len(starts))
if len(stops) != 4:
    problems.append("wanted 4 stops, got %d" % len(stops))
if not heartbeats:
    problems.append("the heartbeat thread sent nothing")
if len(joins) != 6:
    problems.append("wanted 6 join requests, got %d" % len(joins))
if starts:
    first = starts[0]
    want = {
        "owner": OWNER,
        "name": "My Host",
        "address": "192.0.2.5",
        "port": 6112,
        "key": "server-key",
        "fingerprint": "fp-host",
        "invites": True,
    }
    if first != want:
        problems.append("first start body is %r" % (first,))
for start in starts:
    if "user" in start or "upnp" in start or start.get("owner") != OWNER:
        problems.append("start body has a legacy field or wrong owner: %r" % (start,))
if len(starts) > 1:
    second = starts[1]
    if second.get("invites") is not False or "passcode" in second:
        problems.append("invites-off start body is %r" % (second,))
if len(starts) > 2:
    third = starts[2]
    if third.get("invites") is not True or third.get("passcode") != "pw":
        problems.append("passcode-on start body is %r" % (third,))
if len(starts) > 3:
    fourth = starts[3]
    if fourth.get("invites") is not True or "passcode" in fourth:
        problems.append("passcode-off start body is %r" % (fourth,))
if heartbeats:
    if heartbeats[0].get("session") != "sess-1" or heartbeats[0].get("owner") != OWNER:
        problems.append("heartbeat body is %r" % (heartbeats[0],))
for beat in heartbeats:
    if "user" in beat or "upnp" in beat:
        problems.append("heartbeat has a legacy field: %r" % (beat,))
for stop in stops:
    if stop.get("owner") != OWNER or "user" in stop or "upnp" in stop:
        problems.append("stop body is %r" % (stop,))
if joins:
    if joins[0].get("code") != "GOOD" or joins[0].get("owner") != OWNER or "user" in joins[0]:
        problems.append("good join body is %r" % (joins[0],))
    if joins[1].get("code") != "NOPW" or joins[1].get("owner") != OWNER:
        problems.append("no-passcode join body is %r" % (joins[1],))
    if joins[2].get("code") != "NOPE" or joins[2].get("owner") != OWNER:
        problems.append("unknown join body is %r" % (joins[2],))
    if joins[3].get("code") != "BAD" or joins[3].get("owner") != OWNER:
        problems.append("bad-details join body is %r" % (joins[3],))
    if joins[4].get("code") != "NOFP" or joins[4].get("owner") != OWNER:
        problems.append("missing-fingerprint join body is %r" % (joins[4],))
    if joins[5].get("code") != "OFF" or joins[5].get("owner") != OWNER:
        problems.append("invites-off join body is %r" % (joins[5],))
if problems:
    print("FAIL: " + "; ".join(problems))
    sys.exit(1)
print("host session test: ok, signed start/heartbeat/stop and guest join")
PY
