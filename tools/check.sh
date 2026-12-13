#!/usr/bin/env bash
# D3RPC: what the game asks Discord to show, and the picture key each name needs.
# Compare the key names with Rich Presence -> Art Assets on the Discord developer page.
# Also prints the last discord lines of the game's log.
#
#   ./check.sh /path/to/data          (the folder that holds saves/ and logs/)
set -euo pipefail

data=${1:-}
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
