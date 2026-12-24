#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/d3rpc-tools-test.XXXXXX")
trap 'rm -rf "$work"' EXIT

fail() { echo "FAIL: $1"; exit 1; }
ok() { echo "ok   $1"; }

data="$work/My Data Folder"
recomp="$work/My Game Folder"
mkdir -p "$data/saves" "$data/logs" "$recomp"
cat > "$data/saves/mods.txt" <<'EOF'
# D3RPC settings
discord = 1
discord_app = 962491557716566056
discord_image = game
discord_act_images = 0
discord_language = de

sheet_url = https://example.invalid/sheet
sheet_key = SENTINEL_KEY_7f3a9
EOF
cat > "$data/logs/d3.log" <<'EOF'
discord: connected
sheet: posted the sheet (HTTP 200)
mods: sheet_key SENTINEL_KEY_7f3a9
token=SENTINEL_TOKEN_abc
EOF
source "$here/fixture.sh"
make_drop_fixture "$recomp"
mods_before=$(sha256sum "$data/saves/mods.txt")
repo_settings_before=$(sha256sum "$root/settings/mods.txt")

out=$(D3_DATA="$data" "$root/tools/find-data.sh")
[ "$out" = "$data" ] || fail "D3_DATA did not pick the data folder: $out"
status=0
err=$(D3_DATA="$work/No Such Data" "$root/tools/find-data.sh" 2>&1 >/dev/null) || status=$?
[ "$status" -eq 1 ] || fail "bad D3_DATA exit was $status, wanted 1"
case "$err" in *"is not a data folder"*) ;; *) fail "bad D3_DATA message missing: $err" ;; esac
ok "find-data: D3_DATA and a wrong D3_DATA"

mkdir -p "$work/games/A/recompdata/saves" "$work/games/B/recompdata/saves"
printf 'discord = 1\n' > "$work/games/A/recompdata/saves/mods.txt"
printf 'discord_app = 962491557716566056\n' > "$work/games/B/recompdata/saves/mods.txt"
out=$("$root/tools/find-data.sh" "$work/games" 2>"$work/find.err")
[ "$out" = "$work/games/B/recompdata" ] || fail "find-data did not prefer the folder with our settings: $out"
grep -Fq "also here: $work/games/A/recompdata" "$work/find.err" || fail "find-data did not list the other folder"
mkdir -p "$work/emptyroot"
status=0
err=$("$root/tools/find-data.sh" "$work/emptyroot" 2>&1 >/dev/null) || status=$?
[ "$status" -eq 1 ] || fail "no data folder exit was $status, wanted 1"
case "$err" in *"no data folder found"*) ;; *) fail "no data folder message missing: $err" ;; esac
ok "find-data: search, preference and not-found"

out=$("$root/tools/check.sh" "$data" "$recomp")
printf '%s\n' "$out" | grep -Fq "discord            1" || fail "check discord line missing"
printf '%s\n' "$out" | grep -Fq "sheet_key          (set, 18 bytes)" || fail "check sheet_key size missing"
printf '%s\n' "$out" | grep -Fq "Sheet: on (https://example.invalid/sheet)." || fail "check sheet line missing"
printf '%s\n' "$out" | grep -Fq "RESULT: discord on." || fail "check RESULT missing"
printf '%s\n' "$out" | grep -Fq "src/host/discord.cpp" || fail "check drop file list missing"
printf '%s\n' "$out" | grep -Fq "mods: sheet_key (hidden)" || fail "check did not hide the sheet_key log line"
case "$out" in *SENTINEL_KEY_7f3a9*) fail "check printed the sheet_key value" ;; esac
case "$out" in *SENTINEL_TOKEN_abc*) fail "check printed a token value" ;; esac
[ "$(sha256sum "$data/saves/mods.txt")" = "$mods_before" ] || fail "check changed mods.txt"
ok "check: settings, drop files, hidden key and token"

mkdir -p "$work/standalone"
cp "$root/tools/d3rpc.py" "$root/tools/d3_data.py" "$work/standalone/"
out=$(python3 "$work/standalone/d3rpc.py" check "$data" "$recomp")
printf '%s\n' "$out" | grep -Fq "src/mods/host_session.cpp" || \
    fail "standalone tool fallback missed host_session.cpp"
