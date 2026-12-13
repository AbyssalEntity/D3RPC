#!/usr/bin/env bash
# D3RPC: what the game asks Discord to show, and the picture key each name needs.
# Compare the key names with Rich Presence -> Art Assets on the Discord developer page.
# Also prints the last discord lines of the game's log.
#
#   ./check.sh /path/to/data [path to the NSD3Recomp folder]
#
# With the second path it also lists the five files and their short checksums, so you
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
assets=$(cd "$(dirname "$0")/../assets" 2>/dev/null && pwd) || assets="assets"

if [ ! -f "$mods" ]; then
    echo "No $mods yet. Start the game once: it makes the file."
    exit 1
fi

get() { awk -F'[[:space:]]*=[[:space:]]*' -v k="$1" '$1==k{print $2}' "$mods"; }

app=$(get discord_app)
image=$(get discord_image)
acts=$(get discord_act_images)
on=$(get discord)

echo "discord            ${on:-(not set: the presence is off)}"
echo "discord_app        ${app:-(not set: nothing is sent)}"
echo "discord_image      ${image:-(not set: no large picture)}"
echo "discord_act_images ${acts:-0}   (1: act1..act5 take over the large picture)"
echo
echo "Keys the game asks for, and the file to upload under each:"
if [ -n "$image" ]; then
    printf '  %-16s %s\n' "$image" "$assets/game.png"
fi
for d in normal hard expert master; do
    printf '  %-16s %s\n' "diff_$d" "$assets/diff_$d.png"
done
for i in $(seq 1 16); do
    printf '  %-16s %s\n' "diff_torment$i" "$assets/diff_torment$i.png"
done
printf '  %-16s %s\n' "act1 .. act5" "$assets/act1.jpg .. act5.jpg   (only with discord_act_images = 1)"
echo
if [ -f "$log" ]; then
    echo "Last discord lines in $log:"
    grep -i 'discord' "$log" | tail -6 || echo "  (none yet)"
else
    echo "No $log yet. Start the game."
fi

if [ -n "$recomp" ]; then
    echo
    echo "The five files in $recomp:"
    missing=0
    for f in src/host/discord.cpp src/host/presence_activity.h \
             src/host/mod_settings.cpp src/mods/presence.cpp \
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
for d in "${XDG_RUNTIME_DIR:-}" "${TMPDIR:-}" /tmp \
         "${HOME:-}/.var/app/com.discordapp.Discord" "${HOME:-}/snap/discord"; do
    [ -n "$d" ] || continue
    for s in "$d"/discord-ipc-*; do
        [ -S "$s" ] && found=$s && break
    done
    [ -n "$found" ] && break
done

echo
if [ -n "$found" ]; then
    echo "Discord: open (it talks at $found)"
else
    echo "Discord: not open. Start the Discord program, then start the game again."
fi

case "${on:-}" in
    1|on|yes|true) state=on ;;
    '') state="not set in $mods" ;;
    *) state="off ($on)" ;;
esac

echo
echo "RESULT: discord $state."
[ -n "$found" ] && [ "$state" = on ] && echo "        The presence should show within 15 seconds of the game starting."
exit 0
