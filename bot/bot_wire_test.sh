#!/usr/bin/env bash
# Runs the bot against a stand-in Discord, in two sessions, and reads every answer.
#
#   555  everyone: a card with no app id, a card with the mod's app id, no other game
#   556  after Arno leaves: his card is gone
#   557  after the bot is removed from that server: nobody
#   558  after a reconnect and a member who left while offline: he is still gone
#   559  /online after a reconnect: the server that is gone is not listed
#   560  /help: the command list
#
#   ./bot_wire_test.sh
set -euo pipefail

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
sheet_key = test
state_file = $work/board_state.json
EOF

# A version 1 sheet for Tide first, then a version 2 sheet later. The two /player
# commands must show each one.
SHEET='{"v":1,"user":"2","hero":"Kadala","damage":4270000,"toughness":31000000,"healing":120000,"mainstat":21400,"items":[{"slot":"Head","name":"Mask of the Searing Sky"},{"slot":"Right Hand","name":"The Furnace"}]}'
SHEET2='{"v":2,"user":"2","hero":"Kadala","damage":4270000,"toughness":31000000,"healing":120000,"mainstat":21400,"class":"Barbarian","level":70,"paragon":812,"hardcore":true,"season":34,"played_seconds":3661,"deaths":42,"currency":{"gold":123456789,"blood_shards":1200},"session":{"monsters":100,"elites":5,"gold":50000},"stats":{"attack_speed":1.8,"crit_chance":55.0,"crit_damage":480.0,"cooldown_reduction":35.0,"area_damage":80.0,"life":650000,"armor":9000,"all_resist":1200},"skills":{"active":[{"name":"Bone Spear","rune":"Blood Spear"},{"name":"Skeletal Mage","rune":"Gift of Death"}],"passive":["Stand Alone","Final Service"]},"items":[{"slot":"Head","name":"Mask of the Searing Sky","quality":70,"ancient":true},{"slot":"Right Hand","name":"The Furnace","primal":true}]}'
BIG=$(python3 -c 'print("{\"v\":2,\"user\":\"2\",\"hero\":\"" + "x" * 17000 + "\"}")')
( sleep 4
  curl -s -o /dev/null -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: test' -H 'Content-Type: application/json' -d "$SHEET"
  # While the bot runs: no key, a body it cannot read, a body over 16 KB, and GET.
  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -d "$SHEET" > "$work/code_nokey"
  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: test' -d '{"v":1,"user":"nobody"}' > "$work/code_bad"
  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: test' -H 'Content-Type: application/json' -d "$BIG" > "$work/code_big"
  curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8767/sheet > "$work/code_get"
  # Later, after the version 1 /player answer and well before the version 2 one:
  # post the version 2 sheet.
  sleep 10.5
  curl -s -o /dev/null -w '%{http_code}' -X POST http://127.0.0.1:8767/sheet \
    -H 'X-Sheet-Key: test' -H 'Content-Type: application/json' -d "$SHEET2" > "$work/code_v2" ) &
writer=$!

# -u PORT: a PORT in this shell would win over bot.txt, and the test picks its own port.
env -u PORT timeout 40 python3 "$here/board.py" --config "$work/bot.txt" > "$work/bot.log" 2>&1 || true

fail() { echo "FAIL: $1"; echo "--- fake ---"; cat "$work/fake.log"; echo "--- bot ---"; cat "$work/bot.log"; exit 1; }
line() { grep -F "CALLBACK $1 " "$work/fake.log" || true; }
flags() { line "$1" | sed -n 's/.*flags=\([0-9]*\).*/\1/p'; }
must() { local id=$1 text=$2 why=$3; local l; l=$(line "$id"); [ -n "$l" ] || fail "answer $id is missing"; echo "$l" | grep -qF "$text" || fail "$why"; }
# `if` and not `&&`: a missing text is the good case, and must not end the script
# with a failure under set -e.
must_not() { local id=$1 text=$2 why=$3; local l; l=$(line "$id"); [ -n "$l" ] || fail "answer $id is missing"; if echo "$l" | grep -qF "$text"; then fail "$why"; fi; }

