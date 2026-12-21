#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/.." && pwd)
dist=${1:-$root/dist}
python=${PYTHON:-python3}
case "$dist" in
    ""|"/"|"$root"|"$root/") echo "Refusing to use $dist as the output folder" >&2; exit 2 ;;
esac

linux_discord="$root/src/recomp/src/host/d3rpc_discord.inc"
windows_discord="$root/src/windows/host/discord.cpp"
[ -f "$linux_discord" ] || { echo "No $linux_discord"; exit 2; }
[ -f "$windows_discord" ] || { echo "No $windows_discord"; exit 2; }
[ -d "$root/blocks" ] || { echo "No $root/blocks"; exit 2; }

if [ "${D3RPC_REQUIRE_ASSETS:-0}" = "1" ] && ! compgen -G "$root/assets/diff_*.webp" > /dev/null; then
    echo "FAIL: assets/*.webp are missing but D3RPC_REQUIRE_ASSETS=1" >&2
    exit 2
fi

rm -rf "$dist"
mkdir -p "$dist/work"

stage_drop()
{
    local out=$1 system=$2 discord=$3 version
    mkdir -p "$out/settings" "$out/tools" "$out/files" "$out/blocks"

    cp "$root/LICENSE" "$root/NOTICE.txt" "$out/"
    cp "$root/docs/quick-start.md" "$out/README.txt"
    version=${D3RPC_RELEASE_VERSION:-$(tr -d '\r\n' < "$root/VERSION")}
    printf '%s\n' "$version" > "$out/VERSION"
    cp "$root/settings/mods.txt" "$out/settings/"
    cp -r "$root/src/recomp/." "$out/files/"
    cp "$discord" "$out/files/src/host/d3rpc_discord.inc"
    cp -r "$root/blocks/." "$out/blocks/"

    cp "$root/tools/d3rpc.py" "$root/tools/d3_data.py" "$root/tools/check.sh" \
       "$root/tools/find-data.sh" "$root/tools/settings.sh" "$root/tools/doctor.sh" \
       "$root/tools/install.sh" "$root/tools/overlay.py" "$out/tools/"
    chmod +x "$out/tools/"*.sh "$out/tools/d3rpc.py" "$out/tools/overlay.py"
    if [ "$system" = "Windows" ]; then
        cp "$root"/tools/windows/*.cmd "$root/tools/install.ps1" "$root/tools/install.cmd" "$out/tools/"
    fi

    "$python" "$here/make_manifest.py" --files "$out/files" --blocks "$out/blocks" \
        --release "$version" --out "$out/PATCHES.json"

    {
        printf 'D3RPC for NSD3Recomp\n\n'
        printf 'This add-only overlay is for %s: files/src/host/d3rpc_discord.inc is the %s Discord code.\n\n' \
            "$system" "$system"
        printf '%-46s %9s  %s\n' "path" "bytes" "sha256 (first 16)"
        (cd "$out" && find . -type f ! -name MANIFEST.txt -printf '%P\n' \
            | LC_ALL=C sort | while IFS= read -r f; do
            printf '%-46s %9s  %s\n' "$f" "$(stat -c%s "$f")" "$(sha256sum "$f" | cut -c1-16)"
        done)
    } > "$out/MANIFEST.txt"
}

if [ "${D3RPC_SKIP_ASSETS:-0}" != "1" ] && compgen -G "$root/assets/diff_*.webp" > /dev/null; then
    mkdir -p "$dist/work/D3RPC-assets"
    cp "$root"/assets/*.webp "$root/NOTICE.txt" "$dist/work/D3RPC-assets/"
    cp "$root/docs/assets.md" "$dist/work/D3RPC-assets/README.txt"
fi

: > "$dist/SHA256SUMS.txt"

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

rm -rf "$dist/work"

echo "== the zips"
ls -lh "$dist"/*.zip 2>/dev/null | awk '{print $5, $9}'
echo
cat "$dist/SHA256SUMS.txt"
