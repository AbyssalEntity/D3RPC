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
ok "report, hashes, log lines, one RESULT line and hidden key"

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

echo "doctor test: all checks passed"
