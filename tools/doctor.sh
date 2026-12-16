#!/usr/bin/env bash
# D3RPC: make one support report that a player can paste into an issue.
# It only reads files and checks the Discord socket. It never changes anything.
#
#   ./tools/doctor.sh [path to data folder] [path to NSD3Recomp folder]
#
# With no paths it finds the data folder the same way check.sh does. The second
# path is optional; when given, the report lists the seven drop files and their
# short checksums. The sheet_key value is never printed.
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)
data=${1:-}
recomp=${2:-}
if [ $# -gt 2 ]; then
    echo "usage: $0 [path to the game's data folder] [path to the NSD3Recomp folder]"
    echo "RESULT: too many paths."
    exit 2
fi

if [ -n "$data" ]; then
    if [ ! -d "$data" ]; then
        echo "Not a data folder: $data"
        echo "RESULT: wrong data folder path. Give the folder that holds saves/ and logs/."
        exit 2
    fi
    if [ ! -d "$data/saves" ]; then
        echo "Not a data folder: $data (no saves/ folder in it)"
        echo "RESULT: wrong data folder path. Give the folder that holds saves/ and logs/."
        exit 2
    fi
    data=$(cd "$data" && pwd)
else
    if ! data=$("$here/find-data.sh"); then
        echo "RESULT: no data folder found. Give its path: $0 /path/to/data [path to NSD3Recomp folder]"
        exit 2
    fi
fi

if [ -n "$recomp" ]; then
    if [ ! -d "$recomp" ]; then
        echo "Not an NSD3Recomp folder: $recomp"
        echo "RESULT: wrong NSD3Recomp folder path."
        exit 2
    fi
    recomp=$(cd "$recomp" && pwd)
fi

mods="$data/saves/mods.txt"
log="$data/logs/d3.log"
missing=0
on=""
sheet_url=""
sheet_key=""

get() {
    awk -v name="$1" '
        {
            line = $0
            sub(/^[ \t]+/, "", line)
            if (line == "" || line ~ /^[#;\[]/) next
            split(line, kv, /[ \t=]+/)
            if (kv[1] == name) {
                sub(/^[^ \t=]+[ \t]*=?[ \t]*/, "", line)
                print line
            }
        }
    ' "$mods" | tail -1 | tr -d '\r' | sed 's/[[:space:]]*$//'
}

echo "D3RPC doctor report"
echo "System: $(uname -srm 2>/dev/null || echo unknown)"
echo "Data folder: $data"
if [ -n "$recomp" ]; then
    echo "NSD3Recomp folder: $recomp"
else
    echo "NSD3Recomp folder: (not given; pass it as the second path to list the drop files)"
fi
echo

if [ -n "$recomp" ]; then
    echo "D3RPC drop files:"
    for f in src/host/discord.cpp src/host/presence_activity.h src/host/sheet_json.h \
             src/host/sheet_post.h src/host/mod_settings.cpp src/mods/presence.cpp \
             src/compat/d3_mod_settings.h; do
        p="$recomp/src/recomp/$f"
        if [ -f "$p" ]; then
            printf '  %-42s %8s bytes  %s\n' "$f" "$(stat -c%s "$p")" \
                   "$(sha256sum "$p" | cut -c1-16)"
        else
            printf '  %-42s MISSING\n' "$f"
            missing=1
        fi
    done
    if [ "$missing" -eq 0 ]; then
        echo "  (all seven present; the short hashes should match MANIFEST.txt in the zip)"
    else
        echo "  Copy the zip's src folder onto $recomp, then build again."
    fi
else
    echo "D3RPC drop files: (not checked; give the NSD3Recomp folder as the second path)"
fi
echo

if [ -f "$mods" ]; then
    on=$(get discord)
    app=$(get discord_app)
    image=$(get discord_image)
    acts=$(get discord_act_images)
    language=$(get discord_language)
    sheet_url=$(get sheet_url)
    sheet_key=$(get sheet_key)
    echo "Settings in $mods:"
    echo "  discord            ${on:-(not set)}"
    echo "  discord_app        ${app:-(not set)}"
    echo "  discord_image      ${image:-(not set)}"
    echo "  discord_act_images ${acts:-(not set)}"
    echo "  discord_language   ${language:-(not set)}"
    echo "  sheet_url          ${sheet_url:-(not set)}"
    if [ -n "$sheet_key" ]; then
        echo "  sheet_key          (set, hidden)"
    else
        echo "  sheet_key          (not set)"
    fi
    for name in discord_button1 discord_button2; do
        value=$(get "$name")
        if [ -n "$value" ]; then
            echo "  $name          (set)"
        else
            echo "  $name          (not set)"
        fi
    done
else
    echo "Settings: no $mods yet. Start the game once: it makes the file."
fi
echo

if [ -f "$log" ]; then
    scrub() {
        KEY="$sheet_key" awk '
            function hide(line, key,   out, i) {
                if (key == "") return line
                out = ""
                while ((i = index(line, key)) > 0) {
                    out = out substr(line, 1, i - 1) "(hidden)"
                    line = substr(line, i + length(key))
                }
                return out line
            }
            { print hide($0, ENVIRON["KEY"]) }
        ' | sed -E 's/((token|DISCORD_TOKEN|sheet_key)[[:space:]]*[:=][[:space:]]*)[^[:space:]]+/\1(hidden)/Ig; s/(mods:[[:space:]]+sheet_key[[:space:]]+).*/\1(hidden)/I'
    }
    show_log() {
        local label=$1 pattern=$2 lines
        lines=$(grep -i -- "$pattern" "$log" 2>/dev/null | tail -5 | tr -d '\r' | scrub || true)
        if [ -n "$lines" ]; then
            echo "  $label:"
            printf '%s\n' "$lines" | sed 's/^/    /'
        else
            echo "  $label: (none yet)"
        fi
    }
    echo "Last log lines from $log:"
    show_log "discord" "discord:"
    show_log "sheet" "sheet:"
else
    echo "Log: no $log yet. Start the game once."
fi
echo

# What the log says about Discord, and the fix when it is a failure. The newest state line
# wins; transient lines (rechecking, connection closed) do not hide it. A log with no
# discord state line never got to Discord.
log_state=""
log_kind=""
log_fix=""
if [ -f "$log" ]; then
    log_state=$(awk '
        /^discord: connected[[:space:]]*$/ { s = "discord: connected" }
        /^discord: cannot connect: / { s = $0 }
        /^discord: Discord isn.t running/ { s = "discord: cannot connect: no Discord socket found (old build)" }
        /^discord: Discord did not answer the handshake/ { s = "discord: cannot connect: the Discord socket gave no answer (old build)" }
        /^discord: discord_app / { s = $0 }
        END { if (s != "") print s }
    ' "$log" 2>/dev/null | tr -d '\r')
fi
echo "Discord log check:"
if [ ! -f "$log" ]; then
    echo "  State: no log yet. Start the game once."
    log_kind="no log yet"
elif [ -z "$log_state" ]; then
    echo "  State: no Discord line in the log (the game never got to Discord)."
    case "$(printf '%s' "${on:-}" | tr '[:upper:]' '[:lower:]')" in
        0|-|off|false)
            log_kind="discord off"
            log_fix="Discord presence is off in mods.txt (discord = $on). Set discord = 1, then start the game again."
            ;;
        '')
            log_kind="discord not set"
            log_fix="discord is not set in mods.txt. Add discord = 1, then start the game again."
            ;;
        *)
            log_kind="no Discord line"
            log_fix="The log has no Discord line, so the game never got to Discord. Check discord_app in mods.txt, load a hero, and look for a new discord: line."
            ;;
    esac
else
    case "$log_state" in
        "discord: connected")
            echo "  State: connected (the log says discord: connected)."
            log_kind="connected"
            ;;
        *"refused the connection"*)
            echo "  State: Discord refused the connection (stale socket file)."
            log_kind="Discord refused connection"
            log_fix="The Discord socket refused the connection. Quit Discord fully (tray icon -> Quit) and open it again. The game reconnects by itself within 15 seconds."
            ;;
        *"taken or busy"*)
            echo "  State: the Discord socket is taken or busy."
            log_kind="Discord socket taken"
            log_fix="Another program may hold the Discord socket, or it did not answer as Discord. Restart Discord (quit from the tray, then open it again). The game reconnects by itself within 15 seconds."
            ;;
        *"gave no answer"*)
            echo "  State: the Discord socket gave no answer."
            log_kind="Discord socket empty"
            log_fix="The Discord socket gave no answer. Restart Discord (quit from the tray, then open it again). The game reconnects by itself within 15 seconds."
            ;;
        *"closed the handshake"*)
            echo "  State: Discord closed the handshake."
            log_kind="Discord refused handshake"
            log_fix="Discord refused the game's connection. Check discord_app in mods.txt (the application id), then restart Discord. The game reconnects by itself within 15 seconds."
            ;;
        *"no Discord socket found"*)
            echo "  State: no Discord socket found."
            log_kind="no Discord socket"
            log_fix="Discord is closed or has no socket. Open Discord and sign in; the game reconnects by itself within 15 seconds."
            ;;
        *"discord_app"*)
            echo "  State: discord_app is not a valid application id."
            log_kind="discord_app bad"
            log_fix="Set discord_app in mods.txt to the Discord application id (a number)."
            ;;
        *)
            echo "  State: unknown Discord line in the log."
            log_kind="unknown"
            ;;
    esac
