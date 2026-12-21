#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
src="$root/src/recomp/src"
if [ ! -d "$src" ] && [ -d "$root/src/host" ]; then
    src="$root/src"
fi
work=$(mktemp -d)
server=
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
if [ ! -f "$src/host/sheet_post.h" ] || [ ! -f "$src/host/sheet_json.h" ]; then
    echo "usage: $0 <path to NSD3Recomp's src/recomp, after the drop>"
    exit 2
fi
if [ -f "$src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$src/host" -I "$src/compat")
elif [ -n "${D3RPC_UPSTREAM:-}" ] && [ -f "$D3RPC_UPSTREAM/src/compat/d3_mod_settings.h" ]; then
    compat_flags=(-I "$src/host" -I "$D3RPC_UPSTREAM/src/host" -I "$D3RPC_UPSTREAM/src/compat")
else
    if [ "${D3RPC_REQUIRE_UPSTREAM:-0}" = "1" ]; then
        echo "FAIL: sheet send test needs upstream compat/d3_mod_settings.h (set D3RPC_UPSTREAM)"
        exit 1
    fi
    echo "skip: no compat/d3_mod_settings.h (set D3RPC_UPSTREAM)"
    exit 0
fi

g++ -std=c++17 -Wall -Wextra -pthread \
    "${compat_flags[@]}" \
    "$here/sheet_send_test.cpp" -o "$work/sheet_send_test" -ldl
"$work/sheet_send_test" --parse

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=localhost \
    -addext subjectAltName=DNS:localhost \
    -keyout "$work/key.pem" -out "$work/cert.pem" > /dev/null 2>&1

start_server()
{
    python3 "$here/fake-sheet.py" --cert "$work/cert.pem" --key "$work/key.pem" \
        --port-file "$1" --log "$2" --seconds 15 > "$work/server.log" 2>&1 &
    server=$!
    for _ in $(seq 1 50); do
        if [ -s "$1" ]; then
            return 0
        fi
        sleep 0.1
    done
    echo "FAIL: the stand-in server did not start"
    sed -n '1,20p' "$work/server.log"
    exit 1
}

stop_server()
{
    kill "$server" 2>/dev/null || true
    wait "$server" 2>/dev/null || true
    server=
}

check_sheet_off()
{
    local log=$1 label=$2
    if ! grep -Fqx "sheet: sheet is off (needs sheet_url and sheet_key in mods.txt)" "$log"; then
        echo "FAIL: no sheet-off log line with $label"
        sed -n '1,5p' "$log"
        exit 1
    fi
    if [ "$(grep -c 'sheet is off' "$log" || true)" -ne 1 ]; then
        echo "FAIL: the sheet-off log line repeats with $label"
        sed -n '1,5p' "$log"
        exit 1
    fi
}

start_server "$work/port1" "$work/log1"
port=$(cat "$work/port1")
TEST_SHEET_URL="https://localhost:$port/sheet" TEST_SHEET_KEY="test-key-123" \
    TEST_SHEET_WAIT=2 TEST_SHEET_CLEAR=1 SSL_CERT_FILE="$work/cert.pem" "$work/sheet_send_test"
stop_server
python3 - "$work/log1" <<'PY'
import hashlib
import hmac
import json
import sys

requests = [json.loads(line) for line in open(sys.argv[1], encoding="utf-8") if line.strip()]
bad = []
key = "test-key-123"

def signed_problem(request):
    headers = request["headers"]
    stamp = headers.get("x-sheet-time", "")
    signature = headers.get("x-sheet-signature", "")
    if not stamp.isdigit():
        return "X-Sheet-Time is %r" % stamp
    expected = hmac.new(key.encode("utf-8"), (stamp + "\n").encode("ascii") +
                        request["body"].encode("utf-8"), hashlib.sha256).hexdigest()
    if signature != expected:
        return "X-Sheet-Signature is %r, wanted %r" % (signature, expected)
    return ""

if len(requests) != 2:
    bad.append("wanted the sheet and the clear, got %d request(s)" % len(requests))
for at, request in enumerate(requests):
    problem = signed_problem(request)
    if problem:
        bad.append("request %d: %s" % (at + 1, problem))
    if request["method"] != "POST":
        bad.append("request %d method is %r" % (at + 1, request["method"]))
    if request["path"] != "/sheet":
        bad.append("request %d path is %r" % (at + 1, request["path"]))
    if request["headers"].get("x-sheet-key") != key:
        bad.append("request %d X-Sheet-Key is %r" % (at + 1, request["headers"].get("x-sheet-key")))