printf '%s\n' "$out" | grep -Eq 'src/mods/presence\.cpp[[:space:]]+marked block present' || \
    fail "standalone tool fallback did not check presence blocks"
ok "check: standalone tool manifest fallback"

empty="$work/Empty Data"
mkdir -p "$empty/saves"
status=0
out=$("$root/tools/check.sh" "$empty" 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "check missing mods exit was $status, wanted 1"
case "$out" in *"Start the game once"*) ;; *) fail "check missing mods message missing: $out" ;; esac
ok "check: missing mods.txt"

status=0
out=$(D3_DATA="$work/No Such Data" "$root/tools/check.sh" 2>&1) || status=$?
[ "$status" -eq 2 ] || fail "check no data exit was $status, wanted 2"
case "$out" in *"usage: "*"<path to the game's data folder"*) ;; *) fail "check usage missing: $out" ;; esac
case "$out" in *"find-data:"*) fail "check showed find-data's own error" ;; esac
ok "check: no data folder usage"

buildonly="$work/Build Only Data"
mkdir -p "$buildonly/build"
: > "$buildonly/build/d3"
out=$("$root/tools/find-data.sh" "$buildonly")
[ "$out" = "$buildonly" ] || fail "find-data did not find a build-only setup: $out"
status=0
out=$("$root/tools/check.sh" "$buildonly" 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "check build-only exit was $status, wanted 1"
printf '%s\n' "$out" | grep -Fqi "D3RPC installer first" || \
    fail "check build-only message does not name the installer: $out"
status=0
out=$("$root/tools/settings.sh" "$buildonly" list 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "settings build-only exit was $status, wanted 1"
printf '%s\n' "$out" | grep -Fqi "D3RPC installer first" || \
    fail "settings build-only message does not name the installer: $out"
ok "find-data, check and settings accept a build-only setup"

copy="$work/Settings Copy"
mkdir -p "$copy/saves"
cp "$data/saves/mods.txt" "$copy/saves/mods.txt"
out=$("$root/tools/settings.sh" "$copy" list)
printf '%s\n' "$out" | grep -Fq "discord = 1" || fail "settings list missed discord"
printf '%s\n' "$out" | grep -Fq "sheet_key = (set, hidden)" || fail "settings list did not hide sheet_key"
case "$out" in *"# D3RPC settings"*) fail "settings list printed a comment" ;; esac
case "$out" in *SENTINEL_KEY_7f3a9*) fail "settings list printed the sheet_key value" ;; esac
[ "$("$root/tools/settings.sh" "$copy" get discord)" = "1" ] || fail "settings get discord wrong"
[ "$("$root/tools/settings.sh" "$copy" get sheet_key)" = "(set, hidden)" ] || fail "settings get sheet_key was not hidden"
[ -z "$("$root/tools/settings.sh" "$copy" get no_such_key)" ] || fail "settings get missing key should be empty"
out=$("$root/tools/settings.sh" "$copy" set discord_image=act1)
[ "$out" = "discord_image = act1" ] || fail "settings set output wrong: $out"
out=$("$root/tools/settings.sh" "$copy" set new_setting=hello)
[ "$out" = "new_setting = hello" ] || fail "settings set new output wrong: $out"
grep -Fq "new_setting = hello" "$copy/saves/mods.txt" || fail "settings set did not append"
grep -Fq "# D3RPC settings" "$copy/saves/mods.txt" || fail "settings set lost a comment"
grep -Fq "discord_language = de" "$copy/saves/mods.txt" || fail "settings set lost another line"
out=$("$root/tools/settings.sh" "$copy" unset discord_language)
[ "$out" = "discord_language taken out" ] || fail "settings unset output wrong: $out"
if grep -Fq "discord_language" "$copy/saves/mods.txt"; then fail "settings unset left the line"; fi
grep -Fq "sheet_key = SENTINEL_KEY_7f3a9" "$copy/saves/mods.txt" || fail "settings unset lost the key line"
out=$("$root/tools/settings.sh" "$copy" set sheet_key=SENTINEL_SET_5c1d)
[ "$out" = "sheet_key = (set, hidden)" ] || fail "settings set sheet_key output wrong: $out"
case "$out" in *SENTINEL_SET_5c1d*) fail "settings set printed the sheet_key value" ;; esac
grep -Fq "sheet_key = SENTINEL_SET_5c1d" "$copy/saves/mods.txt" || fail "settings set sheet_key value wrong"
out=$("$root/tools/settings.sh" "$copy" set host_key=SENTINEL_HOST_9a2e)
[ "$out" = "host_key = (set, hidden)" ] || fail "settings set host_key output wrong: $out"
case "$out" in *SENTINEL_HOST_9a2e*) fail "settings set printed the host_key value" ;; esac
grep -Fq "host_key = SENTINEL_HOST_9a2e" "$copy/saves/mods.txt" || fail "settings set host_key value wrong"
ok "settings: list, get, set, unset keep other lines"

