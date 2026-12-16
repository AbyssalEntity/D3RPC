#!/usr/bin/env bash
# Checks tools/doctor.sh on temporary data folders. No game files are touched.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)
doctor="$root/tools/doctor.sh"
work=$(mktemp -d "${TMPDIR:-/tmp}/d3rpc-doctor-test.XXXXXX")
trap 'rm -rf "$work"' EXIT

fail() { echo "FAIL: $1"; exit 1; }
ok() { echo "ok   $1"; }

# A folder with spaces, settings, a log, and all seven drop files.
data="$work/My Data Folder"
recomp="$work/My Game Folder"
mkdir -p "$data/saves" "$data/logs"
cat > "$data/saves/mods.txt" <<'EOF'
discord = 1
discord_app = 962491557716566056
discord_image = game
discord_act_images = 0
sheet_url = https://example.invalid/sheet
sheet_key = SENTINEL_KEY_7f3a9
EOF
cat > "$data/logs/d3.log" <<'EOF'
discord: connected
sheet: posted the sheet (HTTP 200)
debug: SENTINEL_KEY_7f3a9
EOF
for f in src/host/discord.cpp src/host/presence_activity.h src/host/sheet_json.h \
         src/host/sheet_post.h src/host/mod_settings.cpp src/mods/presence.cpp \
         src/compat/d3_mod_settings.h; do
    mkdir -p "$(dirname "$recomp/src/recomp/$f")"
    printf 'test %s\n' "$f" > "$recomp/src/recomp/$f"
done
before=$(sha256sum "$data/saves/mods.txt")

out=$("$doctor" "$data" "$recomp")
printf '%s\n' "$out" | grep -Fq "Data folder: $data" || fail "data folder path missing"
printf '%s\n' "$out" | grep -Fq "src/host/discord.cpp" || fail "drop file list missing"
printf '%s\n' "$out" | grep -Fq "discord: connected" || fail "discord log line missing"
printf '%s\n' "$out" | grep -Fq "sheet: posted the sheet (HTTP 200)" || fail "sheet log line missing"
printf '%s\n' "$out" | grep -Fq "sheet_key" || fail "masked sheet_key line missing"
case "$out" in *SENTINEL_KEY_7f3a9*) fail "doctor printed the sheet_key value" ;; esac
[ "$(printf '%s\n' "$out" | grep -c '^RESULT:')" -eq 1 ] || fail "RESULT line missing or repeated"
[ "$(sha256sum "$data/saves/mods.txt")" = "$before" ] || fail "doctor changed mods.txt"
printf '%s\n' "$out" | grep -Fq "State: connected" || fail "connected log state missing"
printf '%s\n' "$out" | grep -Fq "log: connected" || fail "connected RESULT state missing"
case "$out" in *"Fix:"*) fail "a connected log should not print a Fix line" ;; esac
ok "report, hashes, log lines, one RESULT line and hidden key"

# The log's newest Discord state names the problem and the doctor prints a Fix for it.
log_data="$work/Log Data"
mkdir -p "$log_data/saves" "$log_data/logs"
printf 'discord = 1\n' > "$log_data/saves/mods.txt"

# A connected line below a later failure must not hide the failure; a transient line after
# the failure must not hide it either.
printf '%s\n' \
    'discord: connected' \
    'discord: the connection closed; reconnecting' \
    'discord: cannot connect: the Discord socket refused the connection (stale socket file); quit and reopen Discord; trying again every 15 seconds' \
    > "$log_data/logs/d3.log"
out=$("$doctor" "$log_data")
printf '%s\n' "$out" | grep -Fq "State: Discord refused the connection" || fail "refused state missing"
printf '%s\n' "$out" | grep -Fq "Fix: The Discord socket refused the connection." || fail "refused fix missing"
printf '%s\n' "$out" | grep -Fq "Quit Discord fully (tray icon -> Quit) and open it again." || fail "refused fix does not say to quit and open Discord"
printf '%s\n' "$out" | grep -Fq "log: Discord refused connection" || fail "refused RESULT state missing"
ok "log: refused socket prints the restart/settings fix"

# Each other failure has its own state and fix.
check_fix() { # <log line> <state in RESULT> <fix part>
    printf '%s\n' "$1" > "$log_data/logs/d3.log"
    out=$("$doctor" "$log_data")
    printf '%s\n' "$out" | grep -Fq "log: $2" || fail "state '$2' missing for: $1"
    printf '%s\n' "$out" | grep -Fq "Fix: $3" || fail "fix '$3' missing for: $1"
}
check_fix "discord: cannot connect: the Discord socket is taken or busy (another program may hold it); restart Discord; trying again every 15 seconds" \
    "Discord socket taken" "Another program may hold the Discord socket"