stamp=$(sha256sum "$here/board.py" | cut -c1-12)
grep -q "^board: build $stamp$" "$work/bot.log" || fail "the startup log did not show the build stamp $stamp"
grep -q 'IDENTIFY intents=259' "$work/fake.log" || fail "the bot did not ask for the three intents"
grep -q 'are ready in server 10' "$work/bot.log" || fail "the bot did not register the commands"
grep -q 'COMMANDS board,online,presence,who,player,me,top,ranks,ping,invite,help' "$work/fake.log" || fail "the command list is wrong"
grep -q 'first presence for' "$work/bot.log" || fail "the log did not print the first presence of a member"
grep -q 'sheet endpoint on' "$work/bot.log" || fail "the sheet endpoint did not start"
grep -q 'SESSION 2' "$work/fake.log" || fail "the bot never reconnected"
grep -q 'the connection closed (code 1006)' "$work/bot.log" || fail "the aborted connection did not look like a lost network"
grep -q 'HEARTBEAT session 1' "$work/fake.log" || fail "the bot sent no heartbeat in session 1"
grep -q 'HEARTBEAT session 2' "$work/fake.log" || fail "the bot sent no heartbeat after the reconnect"
# The old connection's heartbeat must stop with it: no unhandled task error in the log.
if grep -qE 'Traceback|Task exception was never retrieved|ClientConnectionResetError' "$work/bot.log"; then
  fail "a closed connection left a heartbeat error in the log"
fi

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
[ "$(flags 555)" = "0" ] || fail "/board must be visible in the channel"
[ "$(flags 561)" = "64" ] || fail "/presence must be private"

# the newer commands, on the same live data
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

# one bad option must not take the bot down: it answers, and the next command works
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
grep -q 'the first sheet for 2: Kadala, 2 items' "$work/bot.log" || fail "the endpoint did not log the sheet"
grep -q '"name":"Tide"' "$work/board_state.json" || fail "the saved ranks file did not keep Tide"
must 576 'Hardcore ranks' "/ranks did not show the hardcore board"
must 576 'Tide' "/ranks hardcore lost Tide"
must_not 576 'Arno' "/ranks hardcore included a softcore player"
[ "$(flags 576)" = "64" ] || fail "/ranks must be quiet by default"
must 577 'Softcore ranks' "/ranks did not show the softcore board"
must 577 'Kit' "/ranks softcore did not keep the other server's player"
must 577 'Arno' "/ranks softcore did not keep Arno"
must_not 577 'Tide' "/ranks softcore included a hardcore player"
# The version 2 sheet replaces the version 1 sheet for the same member.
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
# The endpoint takes a sheet only with the key, only a sheet it can read, and at most 16 KB.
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
# keepalive: at least two steps, each with a log line and one request with the token
[ "$(grep -c 'KEEPALIVE token' "$work/fake.log" || true)" -ge 2 ] || fail "fewer than two keepalive steps"
grep -q 'board: keepalive, up ' "$work/bot.log" || fail "the keepalive line has no uptime"
# and never a message edit
if grep -q 'PATCH' "$work/fake.log"; then fail "the bot edited a message; it must not"; fi
# silence: no message in a channel, and no call the test did not plan
if grep -qE 'UNEXPECTED (POST|PATCH|PUT|DELETE) /channels' "$work/fake.log"; then
  fail "the bot wrote to a channel; it must stay silent"
fi
if grep -q 'UNEXPECTED' "$work/fake.log"; then fail "the bot made a call it must not make"; fi

echo "bot wire test: ok, two sessions, twenty-four answers, eleven commands, saved cross-server hardcore and softcore ranks, sheet status, build stamp, keepalive, heartbeat quiet across a reconnect, silent, private answers private, one bad option survived, leave and removal handled, status set, sheet endpoint keyed and 16 KB capped, player embeds v1 and v2 with class colour, stats, skills, gear marks and progress, no edits"