dup="$work/Dup Copy"
mkdir -p "$dup/saves"
printf 'discord = 1\ndiscord = 0\nother = x\n' > "$dup/saves/mods.txt"
"$root/tools/settings.sh" "$dup" set discord=1 >/dev/null
[ "$(grep -c '^discord' "$dup/saves/mods.txt")" -eq 1 ] || fail "settings set left duplicate keys"
[ "$(grep '^discord' "$dup/saves/mods.txt")" = "discord = 1" ] || fail "settings set duplicate value wrong"
printf 'discord = 1\ndiscord = 0\nother = x\n' > "$dup/saves/mods.txt"
"$root/tools/settings.sh" "$dup" unset discord >/dev/null
if grep -Fq "discord" "$dup/saves/mods.txt"; then fail "settings unset left a duplicate key"; fi
grep -Fq "other = x" "$dup/saves/mods.txt" || fail "settings unset lost another line"
ok "settings: duplicate keys"

crlf="$work/CRLF Copy"
mkdir -p "$crlf/saves"
printf 'discord = 1\r\ndiscord_image = game\r\n' > "$crlf/saves/mods.txt"
[ "$("$root/tools/settings.sh" "$crlf" get discord)" = "1" ] || fail "settings get CRLF value wrong"
"$root/tools/settings.sh" "$crlf" set discord_image=act1 >/dev/null
grep -Fq $'discord = 1\r' "$crlf/saves/mods.txt" || fail "settings set changed an untouched CRLF line"
[ "$("$root/tools/settings.sh" "$crlf" get discord_image)" = "act1" ] || fail "settings set CRLF value wrong"
ok "settings: CRLF files"

menu="$work/Menu Copy"
mkdir -p "$menu/saves"
cp "$data/saves/mods.txt" "$menu/saves/mods.txt"
out=$(printf '1\n2\nact1\n0\n' | "$root/tools/settings.sh" "$menu")
printf '%s\n' "$out" | grep -Fq "discord is off" || fail "menu did not turn discord off"
case "$out" in *SENTINEL_KEY_7f3a9*) fail "menu printed the sheet_key value" ;; esac
[ "$("$root/tools/settings.sh" "$menu" get discord)" = "0" ] || fail "menu discord value wrong"
[ "$("$root/tools/settings.sh" "$menu" get discord_image)" = "act1" ] || fail "menu picture value wrong"
out=$(printf '6\n7\n0\n' | "$root/tools/settings.sh" "$menu")
printf '%s\n' "$out" | grep -Fq "private presence is on" || fail "menu did not turn private presence on"
printf '%s\n' "$out" | grep -Fq "hide in menus is on" || fail "menu did not turn hide in menus on"
[ "$("$root/tools/settings.sh" "$menu" get discord_private)" = "1" ] || fail "menu private presence value wrong"
[ "$("$root/tools/settings.sh" "$menu" get discord_hide_menus)" = "1" ] || fail "menu hide in menus value wrong"
ok "settings: menu"

