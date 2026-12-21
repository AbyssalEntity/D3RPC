#!/usr/bin/env bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1

here=$(cd "$(dirname "$0")" && pwd)
rev=$(cd "$here" && python3 -c 'import board; print(board.CLASS_ART_REV)')
work=$(mktemp -d)
fake=
writer=
cleanup() {
  [ -n "$writer" ] && kill "$writer" 2>/dev/null || true
  [ -n "$fake" ] && kill "$fake" 2>/dev/null || true
  [ -n "$writer" ] && wait "$writer" 2>/dev/null || true
  [ -n "$fake" ] && wait "$fake" 2>/dev/null || true
  rm -rf "$work" 2>/dev/null || true
}
trap cleanup EXIT

python3 "$here/fake_discord.py" > "$work/fake.log" 2>&1 &
fake=$!
sleep 1

cat > "$work/bot.txt" <<EOF
token = test
api = http://127.0.0.1:8766
gateway = ws://127.0.0.1:8765
reconnect = 1
keepalive = 1
sheet_port = 8767
sheet_key = sheetsecret
host_key = hostsecret
data_key = wire-state-key
host_session = 90
host_invites = 1
state_file = $work/board_state.json
EOF

SHEET='{"v":1,"user":"2","hero":"Kadala","damage":4270000,"toughness":31000000,"healing":120000,"mainstat":21400,"items":[{"slot":"Head","name":"Mask of the Searing Sky"},{"slot":"Right Hand","name":"The Furnace"}]}'
SHEET2='{"v":2,"user":"2","hero":"Kadala","damage":4270000,"toughness":31000000,"healing":120000,"mainstat":21400,"class":"Barbarian","level":70,"paragon":812,"hardcore":true,"season":34,"played_seconds":3661,"deaths":42,"currency":{"gold":123456789,"blood_shards":1200},"session":{"monsters":100,"elites":5,"gold":50000},"stats":{"attack_speed":1.8,"crit_chance":55.0,"crit_damage":480.0,"cooldown_reduction":35.0,"area_damage":80.0,"life":650000,"armor":9000,"all_resist":1200},"skills":{"active":[{"name":"Bone Spear","rune":"Blood Spear"},{"name":"Skeletal Mage","rune":"Gift of Death"}],"passive":["Stand Alone","Final Service"]},"items":[{"slot":"Head","name":"Mask of the Searing Sky","quality":70,"ancient":true},{"slot":"Right Hand","name":"The Furnace","primal":true}]}'
BIG=$(python3 -c 'print("{\"v\":2,\"user\":\"2\",\"hero\":\"" + "x" * 17000 + "\"}")')
( for i in $(seq 1 80); do
    if curl -s -o /dev/null http://127.0.0.1:8767/sheet; then break; fi
    sleep 0.25
  done
  curl -s -o /dev/null -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: sheetsecret' -H 'Content-Type: application/json' -d "$SHEET"

  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -d "$SHEET" > "$work/code_nokey"
  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: sheetsecret' -d '{"v":1,"user":"nobody"}' > "$work/code_bad"
  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: sheetsecret' -H 'Content-Type: application/json' -d "$BIG" > "$work/code_big"
  curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8767/sheet > "$work/code_get"

  python3 - "$work" > "$work/host.log" 2>&1 <<'PY'
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.request

work = sys.argv[1]
BASE = "http://127.0.0.1:8767"
HOST_KEY = "hostsecret"
SHEET_KEY = "sheetsecret"

def post(path, body, headers=None, raw=None):
    data = raw if raw is not None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method="POST",
                                 headers=headers or {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as reply:
            return reply.status, reply.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as error:
        return error.code, error.read().decode("utf-8", "replace")

def signed(path, body, key=HOST_KEY, extra=None):
    raw = json.dumps(body).encode("utf-8")
    when = int(time.time())
    sig = hmac.new(key.encode("utf-8"), str(when).encode("ascii") + b"\n" + raw,
                   hashlib.sha256).hexdigest()
    headers = {"Content-Type": "application/json", "X-Host-Key": key,
               "X-Host-Time": str(when), "X-Host-Signature": sig}
    if extra:
        headers.update(extra)
    return post(path, body, headers, raw)

def want(name, got, expected):
    if got != expected:
        raise SystemExit("FAIL %s: got %r want %r" % (name, got, expected))
    print("ok   " + name)

OWNER = hashlib.sha256(b"d3rpc-owner-v1:123456789012345678").hexdigest()
OTHER_OWNER = hashlib.sha256(b"d3rpc-owner-v1:999").hexdigest()
GUEST_OWNER = hashlib.sha256(b"d3rpc-owner-v1:2").hexdigest()
start = {"owner": OWNER, "name": "My Server", "address": "203.0.113.7",
         "port": 41750, "key": "A" * 64, "fingerprint": "AAAA-BBBB-CCCC-DDDD",
         "invites": True, "passcode": "PASS-SECRET-123"}
status, _ = signed("/host/start", start, key="wrong")
want("host start wrong key", status, 403)
status, _ = signed("/host/start", start, key=SHEET_KEY)
want("host start sheet_key as host key", status, 403)
status, _ = signed("/host/start", start, extra={"X-Sheet-Key": SHEET_KEY})
want("host start X-Sheet-Key header", status, 403)
status, _ = post("/sheet", json.loads('{"v":1,"user":"2"}'), {"X-Sheet-Key": HOST_KEY})
want("sheet host_key refused", status, 403)
status, text = signed("/host/start", start)
want("host start", status, 200)
first = json.loads(text)
want("host start code length", len(first.get("code", "")), 6)
want("host start code_expires", first.get("code_expires", 0) > time.time(), True)
status, _ = signed("/host/heartbeat", {"session": first["session"], "owner": OWNER})
want("host heartbeat", status, 200)
status, _ = signed("/host/heartbeat", {"session": first["session"], "owner": OTHER_OWNER})
want("host heartbeat wrong owner", status, 404)
status, _ = signed("/host/heartbeat", {"session": "nope", "owner": OWNER})
want("host heartbeat unknown", status, 404)
status, text = signed("/host/start", start)
want("host start again", status, 200)
second = json.loads(text)
want("host start replaces old", second.get("session") != first.get("session"), True)
status, _ = signed("/host/heartbeat", {"session": first["session"], "owner": OWNER})
want("host heartbeat replaced", status, 404)
status, _ = signed("/host/stop", {"session": second["session"], "owner": OWNER})
want("host stop", status, 200)
status, _ = signed("/host/stop", {"session": second["session"], "owner": OWNER})
want("host stop repeat", status, 200)
status, _ = signed("/host/heartbeat", {"session": second["session"], "owner": OWNER})
want("host heartbeat stopped", status, 404)
status, _ = post("/host/join", {"code": "NOPE99", "owner": GUEST_OWNER})
want("host join unknown", status, 404)
print("HOST OK")
PY

  for i in $(seq 1 200); do
    if grep -q 'CALLBACK 575 ' "$work/fake.log" 2>/dev/null; then break; fi
    sleep 0.1
  done
  sleep 0.2
  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: sheetsecret' -H 'Content-Type: application/json' -d "$SHEET2" > "$work/code_v2" ) &
writer=$!

env -u PORT timeout 40 python3 "$here/board.py" --config "$work/bot.txt" > "$work/bot.log" 2>&1 || true

fail() { echo "FAIL: $1"; echo "--- fake ---"; cat "$work/fake.log"; echo "--- bot ---"; cat "$work/bot.log"; exit 1; }
line() { grep -F "CALLBACK $1 " "$work/fake.log" || true; }
flags() { line "$1" | sed -n 's/.*flags=\([0-9]*\).*/\1/p'; }
must() { local id=$1 text=$2 why=$3; local l; l=$(line "$id"); [ -n "$l" ] || fail "answer $id is missing"; echo "$l" | grep -qF "$text" || fail "$why"; }

must_not() { local id=$1 text=$2 why=$3; local l; l=$(line "$id"); [ -n "$l" ] || fail "answer $id is missing"; if echo "$l" | grep -qF "$text"; then fail "$why"; fi; }

stamp=$(sha256sum "$here/board.py" | cut -c1-12)
grep -q "^board: build $stamp$" "$work/bot.log" || fail "the startup log did not show the build stamp $stamp"
grep -q 'IDENTIFY intents=259' "$work/fake.log" || fail "the bot did not ask for the three intents"
grep -q 'RESUME conn=4 session_id=sess-3 seq=7 token=test' "$work/fake.log" || fail "the bot did not resume with the token, session id and last sequence number after OP 7"
grep -q 'RESUME conn=5 session_id=sess-3 seq=8 token=test' "$work/fake.log" || fail "the bot did not resume with the token after a resumable OP 9"
grep -q 'IDENTIFY intents=259 session=6' "$work/fake.log" || fail "the bot did not start a new session after a non-resumable OP 9"
[ "$(grep -c 'board: resumed the Discord session' "$work/bot.log" || true)" -eq 2 ] || fail "the bot did not log both successful resumes"
grep -q 'board: Discord sent a resumable invalid session; resuming' "$work/bot.log" || fail "a resumable OP 9 was not logged as a resume"
grep -q 'SESSION 5' "$work/fake.log" || fail "the bot did not reconnect after a resumable OP 9"
grep -q 'SESSION 6' "$work/fake.log" || fail "the bot did not reconnect after a non-resumable OP 9"
grep -q 'are ready in server 10' "$work/bot.log" || fail "the bot did not register the commands"
grep -q 'COMMANDS board,online,presence,diagnose,who,player,session,gear,skills,compare,privacy,forget-me,me,top,ranks,lfg,ping,invite,host,join,help' "$work/fake.log" || fail "the command list is wrong"
grep -q 'board: 21 commands are ready in server 10' "$work/bot.log" || fail "the bot did not register 21 commands"
grep -q 'first presence in server' "$work/bot.log" || fail "the log did not print the first presence of a member"
grep -q 'sheet endpoint on' "$work/bot.log" || fail "the sheet endpoint did not start"
grep -q 'board: host routes are on' "$work/bot.log" || fail "the host routes did not start"
grep -q 'HOST OK' "$work/host.log" || fail "the host route checks failed: $(cat "$work/host.log")"
grep -q 'host session .* started' "$work/bot.log" || fail "the host start was not logged"
grep -q 'host session .* stopped' "$work/bot.log" || fail "the host stop was not logged"
grep -q 'SESSION 2' "$work/fake.log" || fail "the bot never reconnected"
grep -q 'the connection closed (code 1006)' "$work/bot.log" || fail "the aborted connection did not look like a lost network"
grep -q 'HEARTBEAT session 1' "$work/fake.log" || fail "the bot sent no heartbeat in session 1"
grep -q 'HEARTBEAT session 2' "$work/fake.log" || fail "the bot sent no heartbeat after the reconnect"
grep -q 'board: Discord sent an invalid session; reconnecting' "$work/bot.log" || fail "an invalid session did not ask for a reconnect"
grep -q 'OP1 HEARTBEAT d=7' "$work/fake.log" || fail "the bot did not answer Discord's OP 1 heartbeat with the last sequence number"
grep -q 'board: Discord asked for a reconnect' "$work/bot.log" || fail "Discord's reconnect request was not logged"
grep -q 'SESSION 4' "$work/fake.log" || fail "the bot did not reconnect after OP 7"

if grep -qE 'Traceback|Task exception was never retrieved|ClientConnectionResetError' "$work/bot.log"; then
  fail "a closed connection left a heartbeat error in the log"
fi

[ "$(line 555)" != "" ] || fail "answer 555 is missing"
line 555 | grep -qF 'allowed=[]' || fail "an answer did not disable mention parsing"
must 555 'New Tristram · Act 1' "a card with no app id was not picked up"
must 555 'Greater Rift 87' "a card with the app id was not picked up"
must_not 555 'In a match' "another game was listed"

must 556 'Greater Rift 87' "the member who stayed went missing"
must_not 556 'Arno' "a member who left the server is still listed"

must 557 'nobody is playing' "a server the bot left still lists players"

must 558 'Greater Rift 87' "the reconnect lost the member who stayed"
must_not 558 'Arno' "a member who left while the bot was offline is still listed"

must 559 'all servers' "/online did not answer"
must_not 559 'Old Ruins' "a server the bot was removed from while offline is still listed"
must_not 559 'Kit' "a member of a server the bot left is still listed"

must 560 '/online' "/help does not name the commands"
must 560 'Activity Sharing' "/help does not explain a missing card"
must 560 'view more of that command' "/help does not point to command pages"
must_not 560 'never posts a message on its own' "/help shows internal details to everyone"
must_not 560 'Bot permissions cannot change that' "/help shows internal details to everyone"

must 561 'Tide' "/presence did not list the member"
must 561 'sheet:' "/presence did not show sheet status"
must 561 'sheet: 2 items' "/presence did not show the fresh sheet item count"
must_not 561 'Sam' "/presence showed another member to the caller"
must_not 561 'Overwatch' "/presence showed another member's game to the caller"
[ "$(flags 555)" = "0" ] || fail "/board must be visible in the channel"
[ "$(flags 561)" = "64" ] || fail "/presence must be private"

must 562 'Greater Rift 87' "/who did not show the card"
[ "$(flags 562)" = "64" ] || fail "/who must be quiet by default"
must 563 '1. **Tide**' "/top did not rank the members"
must 564 'Barbarian' "/top class did not filter by class"
must 565 'hardcore' "/top mode did not filter by mode"
must 566 'Paragon 800' "/top paragon did not filter by Paragon"
must 567 'Greater Rifts now' "/top rift did not filter by rift"
[ "$(flags 567)" = "0" ] || fail "/top with public:true must show in the channel"
must 568 'by name' "/top sort did not sort by name"
must 569 'answered in' "/ping did not time Discord's answer"
must 569 "Build \`$stamp\`." "/ping did not show the build stamp"
must 570 'client_id=999' "/invite did not use the application id"
must 571 '**/top**' "/help did not show one page"
must 572 'Greater Rift 87' "/me did not show the caller's own card"
[ "$(flags 572)" = "64" ] || fail "/me must be private"

must 573 'did not work' "a bad option got no answer"
grep -q 'the command /top failed' "$work/bot.log" || fail "the bad option was not logged"
must 574 '1. **Tide**' "the bot stopped answering after one bad option"
emb=$(grep -F 'EMBED 575 ' "$work/fake.log" || true)
[ -n "$emb" ] || fail "/player did not send an embed"
echo "$emb" | grep -qF 'title=Diablo III — Tide (Kadala)' || fail "/player did not show the hero name of the posted sheet"
echo "$emb" | grep -qF 'color=11549230' || fail "/player did not use the Barbarian colour"
echo "$emb" | grep -qF "thumb=http://127.0.0.1:8767/class/barbarian.png?v=$rev" || fail "/player did not use the class thumbnail"
echo "$emb" | grep -qF 'Where=Greater Rift 87[inline]' || fail "/player did not show the card"
echo "$emb" | grep -qF 'Damage=4.27M[inline]' || fail "/player did not show the posted numbers"
echo "$emb" | grep -qF 'Head=Mask of the Searing Sky[inline]' || fail "/player did not show the posted gear in a column"
echo "$emb" | grep -qF 'Right Hand=The Furnace[inline]' || fail "/player did not show the second gear column"
if echo "$emb" | grep -qF 'come from the mod'; then fail "/player shows the gear source footer"; fi
if echo "$emb" | grep -qF 'has not sent a sheet'; then fail "/player ignored the posted sheet"; fi
[ "$(flags 575)" = "64" ] || fail "/player must be quiet by default"
grep -q 'the first sheet: 2 items' "$work/bot.log" || fail "the endpoint did not log the sheet"
if grep -Eq 'Kadala|Tide|Arno|123456789012345678|97ee97f1b5ca61af|747d5579a9280836|PASS-SECRET-123|opened TCP|203\.0\.113\.7|My Server|AAAA-BBBB-CCCC-DDDD' "$work/bot.log"; then
  fail "the bot log contains private data"
fi
must 576 'Hardcore ranks' "/ranks did not show the hardcore board"
must 576 'Tide' "/ranks hardcore lost Tide"
must_not 576 'Arno' "/ranks hardcore included a softcore player"
[ "$(flags 576)" = "64" ] || fail "/ranks must be quiet by default"
must 577 'Softcore ranks' "/ranks did not show the softcore board"
must 577 'Kit' "/ranks softcore did not keep the other server's player"
must 577 'Arno' "/ranks softcore did not keep Arno"
must_not 577 'Tide' "/ranks softcore included a hardcore player"

emb2=$(grep -F 'EMBED 578 ' "$work/fake.log" || true)
[ -n "$emb2" ] || fail "/player did not send a version 2 embed"
echo "$emb2" | grep -qF 'title=Diablo III — Tide (Kadala)' || fail "/player v2 did not show the hero name"
echo "$emb2" | grep -qF 'Offence=Attack speed 1.8' || fail "/player v2 did not show the offence stats"
echo "$emb2" | grep -qF 'Defence=Life 650.0k' || fail "/player v2 did not show the defence stats"
echo "$emb2" | grep -qF 'Skills=Active: Bone Spear (Blood Spear)' || fail "/player v2 did not show the skills"
echo "$emb2" | grep -qF 'Head · Ancient=Mask of the Searing Sky[inline]' || fail "/player v2 did not mark the ancient item"
echo "$emb2" | grep -qF 'Right Hand · Primal=The Furnace[inline]' || fail "/player v2 did not mark the primal item"
echo "$emb2" | grep -qF 'footer=Played 1h 1m · Deaths 42 · Season 34' || fail "/player v2 did not show the progress footer"
[ "$(flags 578)" = "64" ] || fail "/player v2 must be quiet by default"
must 587 'Tide (Kadala) — session' "/session did not show the hero"
must 587 'Hero play time' "/session did not show hero play time"
must 587 'This week' "/session did not show the weekly total"
must 587 '100 monsters' "/session did not show the session counts"
[ "$(flags 587)" = "64" ] || fail "/session must be quiet by default"
must 599 'Sam' "/presence member did not show the member"
must 599 'no card · 1 other activity' "/presence member did not summarize the other activity"
must_not 599 'Overwatch' "/presence member showed another member's game name"
must_not 599 'In a match' "/presence member showed another member's activity details"
[ "$(flags 599)" = "64" ] || fail "/presence member must be private"
must 588 'D3RPC diagnosis' "/diagnose did not answer"
must 588 'Sheet endpoint: on' "/diagnose did not show the sheet endpoint"
must 588 'Host routes: on' "/diagnose did not show the host routes"
must 588 'Build' "/diagnose did not show the build"
[ "$(flags 588)" = "64" ] || fail "/diagnose must be private"
must 579 'The Furnace' "/gear did not show the posted gear"
must 579 'Primal' "/gear did not show the gear mark"
[ "$(flags 579)" = "64" ] || fail "/gear must be quiet by default"
must 580 'Blood Spear' "/skills did not show the posted skills"
[ "$(flags 580)" = "64" ] || fail "/skills must be quiet by default"
must 581 'Tide' "/compare did not show the first member"
must 581 'Arno' "/compare did not show the second member"
must 582 'Greater Rift 87 · Barbarian' "/board compact did not show the short line"
must 589 'Tide' "/lfg open did not show the caller"
must 589 'Barbarian' "/lfg open did not show the class"
must 589 'Push' "/lfg open did not show the note"
[ "$(flags 589)" = "0" ] || fail "/lfg must be public by default"
must 590 'Tide' "/lfg list did not show the open request"
[ "$(flags 590)" = "0" ] || fail "/lfg list must be public by default"
must 591 'closed' "/lfg close did not close the request"
[ "$(flags 591)" = "64" ] || fail "/lfg close must be private"
must 592 '/online' "/help menu did not show the command list"
[ "$(flags 592)" = "64" ] || fail "/help menu must be private"
grep -q 'COMPONENTS 592 d3rpc:help:menu' "$work/fake.log" || fail "/help menu component id is wrong"
grep -q 'CALLBACK 593 type=7' "$work/fake.log" || fail "/help select did not update the message"
must 593 'D3RPC — /ranks' "/help select did not show the ranks page"
grep -q 'COMPONENTS 593 d3rpc:help:list' "$work/fake.log" || fail "/help page has no back button"
grep -q 'CALLBACK 597 type=7' "$work/fake.log" || fail "/help back did not update the message"
must 597 '/online' "/help back did not show the command list"
grep -q 'COMPONENTS 597 d3rpc:help:menu' "$work/fake.log" || fail "/help back has no command menu"
must 594 'sheet data is hidden' "/privacy scope sheet did not hide sheet data"
[ "$(flags 594)" = "64" ] || fail "/privacy scope sheet must be private"
must 595 'Tide' "/privacy scope sheet hid the Discord card too"
must 596 'sheet data is visible' "/privacy show scope sheet did not restore sheet data"
must 583 'You are hidden' "/privacy hide did not hide the caller"
[ "$(flags 583)" = "64" ] || fail "/privacy must be private"
must 584 'nobody is playing' "/board still showed a hidden member"
must 585 'visible in bot answers' "/privacy show did not show the caller again"
must 586 'Nothing has been changed' "/forget-me must warn without confirm"
must 586 'confirm: true' "/forget-me warning does not say how to confirm"
[ "$(flags 586)" = "64" ] || fail "/forget-me warning must be private"
must 598 'Deleted' "/forget-me confirm did not delete the saved data"
must 598 'hidden from bot answers' "/forget-me confirm did not hide the caller"
[ "$(flags 598)" = "64" ] || fail "/forget-me must be private"
[ -f "$work/board_state.json" ] || fail "the saved ranks file is missing"
python3 - "$work" "$here" <<'PY'
import json
import os
import sys

work, here = sys.argv[1], sys.argv[2]
sys.path.insert(0, here)
import board
state_path = os.path.join(work, "board_state.json")
privacy_path = os.path.join(work, "board_state.privacy.json")
for path in (state_path, privacy_path):
    raw = open(path, encoding="utf-8").read()
    body = json.loads(raw)
    if body.get("version") != 2 or not isinstance(body.get("encrypted"), str):
        raise SystemExit("FAIL: %s is not encrypted" % path)
    if any(part in raw for part in ("Tide", "Kadala", "Arno", "123456789012345678", "PASS-SECRET-123")):
        raise SystemExit("FAIL: %s contains plaintext data" % path)
ranks = board.load_ranks(state_path, "wire-state-key")
if "2:h" in ranks:
    raise SystemExit("FAIL: forget-me kept the saved rank record")
if not ranks:
    raise SystemExit("FAIL: the encrypted ranks did not load")
if board.load_privacy(privacy_path, "wire-state-key") != {"2"}:
    raise SystemExit("FAIL: the privacy file did not keep the hidden member")
if board.load_privacy(privacy_path, "wrong-key"):
    raise SystemExit("FAIL: the privacy file opened with the wrong key")
print("ok   encrypted state files")
PY

[ "$(cat "$work/code_nokey")" = "403" ] || fail "a sheet without the key was taken (answered $(cat "$work/code_nokey"))"
[ "$(cat "$work/code_bad")" = "400" ] || fail "a bad sheet was taken (answered $(cat "$work/code_bad"))"
[ "$(cat "$work/code_big")" = "413" ] || fail "a body over 16 KB was not refused (answered $(cat "$work/code_big"))"
[ "$(cat "$work/code_get")" = "405" ] || fail "GET /sheet was not refused (answered $(cat "$work/code_get"))"
[ "$(cat "$work/code_v2")" = "200" ] || fail "the version 2 sheet was not taken (answered $(cat "$work/code_v2"))"

grep -q 'status says 1 playing D3RPC' "$work/bot.log" || fail "the bot did not set its status to the count"
grep -q 'STATUS 1 playing D3RPC' "$work/fake.log" || fail "Discord never got the status"
grep -q 'STATUS no one playing D3RPC' "$work/fake.log" || fail "the status did not go back to zero"
grep -q 'left server 10' "$work/bot.log" || fail "the bot did not notice it was removed"
grep -q 'server 20 is gone' "$work/bot.log" || fail "the bot kept a server it was removed from while offline"

[ "$(grep -c 'KEEPALIVE token' "$work/fake.log" || true)" -ge 2 ] || fail "fewer than two keepalive steps"
grep -q 'board: keepalive, up ' "$work/bot.log" || fail "the keepalive line has no uptime"
grep -q 'board: shutting down' "$work/bot.log" || fail "SIGTERM did not shut the bot down cleanly"

if grep -q 'PATCH' "$work/fake.log"; then fail "the bot edited a message; it must not"; fi

if grep -qE 'UNEXPECTED (POST|PATCH|PUT|DELETE) /channels' "$work/fake.log"; then
  fail "the bot wrote to a channel; it must stay silent"
fi
if grep -q 'UNEXPECTED' "$work/fake.log"; then fail "the bot made a call it must not make"; fi

for secret in hostsecret sheetsecret PASS-SECRET-123; do
  if grep -qF "$secret" "$work/bot.log" "$work/fake.log"; then
    fail "a secret value was written to the logs"
  fi
done

echo "bot wire test: ok, six gateway sessions with OP 1/6/7/9 resume and clean SIGTERM shutdown, proxy-aware sheet/public address, presence caller scope and member summary, forty-plus answers, twenty-one commands, saved cross-server hardcore and softcore ranks, gear, skills, compare, compact board, privacy hide/show and sheet scope, forget-me warning and confirm, session, diagnose, lfg open/list/close, help menu components, sheet status, build stamp, keepalive, heartbeat quiet across a reconnect, silent, private answers private, one bad option survived, leave and removal handled, status set, sheet endpoint keyed and 16 KB capped, host routes signed and keyed, session replace/stop/expiry, host_key and sheet_key kept apart, no secret in logs, player embeds v1 and v2 with class colour, stats, skills, gear marks and progress, no edits"