check_fix "discord: cannot connect: the Discord socket gave no answer (empty reply); restart Discord; trying again every 15 seconds" \
    "Discord socket empty" "The Discord socket gave no answer"
check_fix "discord: cannot connect: Discord closed the handshake: {\"code\":4000,\"message\":\"Invalid Client ID\"}; check discord_app and restart Discord; trying again every 15 seconds" \
    "Discord refused handshake" "Discord refused the game's connection"
check_fix "discord: cannot connect: no Discord socket found (is Discord open?); trying again every 15 seconds" \
    "no Discord socket" "Discord is closed or has no socket"
# A log from an older build (no "cannot connect" line) still gets the no-socket fix.
check_fix "discord: Discord isn't running (or has no IPC socket); trying again every 15 seconds" \
    "no Discord socket" "Discord is closed or has no socket"
check_fix "discord: discord_app \"abc\" isn't an application id (a number)" \
    "discord_app bad" "Set discord_app in mods.txt"
ok "log: taken, empty, handshake, no socket and bad discord_app get fixes"

# A log with no Discord line at all: the game never got to Discord.
printf '%s\n' 'sheet: posted the sheet (HTTP 200)' > "$log_data/logs/d3.log"
out=$("$doctor" "$log_data")
printf '%s\n' "$out" | grep -Fq "State: no Discord line in the log" || fail "no-line state missing"
printf '%s\n' "$out" | grep -Fq "Fix: The log has no Discord line" || fail "no-line fix missing"
printf '%s\n' "$out" | grep -Fq "log: no Discord line" || fail "no-line RESULT state missing"
ok "log: a log with no Discord line says the game never got to Discord"

# Discord turned off in mods.txt: the no-line fix says to turn it on, not to restart.
printf 'discord = 0\n' > "$log_data/saves/mods.txt"
out=$("$doctor" "$log_data")
printf '%s\n' "$out" | grep -Fq "log: discord off" || fail "discord off log state missing"
printf '%s\n' "$out" | grep -Fq "Fix: Discord presence is off in mods.txt" || fail "discord off fix missing"
printf 'discord = 1\n' > "$log_data/saves/mods.txt"
ok "log: discord off settings get the turn-it-on fix"

# No log yet, found automatically through D3_DATA.
data2="$work/No Log Data"
mkdir -p "$data2/saves"
cat > "$data2/saves/mods.txt" <<'EOF'
discord = 0
sheet_key = OTHER_SENTINEL_999
EOF
if ! out=$(D3_DATA="$data2" "$doctor"); then
    fail "doctor failed when the log is missing"
fi
printf '%s\n' "$out" | grep -Fq "Log: no " || fail "missing log message missing"
printf '%s\n' "$out" | grep -Fq "sheet_key          (set, hidden)" || fail "set sheet_key is not marked hidden"
printf '%s\n' "$out" | grep -Fq "RESULT: discord off" || fail "off discord result missing"
printf '%s\n' "$out" | grep -Fq "log: no log yet" || fail "no log state missing from RESULT"
case "$out" in *"no log yet; no log yet"*) fail "RESULT repeats no log yet" ;; esac
case "$out" in *OTHER_SENTINEL_999*) fail "doctor printed a sheet_key value without a log" ;; esac
ok "missing log and automatic data folder"

# CRLF files and a key with trailing spaces still hide the trimmed key cleanly.
data_crlf="$work/CRLF Data"
mkdir -p "$data_crlf/saves" "$data_crlf/logs"
printf 'discord = 1\r\nsheet_url = https://example.invalid/sheet\r\nsheet_key = SENTINEL_CRLF_KEY  \r\n' > "$data_crlf/saves/mods.txt"
printf 'sheet: posted with key SENTINEL_CRLF_KEY\r\n' > "$data_crlf/logs/d3.log"
out=$("$doctor" "$data_crlf")
case "$out" in *SENTINEL_CRLF_KEY*) fail "doctor printed a trailing-space or CRLF sheet_key" ;; esac
if printf '%s\n' "$out" | grep -q $'\r'; then fail "doctor output kept a CR character"; fi
printf '%s\n' "$out" | grep -Fq "sheet_key          (set, hidden)" || fail "CRLF sheet_key is not marked hidden"
printf '%s\n' "$out" | grep -Fq "RESULT: discord on" || fail "CRLF discord setting not read cleanly"
ok "trailing-space key and CRLF settings are clean"