switches="$work/Switch Copy"
mkdir -p "$switches/saves"
cat > "$switches/saves/mods.txt" <<'EOF'
discord = 1
sheet_url = https://example.invalid/sheet
sheet_key = SENTINEL_KEY_7f3a9
EOF
out=$("$root/tools/settings.sh" "$switches" check)
printf '%s\n' "$out" | grep -Fq "settings check: ok" || fail "clean settings check did not pass: $out"
case "$out" in *SENTINEL_KEY_7f3a9*) fail "settings check printed the sheet_key value" ;; esac
out=$(printf '8\n0\n' | "$root/tools/settings.sh" "$switches")
printf '%s\n' "$out" | grep -Fq "board sheet is off" || fail "menu did not turn board sheet off"
[ "$("$root/tools/settings.sh" "$switches" get sheet_enabled)" = "0" ] || fail "menu board sheet value wrong"
out=$("$root/tools/check.sh" "$switches")
printf '%s\n' "$out" | grep -Fq "Sheet: off (sheet_enabled is 0 in mods.txt)." || fail "check did not show sheet_enabled off: $out"
out=$(printf '9\n10\n0\n' | "$root/tools/settings.sh" "$switches")
printf '%s\n' "$out" | grep -Fq "server invites is off" || fail "menu did not turn server invites off"
printf '%s\n' "$out" | grep -Fq "send passcode is on" || fail "menu did not turn send passcode on"
[ "$("$root/tools/settings.sh" "$switches" get host_invites)" = "0" ] || fail "menu server invites value wrong"
[ "$("$root/tools/settings.sh" "$switches" get host_passcode)" = "1" ] || fail "menu send passcode value wrong"
printf 'discord_private = no\n' >> "$switches/saves/mods.txt"
out=$(printf '6\n0\n' | "$root/tools/settings.sh" "$switches")
printf '%s\n' "$out" | grep -Fq "private presence is off" || fail "menu did not treat no as on: $out"
[ "$("$root/tools/settings.sh" "$switches" get discord_private)" = "0" ] || fail "menu did not turn no off"
ok "settings: board sheet, server invites and send passcode switches"

warnfile="$work/Check Warnings"
mkdir -p "$warnfile/saves"
cat > "$warnfile/saves/mods.txt" <<'EOF'
discord = maybe
discord = 1
discord_private = no
= oops
sheet_enabled = 1
discord_unknown = x
discord_language = ja
discord_image =
discord_button1 = BadLine
discord_button2 = Label | http://example.invalid
host_invites = 1
host_passcode = 1
other_mod = whatever
EOF
status=0
out=$("$root/tools/settings.sh" "$warnfile" check 2>&1) || status=$?
[ "$status" -eq 0 ] || fail "settings check warnings-only exit was $status, wanted 0: $out"
printf '%s\n' "$out" | grep -Fq "warning(s), 0 error(s)" || fail "settings check warning summary missing: $out"
printf '%s\n' "$out" | grep -Fq 'duplicate key "discord"' || fail "duplicate key warning missing: $out"
printf '%s\n' "$out" | grep -Fq 'unknown D3RPC key "discord_unknown"' || fail "unknown key warning missing: $out"
printf '%s\n' "$out" | grep -Fq "unknown language code" || fail "language warning missing: $out"
printf '%s\n' "$out" | grep -Fq 'discord_private' || fail "no on/off warning missing: $out"
printf '%s\n' "$out" | grep -Fq "discord_button1" || fail "button warning missing: $out"
case "$out" in *"other_mod"*) fail "settings check reported another mod's key: $out" ;; esac
ok "settings check: warnings only, exit 0 and other mods ignored"

errfile="$work/Check Errors"
mkdir -p "$errfile/saves"
cat > "$errfile/saves/mods.txt" <<'EOF'
discord_app = nope
sheet_url = http://example.org/wrong
sheet_key = SECRET_SENTINEL_A
host_url = https://example.org
host_key = SECRET_SENTINEL_A
EOF
status=0
out=$("$root/tools/settings.sh" "$errfile" check 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "settings check errors exit was $status, wanted 1: $out"
printf '%s\n' "$out" | grep -Fq "error(s)" || fail "settings check error summary missing: $out"
printf '%s\n' "$out" | grep -Fiq "must use https://" || fail "http host error missing: $out"
printf '%s\n' "$out" | grep -Fq "discord_app must be a number" || fail "discord_app error missing: $out"
printf '%s\n' "$out" | grep -Fq "host_key and sheet_key must be different" || fail "same key error missing: $out"
case "$out" in *SECRET_SENTINEL_A*) fail "settings check printed a secret value: $out" ;; esac