request = requests[0] if requests else {}
if request:
    headers = request["headers"]
    if headers.get("content-type") != "application/json":
        bad.append("Content-Type is %r" % headers.get("content-type"))
    try:
        body = json.loads(request["body"])
    except ValueError:
        body = None
        bad.append("the body is not JSON: %r" % request["body"][:120])
    if body is not None:
        if body.get("v") != 2:
            bad.append("version is %r" % body.get("v"))
        if body.get("user") != "246810121416182022":
            bad.append("user is %r" % body.get("user"))
        if body.get("hero") != "Sonya":
            bad.append("hero is %r" % body.get("hero"))
        if [body.get("damage"), body.get("toughness"), body.get("healing"), body.get("mainstat")] != [123456, 7890, 4321, 999]:
            bad.append("the four numbers are %r, %r, %r, %r" % (body.get("damage"), body.get("toughness"), body.get("healing"), body.get("mainstat")))
        if [body.get("class"), body.get("level"), body.get("paragon"), body.get("hardcore"), body.get("season"), body.get("played_seconds")] != ["Barbarian", 70, 812, True, 34, 123456]:
            bad.append("the v2 hero fields are %r" % [body.get(k) for k in ("class", "level", "paragon", "hardcore", "season", "played_seconds")])
        if [body.get("rift_tier"), body.get("rift_progress")] != [120, 63]:
            bad.append("the rift fields are %r, %r" % (body.get("rift_tier"), body.get("rift_progress")))
        if "deaths" in body:
            bad.append("deaths is sent without a confirmed counter")
        if body.get("currency") != {"gold": 123456789, "blood_shards": 1200}:
            bad.append("currency is %r" % body.get("currency"))
        if body.get("session") != {"monsters": 100, "elites": 5, "gold": 50000}:
            bad.append("session is %r" % body.get("session"))
        if "party" in body:
            bad.append("party names are sent: %r" % body.get("party"))
        if body.get("stats") != {"attack_speed": 1.8, "crit_chance": 55.0, "crit_damage": 480.0, "cooldown_reduction": 35.0, "area_damage": 80.0, "life": 650000, "armor": 9000, "all_resist": 1200}:
            bad.append("stats are %r" % body.get("stats"))
        if body.get("skills") != {"active": [{"name": "Bash", "rune": "Punish"}], "passive": ["Ruthless"]}:
            bad.append("skills are %r" % body.get("skills"))
        items = body.get("items", [])
        if len(items) != 13:
            bad.append("the sheet has %d items" % len(items))
        if items and items[0] != {"slot": "Head", "name": "Skull Grasp", "quality": 9, "ancient": True, "primal": True}:
            bad.append("the first item is %r" % (items[0] if items else None))
        if len(items) > 1 and items[1].get("ancient") is not False:
            bad.append("the second item is %r" % items[1])
        if len(request["body"].encode("utf-8")) > 16384:
            bad.append("the body is over the 16 KB cap")
if len(requests) >= 2:
    try:
        clear_body = json.loads(requests[1]["body"])
    except ValueError:
        clear_body = None
        bad.append("the clear body is not JSON: %r" % requests[1]["body"][:120])
    if clear_body is not None and clear_body != {"v": 2, "user": "246810121416182022", "clear": True}:
        bad.append("the clear body is %r" % clear_body)
if bad:
    print("FAIL: " + "; ".join(bad))
    sys.exit(1)
print("sheet send test: ok, one signed POST of the 13-item sheet and one signed clear")
PY

openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=otherhost \
    -addext subjectAltName=DNS:otherhost \
    -keyout "$work/wrong.key" -out "$work/wrong.pem" > /dev/null 2>&1
python3 "$here/fake-sheet.py" --cert "$work/wrong.pem" --key "$work/wrong.key" \
    --port-file "$work/port4" --log "$work/log4" --seconds 15 > "$work/server4.log" 2>&1 &
server=$!
for _ in $(seq 1 50); do
    if [ -s "$work/port4" ]; then
        break
    fi
    sleep 0.1
done
port=$(cat "$work/port4")

TEST_SHEET_URL="https://localhost:$port/sheet" TEST_SHEET_KEY="test-key-123" \
    TEST_SHEET_WAIT=7 SSL_CERT_FILE="$work/wrong.pem" "$work/sheet_send_test" 2> "$work/client4.log"
stop_server
if [ -s "$work/log4" ]; then
    echo "FAIL: a request went out to a certificate for another host"
    exit 1
fi
if ! grep -q "did not check out" "$work/client4.log"; then
    echo "FAIL: the wrong-host certificate was not named in the log"
    sed -n '1,5p' "$work/client4.log"
    exit 1
fi

start_server "$work/port2" "$work/log2"
port=$(cat "$work/port2")
TEST_SHEET_URL="https://localhost:$port/sheet" TEST_SHEET_KEY="" \
    TEST_SHEET_WAIT=2 SSL_CERT_FILE="$work/cert.pem" "$work/sheet_send_test" 2> "$work/client2.log"
stop_server
if [ -s "$work/log2" ]; then
    echo "FAIL: a request went out with no sheet_key"
    exit 1
fi
check_sheet_off "$work/client2.log" "no sheet_key"

start_server "$work/port3" "$work/log3"
port=$(cat "$work/port3")
TEST_SHEET_URL="" TEST_SHEET_KEY="test-key-123" \
    TEST_SHEET_WAIT=2 SSL_CERT_FILE="$work/cert.pem" "$work/sheet_send_test" 2> "$work/client3.log"
stop_server
if [ -s "$work/log3" ]; then
    echo "FAIL: a request went out with no sheet_url"
    exit 1
fi
check_sheet_off "$work/client3.log" "no sheet_url"

start_server "$work/port5" "$work/log5"
port=$(cat "$work/port5")
TEST_SHEET_URL="https://localhost:$port/sheet" TEST_SHEET_KEY="test-key-123" \
    TEST_SHEET_ENABLED=0 TEST_SHEET_WAIT=2 SSL_CERT_FILE="$work/cert.pem" \
    "$work/sheet_send_test" 2> "$work/client5.log"
stop_server
if [ -s "$work/log5" ]; then
    echo "FAIL: a request went out with sheet_enabled = 0"
    exit 1
fi
if ! grep -Fqx "sheet: sheet is off (sheet_enabled is 0 in mods.txt)" "$work/client5.log"; then
    echo "FAIL: no sheet_enabled off log line"
    sed -n '1,5p' "$work/client5.log"
    exit 1
fi
if [ "$(grep -c 'sheet is off' "$work/client5.log" || true)" -ne 1 ]; then
    echo "FAIL: the sheet_enabled off log line repeats"
    sed -n '1,5p' "$work/client5.log"
    exit 1
fi

echo "sheet send test: ok, nothing is sent without the address and the key or with sheet_enabled = 0, and the log says the sheet is off"
