#!/usr/bin/env bash
# D3RPC: builds the release files from this repo.
#   dist/D3RPC-linux.zip             the drop-in (small), for a Linux or macOS build
#   dist/D3RPC-windows.zip           the same drop-in, for a Windows build
#   dist/D3RPC-assets.zip            the pictures, for someone making their own app
#
# The two drop-ins hold the same files: the code speaks the named pipe on Windows
# and the socket on Linux, so one set of files serves both. The names only tell the
# player which system the zip is for.
#
#   ./tools/package.sh [output folder]
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)
dist=${1:-$root/dist}

rm -rf "$dist"
mkdir -p "$dist/work/D3RPC/src" "$dist/work/D3RPC/settings" "$dist/work/D3RPC-assets"

# The drop-in.
cp "$root/README.txt" "$root/VERSION" "$dist/work/D3RPC/"
cp "$root/settings/mods.txt" "$dist/work/D3RPC/settings/"
cp -r "$root/src/recomp" "$dist/work/D3RPC/src/"
# The tools a player runs: they find the data folder and read or change the settings.
mkdir -p "$dist/work/D3RPC/tools"
cp "$root/tools/check.sh" "$root/tools/find-data.sh" "$root/tools/settings.sh" "$dist/work/D3RPC/tools/"
chmod +x "$dist/work/D3RPC/tools/"*.sh
{
    printf 'D3RPC for NSD3Recomp\n\n'
    printf '%-46s %9s  %s\n' "path" "bytes" "sha256 (first 16)"
    (cd "$dist/work/D3RPC" && find src tools -type f | sort | while read -r f; do
        printf '%-46s %9s  %s\n' "$f" "$(stat -c%s "$f")" "$(sha256sum "$f" | cut -c1-16)"
    done)
} > "$dist/work/D3RPC/MANIFEST.txt"

# The pictures, on their own. Only when the pictures are in the tree: they are
# attached to the first release and do not change, so a clone without them still
# makes the two drop-in zips.
if compgen -G "$root/assets/diff_*.png" > /dev/null; then
    cp "$root"/assets/*.png "$root"/assets/*.jpg "$root/assets/README.txt" "$dist/work/D3RPC-assets/"
    (cd "$dist/work/D3RPC-assets" && zip -qr "$dist/D3RPC-assets.zip" .)
else
    echo "no pictures in assets/: D3RPC-assets.zip not built"
fi

# One zip, two names: the files are the same, so the checksums are the same too.
(cd "$dist/work" && zip -qr "$dist/D3RPC-linux.zip" D3RPC)
cp "$dist/D3RPC-linux.zip" "$dist/D3RPC-windows.zip"
rm -rf "$dist/work"

(cd "$dist" && sha256sum *.zip > SHA256SUMS.txt)
ls -lh "$dist"/*.zip | awk '{print $5, $9}'
