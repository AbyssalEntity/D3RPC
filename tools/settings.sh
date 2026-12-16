#!/usr/bin/env bash
# D3RPC: change the D3RPC settings in mods.txt from a terminal. The file's other lines,
# its order and its comments stay as they are.
#
#   ./tools/settings.sh                       a menu (it finds the data folder itself)
#   ./tools/settings.sh list                  every setting in the file
#   ./tools/settings.sh get discord           one setting's value
#   ./tools/settings.sh set discord_image=game
#   ./tools/settings.sh unset discord_image
#   ./tools/settings.sh /path/to/data list    when the folder is not found by itself
#
# The game reads mods.txt again within a second while it runs, so most changes need no restart.
set -uo pipefail

here=$(cd "$(dirname "$0")" && pwd)

data=""
if [ $# -gt 0 ] && [ -d "$1" ]; then
    data=$1
    shift
fi
if [ -z "$data" ]; then
    data=$("$here/find-data.sh") || { echo "No data folder. Give its path: $0 /path/to/data list"; exit 2; }
fi
mods="$data/saves/mods.txt"
[ -f "$mods" ] || { echo "No $mods. Start the game with D3RPC once; it makes the file."; exit 1; }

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

set_value() {
    local name=$1 value=$2 tmp
    tmp=$(mktemp "${mods}.tmp.XXXXXX") || { echo "cannot make a temporary file beside $mods"; return 1; }
    chmod --reference="$mods" "$tmp" 2>/dev/null || chmod 644 "$tmp" 2>/dev/null || true
    if awk -v name="$name" -v value="$value" '
        BEGIN { done = 0 }
        {
            line = $0
            key = line
            sub(/^[ \t]+/, "", key)
            if (key !~ /^[#;\[]/ && key != "") {
                split(key, kv, /[ \t=]+/)
                if (kv[1] == name) {
                    if (!done) { print name " = " value; done = 1 }
                    next
                }
            }
            print line
        }
        END { if (!done) print name " = " value }
    ' "$mods" > "$tmp" && mv "$tmp" "$mods"; then
        echo "$name = $value"
    else
        rm -f "$tmp"
        return 1
    fi
}

unset_value() {
    local name=$1 tmp
    tmp=$(mktemp "${mods}.tmp.XXXXXX") || { echo "cannot make a temporary file beside $mods"; return 1; }
    chmod --reference="$mods" "$tmp" 2>/dev/null || chmod 644 "$tmp" 2>/dev/null || true
    if awk -v name="$name" '
        {
            line = $0
            key = line
            sub(/^[ \t]+/, "", key)
            if (key !~ /^[#;\[]/ && key != "") {
                split(key, kv, /[ \t=]+/)
                if (kv[1] == name) next
            }
            print line
        }
    ' "$mods" > "$tmp" && mv "$tmp" "$mods"; then
        echo "$name taken out"
    else
        rm -f "$tmp"
        return 1
    fi
}

ask() {   # ask <question> <current> -> the answer, or the current one on an empty line
    local answer
    printf '%s [%s]: ' "$1" "$2"
    read -r answer || answer=""
    echo "${answer:-$2}"
}

menu() {
    while :; do
        on=$(get discord)
        case "$on" in
            1|on|yes|true) state=on ;;
            "") state="on (the build's value)" ;;
            *) state="off" ;;
        esac
        echo
        echo "mods.txt: $mods"
        echo "  1  Discord presence  $state"
        echo "  2  the large picture  $(get discord_image)"
        echo "  3  act pictures       $(get discord_act_images)"
        echo "  4  name language      $(get discord_language)"
        echo "  5  the application    $(get discord_app)"
        echo "  6  show every setting"
        echo "  0  done"
        printf 'Choose a number: '
        read -r choice || break
        case "$choice" in
            1) if [ "$state" = "off" ]; then set_value discord 1 >/dev/null; echo "discord is on"
               else set_value discord 0 >/dev/null; echo "discord is off"; fi ;;
            2) set_value discord_image "$(ask 'Picture name' "$(get discord_image)")" ;;
            3) if [ "$(get discord_act_images)" = "1" ]; then set_value discord_act_images 0
               else set_value discord_act_images 1; fi ;;
            4) set_value discord_language "$(ask 'Language code (en, de, fr, es, it, pl, ru, ko, zh, zh-TW), or empty for English' "$(get discord_language)")" ;;
            5) set_value discord_app "$(ask 'Application id (a number)' "$(get discord_app)")" ;;
            6) echo; grep -v '^[[:space:]]*$' "$mods" | grep -v '^[#;]' ;;
            0|"") break ;;
            *) echo "Not a number on the list." ;;
        esac
    done
}

case "${1:-menu}" in
    list) grep -v '^[[:space:]]*$' "$mods" | grep -v '^[#;]' ;;
    get) get "${2:?name}" ;;
    set) set_value "${2%%=*}" "${2#*=}" ;;
    unset) unset_value "${2:?name}" ;;
    menu|"") menu ;;
    *) echo "usage: $0 [data folder] list | get <name> | set <name>=<value> | unset <name>"; exit 2 ;;
esac