pairfile="$work/Check Pairs"
mkdir -p "$pairfile/saves"
printf 'sheet_url = https://example.org/sheet\nhost_key = SECRET_SENTINEL_B\n' > "$pairfile/saves/mods.txt"
status=0
out=$("$root/tools/settings.sh" "$pairfile" check 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "settings check pair exit was $status, wanted 1: $out"
printf '%s\n' "$out" | grep -Fq "sheet_url is set without sheet_key" || fail "sheet pair error missing: $out"
printf '%s\n' "$out" | grep -Fq "host_key is set without host_url" || fail "host pair error missing: $out"
case "$out" in *SECRET_SENTINEL_B*) fail "settings check printed a pair secret: $out" ;; esac
printf 'sheet_url = https://example.org/wrong\nsheet_key = SECRET_SENTINEL_C\n' > "$pairfile/saves/mods.txt"
status=0
out=$("$root/tools/settings.sh" "$pairfile" check 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "settings check path exit was $status, wanted 1: $out"
printf '%s\n' "$out" | grep -Fq "must end with /sheet" || fail "sheet_url path error missing: $out"
case "$out" in *SECRET_SENTINEL_C*) fail "settings check printed a path secret: $out" ;; esac
ok "settings check: errors, pairs, paths and hidden secrets"

rules="$work/Check Rules"
mkdir -p "$rules/saves"
cat > "$rules/saves/mods.txt" <<'EOF'
discord = 1
discord_language = fr-CA
discord_button1 = Play | https://example.org/join
discord_button2 = Хорошо | https://example.org/ok
diff_name_torment16 = Мучение XVI
diff_name_normal = Normal
EOF
out=$("$root/tools/settings.sh" "$rules" check)
printf '%s\n' "$out" | grep -Fq "settings check: ok" || fail "valid game language, buttons and difficulty names warned: $out"
printf 'discord_language = zh-Hant\n' > "$rules/saves/mods.txt"
out=$("$root/tools/settings.sh" "$rules" check)
printf '%s\n' "$out" | grep -Fq "settings check: ok" || fail "zh-Hant language warned: $out"
badrules="$work/Check Rules Bad"
mkdir -p "$badrules/saves"
longlabel=$(python3 -c 'print("é" * 17)')
longname=$(python3 -c 'print("x" * 64)')
cat > "$badrules/saves/mods.txt" <<EOF
discord_language = ja
discord_button1 = $longlabel | https://example.org/join
discord_button2 = Label | https://example.org/a"b
diff_name_torment17 = Bad
diff_name_torment1 = $longname
EOF
status=0
out=$("$root/tools/settings.sh" "$badrules" check 2>&1) || status=$?
[ "$status" -eq 0 ] || fail "bad game rules exit was $status, wanted 0: $out"
printf '%s\n' "$out" | grep -Fq "unknown language code" || fail "unknown language warning missing: $out"
printf '%s\n' "$out" | grep -Fq "discord_button1 label must be 1 to 32 bytes" || fail "button byte length warning missing: $out"
printf '%s\n' "$out" | grep -Fq "discord_button2 URL must not have spaces, control characters, quotes or backslashes" || fail "button URL byte warning missing: $out"
printf '%s\n' "$out" | grep -Fq '"diff_name_torment17" is not a known picture key' || fail "unknown diff_name key warning missing: $out"
printf '%s\n' "$out" | grep -Fq '"diff_name_torment1" is longer than 63 bytes' || fail "long diff_name warning missing: $out"
printf 'discord_button1 = Label | https://\n' > "$badrules/saves/mods.txt"
out=$("$root/tools/settings.sh" "$badrules" check)
printf '%s\n' "$out" | grep -Fq "discord_button1 URL must start with https:// and be 9 to 512 bytes" || fail "bare https URL warning missing: $out"
printf 'discord_button1 = A\tB | https://example.org/a\n' > "$badrules/saves/mods.txt"
out=$("$root/tools/settings.sh" "$badrules" check)
printf '%s\n' "$out" | grep -Fq "discord_button1 label must not have control characters" || fail "button control warning missing: $out"
ok "settings check: game language, button and difficulty-name rules"