# The game also reads "name value"; the doctor must read it too.
data_space="$work/Space Data"
mkdir -p "$data_space/saves"
printf 'discord 1\ndiscord_app 962491557716566056\n' > "$data_space/saves/mods.txt"
out=$("$doctor" "$data_space")
printf '%s\n' "$out" | grep -Fq "RESULT: discord on" || fail "name value settings are not read"
ok "name value settings are read"

# The game treats any value except empty, 0, -, off or false (any case) as on.
for value in TRUE On yes; do
    data_on="$work/On Data $value"
    mkdir -p "$data_on/saves"
    printf 'discord = %s\n' "$value" > "$data_on/saves/mods.txt"
    out=$("$doctor" "$data_on")
    printf '%s\n' "$out" | grep -Fq "RESULT: discord on" || fail "discord = $value should be on: $out"
done
for value in 0 - off FALSE; do
    data_off="$work/Off Data $value"
    mkdir -p "$data_off/saves"
    printf 'discord = %s\n' "$value" > "$data_off/saves/mods.txt"
    out=$("$doctor" "$data_off")
    printf '%s\n' "$out" | grep -Fq "RESULT: discord off" || fail "discord = $value should be off: $out"
done
ok "on/off values match the game rule in any letter case"

# A data folder without mods.txt prints a report and fails with exit 1.
data3="$work/Empty Data"
mkdir -p "$data3/saves" "$data3/logs"
status=0
out=$("$doctor" "$data3" 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "missing mods.txt exit was $status, wanted 1"
printf '%s\n' "$out" | grep -Fq "no " || fail "missing mods.txt message missing"
printf '%s\n' "$out" | grep -Fq "RESULT: discord not set in mods.txt" || fail "missing mods.txt result missing"
ok "missing mods.txt report and exit 1"

# Wrong data folder paths fail with exit 2 and a clear message.
wrong="$work/Wrong Folder"
mkdir -p "$wrong"
for target in "$wrong" "$work/Does Not Exist"; do
    status=0
    out=$("$doctor" "$target" 2>&1) || status=$?
    [ "$status" -eq 2 ] || fail "wrong path exit was $status, wanted 2"
    printf '%s\n' "$out" | grep -Eq 'Not a data folder|wrong data folder path' || fail "wrong path message missing"
done
status=0
out=$("$doctor" "$data" "$work/No Game Here" 2>&1) || status=$?
[ "$status" -eq 2 ] || fail "wrong game path exit was $status, wanted 2"
ok "wrong data and game paths fail cleanly"

# The live socket check: a stale socket file is not reported as open, and a live one is.
if ls /tmp/discord-ipc-* >/dev/null 2>&1; then
    echo "skip  live socket checks: /tmp has discord-ipc-*"
elif ! command -v python3 >/dev/null 2>&1; then
    echo "skip  live socket checks: python3 not found"
else
    sock_work="$work/live-sock"
    mkdir -p "$sock_work/empty" "$sock_work/stale" "$sock_work/open"
    python3 - "$sock_work/stale/discord-ipc-0" <<'PY'
import socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.bind(sys.argv[1]); s.listen(1); s.close()
PY
    out=$(XDG_RUNTIME_DIR="$sock_work/stale" TMPDIR="$sock_work/empty" TMP="$sock_work/empty" \
        TEMP="$sock_work/empty" "$doctor" "$data_space")
    printf '%s\n' "$out" | grep -Fq "Discord: socket file present, but it refuses connections" || fail "stale socket not named as refused"
    printf '%s\n' "$out" | grep -Fq "RESULT: discord on; Discord socket refused" || fail "stale socket RESULT wrong"
    case "$out" in *"Discord open"*) fail "stale socket reported as open" ;; esac
    # A live listener answers the probe.
    python3 - "$sock_work/open/discord-ipc-0" <<'PY' &
import socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.bind(sys.argv[1]); s.listen(4)
while True:
    try:
        c, _ = s.accept(); c.close()
    except OSError:
        break
PY
    sock_pid=$!
    for _ in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do
        [ -S "$sock_work/open/discord-ipc-0" ] && break
        sleep 0.1
    done
    out=$(XDG_RUNTIME_DIR="$sock_work/open" TMPDIR="$sock_work/empty" TMP="$sock_work/empty" \
        TEMP="$sock_work/empty" "$doctor" "$data_space")
    kill "$sock_pid" 2>/dev/null || true
    wait "$sock_pid" 2>/dev/null || true
    printf '%s\n' "$out" | grep -Fq "Discord: open (socket $sock_work/open/discord-ipc-0)" || fail "live socket not reported open"
    printf '%s\n' "$out" | grep -Fq "RESULT: discord on; Discord open" || fail "live socket RESULT wrong"
    ok "the live socket check tells a stale file from open Discord"
fi

echo "doctor test: all checks passed"
