#!/usr/bin/env bash
# D3RPC: find the game's data folder (the one that holds saves/ and logs/).
#
#   ./tools/find-data.sh                 search the likely places
#   ./tools/find-data.sh /path/to/games      search these folders instead
#   D3_DATA=/path ./tools/find-data.sh   this path wins, no search
#
# It prints the folder it picked. Exit 0: found. Exit 1: not found.
#
# A data folder is one with saves/ and one of saves/mods.txt, logs/d3.log or build/d3.
# A folder with our settings in it wins over one without.
set -uo pipefail

# Is this a data folder? 1: yes.
looks_like_data() {
    [ -d "$1/saves" ] || return 1
    [ -f "$1/saves/mods.txt" ] || [ -f "$1/logs/d3.log" ] || \
        [ -f "$1/build/d3" ] || [ -f "$1/build/d3.exe" ]
}

# Has the player used D3RPC's settings here?
has_our_settings() {
    [ -f "$1/saves/mods.txt" ] && grep -qi 'discord_app' "$1/saves/mods.txt" 2>/dev/null
}

if [ -n "${D3_DATA:-}" ]; then
    if looks_like_data "$D3_DATA"; then
        echo "$D3_DATA"
        exit 0
    fi
    echo "find-data: D3_DATA=$D3_DATA is not a data folder (no saves/ in it)" >&2
    exit 1
fi

roots=("$@")
if [ ${#roots[@]} -eq 0 ]; then
    here=$(cd "$(dirname "$0")" && pwd)
    roots=("$PWD" "$(dirname "$here")" "$HOME/Games" "$HOME/games" \
           "$HOME/.local/share/NSD3Recomp" "$HOME/.steam/steam/steamapps/common")
    for d in /mnt/*/; do
        [ -d "$d" ] && roots+=("${d%/}")
    done
    # Every Steam library's own folder, from Steam's list of them.
    while IFS= read -r lib; do
        [ -n "$lib" ] && roots+=("$lib/steamapps/common")
    done < <(grep -o '"path"[^"]*"[^"]*"' "$HOME/.steam/steam/steamapps/libraryfolders.vdf" 2>/dev/null |
             sed 's/.*"path"[^"]*"\([^"]*\)".*/\1/')
fi

found=()
for root in "${roots[@]}"; do
    [ -d "$root" ] || continue
    while IFS= read -r saves; do
        candidate=$(dirname "$saves")
        looks_like_data "$candidate" || continue
        skip=0
        for already in "${found[@]:-}"; do
            [ "$already" = "$candidate" ] && skip=1
        done
        [ "$skip" -eq 0 ] && found+=("$candidate")
    done < <(find "$root" -maxdepth 5 -type d -name saves 2>/dev/null | head -50)
done

if [ ${#found[@]} -eq 0 ]; then
    echo "find-data: no data folder found. Give its path: $0 /path/to/data" >&2
    exit 1
fi

pick=${found[0]}
for candidate in "${found[@]}"; do
    if has_our_settings "$candidate"; then
        pick=$candidate
        break
    fi
done

for candidate in "${found[@]}"; do
    [ "$candidate" = "$pick" ] || echo "find-data: also here: $candidate" >&2
done
echo "$pick"
exit 0