version_drop="$work/Version Drop"
mkdir -p "$version_drop/tools"
cp "$root/tools/d3rpc.py" "$root/tools/d3_data.py" "$version_drop/tools/"
printf '0.4.74-2\n' > "$version_drop/VERSION"
vcomp="$work/Version Game"
vdata="$work/Version Data"
mkdir -p "$vcomp/src/recomp/src/host" "$vcomp/src/recomp/src/mods" "$vdata/saves" "$vdata/build"
printf 'demo\n' > "$vcomp/src/recomp/src/host/a.h"
printf '// D3RPC-BEGIN:demo\n' > "$vcomp/src/recomp/src/mods/b.cpp"
printf 'NSD3Recomp v0.4.74\nNSD3Recomp deadbeef\n' > "$vcomp/release.txt"
printf 'discord = 1\n' > "$vdata/saves/mods.txt"
: > "$vdata/build/d3"
python3 - "$version_drop" "$vcomp" "$vdata" <<'PY'
import hashlib
import json
import os
import pathlib
import sys

drop, recomp, data = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]), pathlib.Path(sys.argv[3])
digest = hashlib.sha256((recomp / "src/recomp/src/host/a.h").read_bytes()).hexdigest()
manifest = {
    "format": 1, "release": "0.4.74-2",
    "parts": {"add-only": ["src/recomp/src/host/a.h"], "glue": ["demo"]},
    "add": [{"path": "src/recomp/src/host/a.h", "source": "src/recomp/src/host/a.h",
             "sha256": digest}],
    "block": [{"id": "demo", "path": "src/recomp/src/mods/b.cpp",
               "begin": "// D3RPC-BEGIN:demo", "end": "// D3RPC-END:demo",
               "source": "blocks/demo.txt", "sha256": "0" * 64, "anchor": "demo"}],
}
(drop / "PATCHES.json").write_text(json.dumps(manifest), encoding="utf-8")
os.utime(data / "build/d3", (1000000000, 1000000000))
os.utime(recomp / "src/recomp/src/host/a.h", (1000000100, 1000000100))
PY
out=$(python3 "$version_drop/tools/d3rpc.py" check "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "D3RPC version: 0.4.74-2" || fail "check D3RPC version missing: $out"
printf '%s\n' "$out" | grep -Fq "NSD3Recomp version: v0.4.74" || fail "check NSD3Recomp version missing: $out"
printf '%s\n' "$out" | grep -Fq "(matches PATCHES.json)" || fail "check did not confirm matching file hash: $out"
printf '%s\n' "$out" | grep -Fq "src/mods/b.cpp" || fail "check marked block missing: $out"
printf '%s\n' "$out" | grep -Fq "Build: STALE" || fail "stale build warning missing: $out"
out=$(python3 "$version_drop/tools/d3rpc.py" doctor "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "RESULT: discord on;" || fail "doctor result missing: $out"
printf '%s\n' "$out" | grep -Fq "; drop files complete" || fail "doctor drop complete missing: $out"
printf 'tamper' >> "$vcomp/src/recomp/src/host/a.h"
out=$(python3 "$version_drop/tools/d3rpc.py" check "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "DIFFERS from PATCHES.json" || fail "hash mismatch warning missing: $out"
out=$(python3 "$version_drop/tools/d3rpc.py" doctor "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "; drop files differ" || fail "doctor hash mismatch result missing: $out"
printf 'NSD3Recomp v0.4.71\n' > "$vcomp/release.txt"
out=$(python3 "$version_drop/tools/d3rpc.py" check "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "WARNING: D3RPC 0.4.74-2 is for NSD3Recomp v0.4.74, but this folder has NSD3Recomp v0.4.71" || fail "version mismatch warning missing: $out"
out=$(python3 "$version_drop/tools/d3rpc.py" doctor "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "; version mismatch" || fail "doctor version mismatch result missing: $out"
printf 'NSD3Recomp v0.4.74\n' > "$vcomp/release.txt"
printf 'demo\n' > "$vcomp/src/recomp/src/host/a.h"
rm -f "$vdata/build/d3"
out=$(python3 "$version_drop/tools/d3rpc.py" check "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "Build: MISSING" || fail "missing build warning missing: $out"
: > "$vdata/build/d3"
python3 - "$vdata/build/d3" "$vcomp/src/recomp/src/host/a.h" <<'PY'
import os, sys
os.utime(sys.argv[2], (1000000100, 1000000100))
os.utime(sys.argv[1], (1000000200, 1000000200))
PY
out=$(python3 "$version_drop/tools/d3rpc.py" check "$vdata" "$vcomp")
printf '%s\n' "$out" | grep -Fq "Build: up to date" || fail "up to date build missing: $out"
ok "check/doctor: versions, file hashes, blocks and build state"

nodata="$work/No Mods Here"
mkdir -p "$nodata"
status=0
out=$("$root/tools/settings.sh" "$nodata" check 2>&1) || status=$?
[ "$status" -eq 0 ] || fail "settings check missing mods exit was $status, wanted 0: $out"
case "$out" in *"build defaults"*) ;; *) fail "settings check missing mods message missing: $out" ;; esac
printf '%s\n' "$out" | grep -Fq "settings check: ok" || fail "settings check missing mods summary missing: $out"
status=0
out=$("$root/tools/settings.sh" "$nodata" list 2>&1) || status=$?
[ "$status" -eq 1 ] || fail "settings missing mods exit was $status, wanted 1"
case "$out" in *"Start the game with D3RPC once"*) ;; *) fail "settings missing mods message missing: $out" ;; esac
status=0
out=$("$root/tools/settings.sh" "$copy" bogus 2>&1) || status=$?
[ "$status" -eq 2 ] || fail "settings unknown command exit was $status, wanted 2"
case "$out" in *"usage: "*) ;; *) fail "settings usage missing: $out" ;; esac
status=0
out=$("$root/tools/settings.sh" "$copy" get 2>&1) || status=$?
[ "$status" -eq 2 ] || fail "settings get without a name exit was $status, wanted 2"
ok "settings: errors"

rl_recomp="$work/RecompLauncher/NSD3Recomp"
rl_root="$rl_recomp/recompdata"
rl_data="$rl_root/ps4"
mkdir -p "$rl_data/saves" "$rl_data/logs" "$rl_data/build"
: > "$rl_data/build/d3"
cat > "$rl_root/mods.txt" <<'EOF'
# RecompLauncher settings
discord = 1
discord_app = 962491557716566056
discord_image = game
discord_act_images = 0
render_size = 1920x1080
sheet_url = https://example.invalid/sheet
sheet_key = SENTINEL_KEY_7f3a9
EOF
printf 'ps4\n' > "$rl_root/games.txt"
printf 'discord: connected\n' > "$rl_data/logs/d3.log"
out=$("$root/tools/find-data.sh" "$work/RecompLauncher")
[ "$out" = "$rl_data" ] || fail "find-data did not find the RecompLauncher game folder: $out"
out=$("$root/tools/check.sh" "$rl_data" "$recomp")
printf '%s\n' "$out" | grep -Fq "discord_app        962491557716566056" || \
    fail "check did not read the shared RecompLauncher mods.txt: $out"
printf '%s\n' "$out" | grep -Fq "RESULT: discord on." || fail "check shared mods result missing"
[ "$("$root/tools/settings.sh" "$rl_data" get discord_app)" = "962491557716566056" ] || \
    fail "settings did not read the shared RecompLauncher mods.txt"
"$root/tools/settings.sh" "$rl_data" set discord_image=act1 >/dev/null
grep -qx 'discord_image = act1' "$rl_root/mods.txt" || \
    fail "settings did not write the shared RecompLauncher mods.txt"
[ ! -e "$rl_data/saves/mods.txt" ] || fail "settings wrote a local saves/mods.txt"
grep -qx 'render_size = 1920x1080' "$rl_root/mods.txt" || \
    fail "settings lost a RecompLauncher line"
ok "recomp launcher shared mods.txt: find-data, check and settings"

out=$(python3 "$root/tools/d3rpc.py" check "$data")
printf '%s\n' "$out" | grep -Fq "RESULT: discord on." || fail "direct python check failed"
[ "$(sha256sum "$root/settings/mods.txt")" = "$repo_settings_before" ] || fail "repo settings/mods.txt changed"
[ "$(sha256sum "$data/saves/mods.txt")" = "$mods_before" ] || fail "source fixture mods.txt changed"
ok "direct python call and no changes outside the temp copies"

echo "tools test: all checks passed"
