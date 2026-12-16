#!/usr/bin/env bash
# D3RPC: builds the release files from this repo.
#   dist/D3RPC-linux.zip             the drop-in for a Linux build
#   dist/D3RPC-windows.zip           the drop-in for a Windows build
#   dist/D3RPC-assets.zip            the pictures, for someone making their own app
#   dist/d3rpc-board.zip             the board bot deploy zip (bot/ source)
#
# Both drop-ins also hold LICENSE and NOTICE.txt; the assets zip holds NOTICE.txt.
# d3rpc-board.zip is built by bot/package.py; the same bot code, pictures and
# build tools give the same bytes. tools/updater.py verifies it with the rest.
# The two drop-ins hold the same files but one: the Discord code. Linux takes
# src/recomp/src/host/discord.cpp (a Unix socket); Windows takes src/windows/host/discord.cpp
# (the named pipe, with the Windows fixes explained in src/windows/README.txt). Each zip is
# built on its own, so the two have their own checksum.
#
#   ./tools/package.sh [output folder]
#   PYTHON=python ./tools/package.sh         another Python 3, if python3 is not on PATH
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)
dist=${1:-$root/dist}
python=${PYTHON:-python3}

linux_discord="$root/src/recomp/src/host/discord.cpp"
windows_discord="$root/src/windows/host/discord.cpp"
[ -f "$linux_discord" ] || { echo "No $linux_discord"; exit 2; }
[ -f "$windows_discord" ] || { echo "No $windows_discord"; exit 2; }
[ -f "$root/bot/package.py" ] || { echo "No $root/bot/package.py"; exit 2; }

if [ "${D3RPC_REQUIRE_ASSETS:-0}" = "1" ] && ! compgen -G "$root/assets/diff_*.webp" > /dev/null; then
    echo "FAIL: assets/*.webp are missing but D3RPC_REQUIRE_ASSETS=1" >&2
    exit 2
fi

rm -rf "$dist"
mkdir -p "$dist/work"

# One drop-in: the same files for both systems, then the system's own Discord code.
#   stage_drop <folder> <system> <discord.cpp>
stage_drop()
{
    local out=$1 system=$2 discord=$3
    mkdir -p "$out/settings" "$out/tools" "$out/src/recomp"

    cp "$root/README.txt" "$root/VERSION" "$root/LICENSE" "$root/NOTICE.txt" "$out/"
    cp "$root/settings/mods.txt" "$out/settings/"
    # The whole generated drop tree: src/ holds the payload, and a sync with an older
    # NSD3Recomp also writes CMakeLists.txt and cmake/DecompSources.cmake edits.
    cp -r "$root/src/recomp/." "$out/src/recomp/"
    cp "$discord" "$out/src/recomp/src/host/discord.cpp"
    # The tools a player runs: they find the data folder and read or change the settings.
    # One shared Python tool (tools/d3rpc.py) does the work; the shell scripts are thin
    # wrappers for Linux, and the Windows zip also gets the .cmd wrappers.
    cp "$root/tools/d3rpc.py" "$root/tools/check.sh" "$root/tools/find-data.sh" \
       "$root/tools/settings.sh" "$root/tools/doctor.sh" "$root/tools/install.sh" \
       "$out/tools/"
    chmod +x "$out/tools/"*.sh "$out/tools/d3rpc.py"
    if [ "$system" = "Windows" ]; then
        cp "$root"/tools/windows/*.cmd "$root/tools/install.ps1" "$out/tools/"
    fi

    {
        printf 'D3RPC for NSD3Recomp\n\n'
        printf 'This drop is for %s: src/recomp/src/host/discord.cpp is the %s Discord code.\n\n' \
            "$system" "$system"
        printf '%-46s %9s  %s\n' "path" "bytes" "sha256 (first 16)"
        (cd "$out" && find . -type f ! -name MANIFEST.txt -printf '%P\n' \
            | LC_ALL=C sort | while IFS= read -r f; do
            printf '%-46s %9s  %s\n' "$f" "$(stat -c%s "$f")" "$(sha256sum "$f" | cut -c1-16)"
        done)
    } > "$out/MANIFEST.txt"
}

# The WebP pictures, on their own. Only when the pictures are in the tree, so a clone
# without them still makes the two drop-in zips.
if compgen -G "$root/assets/diff_*.webp" > /dev/null; then
    mkdir -p "$dist/work/D3RPC-assets"
    cp "$root"/assets/*.webp "$root/assets/README.txt" "$root/NOTICE.txt" "$dist/work/D3RPC-assets/"
fi

: > "$dist/SHA256SUMS.txt"

# Both zips hold one folder called D3RPC (README.txt says so), so the folder is staged,
# zipped and made again for the other system.
stage_drop "$dist/work/D3RPC" "Linux" "$linux_discord"
"$python" "$here/make-zip.py" "$dist/work/D3RPC" "$dist/D3RPC-linux.zip" >> "$dist/SHA256SUMS.txt"
rm -rf "$dist/work/D3RPC"

stage_drop "$dist/work/D3RPC" "Windows" "$windows_discord"
"$python" "$here/make-zip.py" "$dist/work/D3RPC" "$dist/D3RPC-windows.zip" >> "$dist/SHA256SUMS.txt"
rm -rf "$dist/work/D3RPC"

if [ -d "$dist/work/D3RPC-assets" ]; then
    "$python" "$here/make-zip.py" "$dist/work/D3RPC-assets" "$dist/D3RPC-assets.zip" >> "$dist/SHA256SUMS.txt"
else
    echo "no pictures in assets/: D3RPC-assets.zip not built"
fi

# The board bot deploy zip: a separate file on every release; the same bytes
# while bot/ and the build tools are unchanged. It stays out of the drop-in zips.
"$python" "$root/bot/package.py" "$dist/d3rpc-board.zip" >> "$dist/SHA256SUMS.txt"

rm -rf "$dist/work"

echo "== the zips"
ls -lh "$dist"/*.zip 2>/dev/null | awk '{print $5, $9}'
echo
cat "$dist/SHA256SUMS.txt"