fi
if [ -n "$log_fix" ]; then
    echo "  Fix: $log_fix"
fi
echo

# Is the Discord program open? Look in the same places as check.sh. A socket file can be
# stale: when python3 is there, try a real connection, so a refused file is not called open.
discord_sock=""
for d in "${XDG_RUNTIME_DIR:-}" "${TMPDIR:-}" "${TMP:-}" "${TEMP:-}" /tmp; do
    [ -n "$d" ] || continue
    for sub in "" /app/com.discordapp.Discord /snap.discord; do
        for s in "$d$sub"/discord-ipc-*; do
            [ -S "$s" ] && discord_sock=$s && break 3
        done
    done
done
sock_state="none"
if [ -n "$discord_sock" ]; then
    sock_state="file"
    case "$(uname -s 2>/dev/null || echo unknown)" in
        MINGW*|MSYS*|CYGWIN*) : ;;   # named pipes on Windows, not a Unix socket
        *)
            if command -v python3 >/dev/null 2>&1; then
                if python3 - "$discord_sock" >/dev/null 2>&1 <<'PY'
import socket, sys
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(1)
s.connect(sys.argv[1])
s.close()
PY
                then
                    sock_state="open"
                else
                    sock_state="refused"
                fi
            fi
            ;;
    esac
fi
if [ "$sock_state" = "open" ]; then
    echo "Discord: open (socket $discord_sock)"
