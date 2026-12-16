#!/usr/bin/env bash
# D3RPC: what the game asks Discord to show, and the picture key each name needs.
# Compare the key names with Rich Presence -> Art Assets on the Discord developer page.
# Also prints the last discord and sheet lines of the game's log.
#
#   ./check.sh /path/to/data [path to the NSD3Recomp folder]
#
# With the second path it also lists the seven files and their short checksums, so you
# can compare them with MANIFEST.txt in the zip, and it says whether the Discord
# program is open.
set -euo pipefail

data=${1:-}
recomp=${2:-}
if [ -z "$data" ]; then
    # No path given: the data folder is found where it usually is (find-data.sh).
    data=$("$(dirname "$0")/find-data.sh" 2>/dev/null || true)
    [ -n "$data" ] && echo "Data folder: $data"
fi
if [ -z "$data" ]; then
    echo "usage: $0 <path to the game's data folder (it holds saves/ and logs/)>"
    exit 2
fi

mods="$data/saves/mods.txt"
log="$data/logs/d3.log"
assets=$(cd "$(dirname "$0")/../assets" 2>/dev/null && pwd) || assets=""
asset_file() {
    if [ -n "$assets" ]; then
        printf '%s/%s.webp' "$assets" "$1"
    else
        printf '%s.webp in D3RPC-assets.zip' "$1"
    fi
}

if [ ! -f "$mods" ]; then
    echo "No $mods yet. Start the game once: it makes the file."
    exit 1
fi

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

app=$(get discord_app)
image=$(get discord_image)
acts=$(get discord_act_images)
on=$(get discord)
sheet_url=$(get sheet_url)
sheet_key=$(get sheet_key)

echo "discord            ${on:-(not set: the presence is off)}"
echo "discord_app        ${app:-(not set: nothing is sent)}"
echo "discord_image      ${image:-(not set: no large picture)}"
echo "discord_act_images ${acts:-0}   (1: act1..act5 take over the large picture)"
if [ -n "$sheet_key" ]; then
    echo "sheet_url          ${sheet_url:-(not set: the sheet is off)}"
    echo "sheet_key          (set, ${#sheet_key} bytes)"
else
    echo "sheet_url          ${sheet_url:-(not set: the sheet is off)}"
    echo "sheet_key          (not set: the sheet is off)"
fi
echo
echo "Keys the game asks for, and the file to upload under each:"
if [ -n "$image" ]; then
    printf '  %-16s %s\n' "$image" "$(asset_file "$image")"
fi
for d in normal hard expert master; do
    printf '  %-16s %s\n' "diff_$d" "$(asset_file "diff_$d")"
done
for i in $(seq 1 16); do
    printf '  %-16s %s\n' "diff_torment$i" "$(asset_file "diff_torment$i")"
done
if [ -n "$assets" ]; then
    acts_hint="$assets/act1.webp .. act5.webp"
else
    acts_hint="act1.webp .. act5.webp in D3RPC-assets.zip"
fi
printf '  %-16s %s   (only with discord_act_images = 1)\n' "act1 .. act5" "$acts_hint"
echo
if [ -f "$log" ]; then
    echo "Last discord and sheet lines in $log:"
    # An old log may hold the key itself; never print it back.
    grep -i -e 'discord' -e 'sheet' "$log" \
        | sed -E 's/(mods:[[:space:]]+sheet_key[[:space:]]+).*/\1(hidden)/I' \
        | tail -6 || echo "  (none yet)"
else
    echo "No $log yet. Start the game."
fi

if [ -n "$recomp" ]; then
    echo
    echo "The seven files in $recomp:"
    missing=0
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
        echo "  (the short checksums should match the lines in MANIFEST.txt in the zip)"
    else
        echo "  Copy the zip's src folder onto $recomp, then build again."
    fi
fi

# Is the Discord program open?
found=""
for d in "${XDG_RUNTIME_DIR:-}" "${TMPDIR:-}" "${TMP:-}" "${TEMP:-}" /tmp; do
    [ -n "$d" ] || continue
    for sub in "" /app/com.discordapp.Discord /snap.discord; do
        for s in "$d$sub"/discord-ipc-*; do
            [ -S "$s" ] && found=$s && break 3
        done
    done
done

echo
if [ -n "$found" ]; then
    echo "Discord: open (it talks at $found)"
else
    echo "Discord: not open. Start the Discord program, then start the game again."
fi

case "$(printf '%s' "${on:-}" | tr '[:upper:]' '[:lower:]')" in
    '') state="not set in $mods" ;;
    0|-|off|false) state="off ($on)" ;;
    *) state=on ;;
esac

echo
if [ -n "$sheet_url" ] && [ -n "$sheet_key" ]; then
    echo "Sheet: on ($sheet_url). The log must say \"sheet: posted the sheet (HTTP 200)\"."
else
    echo "Sheet: off (needs sheet_url and sheet_key in mods.txt)."
fi

echo
echo "RESULT: discord $state."
[ -n "$found" ] && [ "$state" = on ] && echo "        The presence should show within 15 seconds of the game starting."
exit 0