elif [ "$sock_state" = "refused" ]; then
    echo "Discord: socket file present, but it refuses connections ($discord_sock)"
elif [ "$sock_state" = "file" ]; then
    echo "Discord: socket file present ($discord_sock; not tested, python3 not found)"
else
    echo "Discord: not open (no IPC socket found)"
fi

off_value=$(printf '%s' "${on:-}" | tr '[:upper:]' '[:lower:]')
case "$off_value" in
    '') state="not set in mods.txt" ;;
    0|-|off|false) state="off (discord = $on)" ;;
    *) state=on ;;
esac
if [ -n "$sheet_url" ] && [ -n "$sheet_key" ]; then
    sheet_state="on"
else
    sheet_state="off"
fi

echo
code=0
[ -f "$mods" ] || code=1
result="RESULT: discord $state"
case "$sock_state" in
    open) result="$result; Discord open" ;;
    refused) result="$result; Discord socket refused" ;;
    file) result="$result; Discord socket file present" ;;
    *) result="$result; Discord not open" ;;
esac
result="$result; sheet $sheet_state"
if [ -n "$log_kind" ]; then
    result="$result; log: $log_kind"
fi
if [ -n "$recomp" ]; then
    if [ "$missing" -eq 0 ]; then
        result="$result; drop files complete"
    else
        result="$result; drop files incomplete"
    fi
fi
[ -f "$mods" ] || result="$result; no mods.txt yet"
echo "$result."
exit "$code"
