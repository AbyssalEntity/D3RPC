#!/usr/bin/env bash
set -u

PROG=${0##*/}
case "$PROG" in
    bash|sh|dash) PROG=install.sh ;;
esac
action=install
recomp=""
data=""
zip_file=""
release_dir=""
version=latest
version_given=0
system=""
system_given=0
skip_version_check=0
dry_run=0
no_build=0
repo_slug=${D3RPC_REPO:-AbyssalEntity/D3RPC}
base_url=${D3RPC_RELEASE_BASE_URL:-https://github.com/$repo_slug/releases}
data_module=""
data_module_tmp=""
zip_sum_ok=0
tmp=""

usage() {
    cat <<'EOF'
D3RPC installer: install, repair or uninstall the D3RPC drop on NSD3Recomp.

Usage:
  install.sh install   [options]
  install.sh repair    [options]
  install.sh uninstall [options] [--recomp DIR] [--data DIR]

Options:
  --recomp DIR         the NSD3Recomp folder (holds release.txt and src/recomp)
  --data DIR           the game data folder (holds saves/ or build/; with
                       RecompLauncher it is recompdata/ps4 or recompdata/switch)
  --release-dir DIR    a folder with D3RPC-linux.zip / D3RPC-windows.zip and
                       SHA256SUMS.txt (offline use)
  --zip FILE           one release zip; SHA256SUMS.txt must be beside it or in
                       --release-dir
  --version TAG        release tag to download (default: latest for your NSD3Recomp)
  --system linux|windows  which drop zip to use (default: from uname)
  --skip-version-check ignore a missing or different NSD3Recomp version
  --dry-run            show what would change, without writing files
  --no-build           do not rebuild the changed files after installing or removing
  -h, --help           show this help

Without --recomp or --data the installer searches near the current folder and
the usual game places. With both paths given it changes only the named folders.
Checksums are verified before anything is written. The uninstall removes added
files and marked blocks only when their text still matches what D3RPC added;
changed files and settings stay. It also removes settings lines that D3RPC added
and still match the saved state.   The installer rebuilds target d3 with the
NSD3Recomp toolchain after a change, when the setup's <data>/build folder exists.
A finished setup with <data>/build but no <data>/saves gets a saves folder.
When the game setup and a hero save exist, it also runs NSD3Recomp's
--prepare --server setup if the online server build is missing.
You do not need to start the game first.
EOF
}

die() {
    printf '%s: %s\n' "$PROG" "$*" >&2
    exit 1
}

say() {
    printf '%s\n' "$*"
}

warn() {
    printf '%s: warning: %s\n' "$PROG" "$*" >&2
}

while [ $# -gt 0 ]; do
    case "$1" in
        install|repair|uninstall)
            action=$1
            shift
            ;;
        --recomp)
            [ $# -ge 2 ] || die "--recomp needs a folder"
            recomp=$2
            shift 2
            ;;
        --data)
            [ $# -ge 2 ] || die "--data needs a folder"
            data=$2
            shift 2
            ;;
        --zip)
            [ $# -ge 2 ] || die "--zip needs a file"
            zip_file=$2
            shift 2
            ;;
        --release-dir)
            [ $# -ge 2 ] || die "--release-dir needs a folder"
            release_dir=$2
            shift 2
            ;;
        --version)
            [ $# -ge 2 ] || die "--version needs a tag"
            version=$2
            version_given=1
            shift 2
            ;;
        --system)
            [ $# -ge 2 ] || die "--system needs linux or windows"
            system=$2
            system_given=1
            shift 2
            ;;
        --skip-version-check)
            skip_version_check=1
            shift
            ;;
        --dry-run)
            dry_run=1
            shift
            ;;
        --no-build)
            no_build=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            die "unknown argument: $1 (use --help)"
            ;;
    esac
done

case "$action" in
    install|repair|uninstall) ;;
    *) die "action must be install, repair or uninstall" ;;
esac

if [ -z "$system" ]; then
    case "$(uname -s 2>/dev/null || printf Linux)" in
        MINGW*|MSYS*|CYGWIN*) system=windows ;;
        *) system=linux ;;
    esac
fi
case "$system" in
    linux|windows) ;;
    *) die "--system must be linux or windows" ;;
esac

abspath() {
    (cd "$1" 2>/dev/null && pwd -P)
}

looks_like_recomp() {
    [ -d "$1/src/recomp" ] || return 1
    [ -f "$1/src/recomp/CMakeLists.txt" ] || [ -f "$1/src/recomp/src/mods/dev.cpp" ]
}

find_recomp() {
    if [ -n "$recomp" ]; then
        [ -d "$recomp" ] || die "NSD3Recomp folder not found: $recomp"
        recomp=$(abspath "$recomp") || die "cannot read NSD3Recomp folder: $recomp"
        looks_like_recomp "$recomp" || die "not an NSD3Recomp folder (no src/recomp/CMakeLists.txt): $recomp"
        return 0
    fi
    local found=() roots=() root p rel abs item seen
    [ -n "${PWD:-}" ] && roots+=("$PWD")
    roots+=("$HOME/Games" "$HOME/games" "$HOME/.local/share/NSD3Recomp" \
            "$HOME/.steam/steam/steamapps/common")
    for p in /mnt/*/; do
        [ -d "$p" ] && roots+=("${p%/}")
    done
    for root in "${roots[@]}"; do
        [ -d "$root" ] || continue
        while IFS= read -r rel; do
            p=${rel%/release.txt}
            looks_like_recomp "$p" || continue
            [ -f "$p/release.txt" ] || continue
            head -n 1 "$p/release.txt" 2>/dev/null | grep -q '^NSD3Recomp ' || continue
            abs=$(abspath "$p") || continue
            seen=0
            for item in "${found[@]+"${found[@]}"}"; do
                [ "$item" = "$abs" ] && seen=1
            done
            [ "$seen" = 1 ] || found+=("$abs")
        done < <(find "$root" -maxdepth 5 -type f -name release.txt -print 2>/dev/null | head -50)
    done
    if [ ${#found[@]} -eq 0 ]; then
        die "no NSD3Recomp folder found. Give it with --recomp /path/to/NSD3Recomp"
    fi
    if [ ${#found[@]} -gt 1 ]; then
        die "several NSD3Recomp folders found: ${found[*]}. Choose one with --recomp"
    fi
    recomp=${found[0]}
}

try_fetch_url() {
    local url=$1 out=$2
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 2 --retry-delay 2 --connect-timeout 15 --max-time 300 -o "$out" "$url"
    elif command -v wget >/dev/null 2>&1; then
        wget -q --timeout=30 --tries=2 -O "$out" "$url"
    else
        return 1
    fi
}

fetch_url() {
    local url=$1 out=$2
    try_fetch_url "$url" "$out" || die "download failed: $url (is the repository public yet?)"
}

recomp_base_version() {
    local dir=$1 rel_file first
    rel_file="$dir/release.txt"
    [ -f "$rel_file" ] || return 0
    first=$(head -n 1 "$rel_file" | tr -d '\r')
    if [[ "$first" =~ ^NSD3Recomp[[:space:]]+v?([0-9]+\.[0-9]+\.[0-9]+) ]]; then
        printf '%s\n' "${BASH_REMATCH[1]}"
    fi
}

find_matching_tag() {
    local have=$1 dir=$2 json="$2/releases.json" py tag
    if [ -n "${D3RPC_RELEASES_JSON:-}" ] && [ -f "$D3RPC_RELEASES_JSON" ]; then
        cp "$D3RPC_RELEASES_JSON" "$json" || return 1
    elif ! try_fetch_url "${D3RPC_GITHUB_API:-https://api.github.com}/repos/$repo_slug/releases?per_page=100" "$json"; then
        return 1
    fi
    py=$(find_python) || return 1
    tag=$("$py" - "$json" "$have" 2>/dev/null <<'PY'
import json
import re
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
except Exception:
    sys.exit(2)
if isinstance(data, dict):
    data = data.get("releases")
if not isinstance(data, list):
    sys.exit(2)
best = None
for item in data:
    if not isinstance(item, dict) or item.get("draft") or item.get("prerelease"):
        continue
    name = item.get("tag_name")
    if not isinstance(name, str):
        continue
    m = re.match(r"^v?(\d+\.\d+\.\d+)-(\d+)$", name)
    if not m or m.group(1) != sys.argv[2]:
        continue
    n = int(m.group(2))
    if best is None or n > best[0]:
        best = (n, name)
if best is None:
    sys.exit(1)
print(best[1])
PY
    ) || return 1
    [ -n "$tag" ] || return 1
    printf '%s\n' "$tag"
}

find_python() {
    local py
    if [ -n "${recomp:-}" ]; then
        for py in "$recomp/toolchain/python/bin/python3" "$recomp/toolchain/python/bin/python"; do
            if [ -x "$py" ]; then
                printf '%s\n' "$py"
                return 0
            fi
        done
    fi
    for py in python3 python; do
        if command -v "$py" >/dev/null 2>&1; then
            printf '%s\n' "$py"
            return 0
        fi
    done
    return 1
}

find_local_data_tool() {
    local script_dir=""
    if [ -n "$data_module" ] && [ -f "$data_module" ]; then
        return 0
    fi
    if [ -n "${BASH_SOURCE[0]:-}" ]; then
        script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd) || script_dir=""
    fi
    if [ -n "${D3RPC_TOOLS_DIR:-}" ] && [ -f "$D3RPC_TOOLS_DIR/d3_data.py" ]; then
        data_module="$D3RPC_TOOLS_DIR/d3_data.py"
        return 0
    fi
    if [ -n "$script_dir" ] && [ -f "$script_dir/d3_data.py" ]; then
        data_module="$script_dir/d3_data.py"
        return 0
    fi
    if [ -f "$PWD/tools/d3_data.py" ]; then
        data_module="$PWD/tools/d3_data.py"
        return 0
    fi
    return 1
}

bootstrap_data_module_from_zip() {
    local py out
    [ -n "$zip_path" ] && [ -f "$zip_path" ] || return 1
    [ -n "$tmp" ] || return 1
    py=$(find_python) || return 1
    out="$tmp/d3_data.py"
    "$py" - "$zip_path" "$out" <<'PY' || return 1
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as z:
    with z.open("D3RPC/tools/d3_data.py") as src, open(sys.argv[2], "wb") as dst:
        dst.write(src.read())
PY
    data_module=$out
}

find_data_tool() {
    find_local_data_tool && return 0
    if [ "$zip_sum_ok" = 1 ] && bootstrap_data_module_from_zip; then
        return 0
    fi
    data_module_tmp=$(mktemp "${TMPDIR:-/tmp}/d3rpc-data.XXXXXX.py") || die "cannot make a temporary file for the data finder"
    data_module=$data_module_tmp
    fetch_url "https://raw.githubusercontent.com/$repo_slug/main/tools/d3_data.py" "$data_module"
}

find_data() {
    local py out
    if [ -n "$data" ]; then
        [ -d "$data" ] || die "data folder not found: $data"
        data=$(abspath "$data") || die "cannot read data folder: $data"
        if [ ! -d "$data/saves" ] && [ ! -f "$data/build/CMakeCache.txt" ] && \
           [ ! -f "$data/build/d3" ] && [ ! -f "$data/build/d3.exe" ]; then
            die "not a game data folder (no saves/ or setup build in it): $data"
        fi
        return 0
    fi
    py=$(find_python) || die "Python 3 is needed to find the game data folder"
    find_data_tool
    if ! out=$("$py" "$data_module" find --recomp "$recomp" --action "$action" --data-flag=--data --hint /path/to/data); then
        die "$out"
    fi
    data=$out
}

ensure_data_saves() {
    local report=${1:-0}
    if [ ! -d "$data/saves" ]; then
        mkdir -p "$data/saves" || die "cannot create $data/saves"
        report=1
    fi
    if [ "$report" = 1 ]; then
        say "Created $data/saves"
    fi
}

run_support() {
    local py out
    py=$(find_python) || { printf '%s\n' "python3 is needed to check the release files"; return 1; }
    find_data_tool
    if ! out=$("$py" "$data_module" "$@" 2>&1); then
        printf '%s\n' "$out"
        return 1
    fi
    printf '%s\n' "$out"
}

verify_zip_sum_shell() {
    local zip=$1 sums=$2 base want got=""
    [ -f "$sums" ] || die "no checksum file: $sums"
    base=$(basename "$zip")
    want=$(awk -v base="$base" '
        {
            name = $2
            sub(/^\*/, "", name)
            gsub(/\r/, "", name)
            if (name == base) { print tolower($1); exit }
        }' "$sums")
    [ -n "$want" ] || die "$sums has no checksum for $base"
    if command -v sha256sum >/dev/null 2>&1; then
        got=$(sha256sum "$zip" | awk '{print $1}')
    elif command -v shasum >/dev/null 2>&1; then
        got=$(shasum -a 256 "$zip" | awk '{print $1}')
    else
        die "need sha256sum or shasum to check the checksum of $base"
    fi
    [ -n "$got" ] || die "cannot hash $zip"
    if [ "$got" != "$want" ]; then
        die "checksum mismatch for $base: the file is not the published release (expected $want, got $got)"
    fi
}

verify_zip_sum() {
    local out
    if find_local_data_tool; then
        out=$(run_support verify-sums --zip "$1" --sums "$2") || die "${out:-cannot verify the checksum of $1}"
    else
        verify_zip_sum_shell "$1" "$2"
        out="checksum ok: $(basename "$1")"
    fi
    zip_sum_ok=1
    say "$out"
}

extract_zip() {
    local out
    if ! out=$(run_support extract-zip --zip "$1" --dest "$2"); then
        die "${out:-cannot unpack $1}"
    fi
}

verify_manifest() {
    local out
    if ! out=$(run_support verify-manifest --drop "$1"); then
        die "${out:-cannot check the release manifest of $1}"
    fi
}

check_recomp_version() {
    local dir=$1 rel_version=$2 base have="" rel_file first
    case "$rel_version" in
        *-*) base=${rel_version%-*} ;;
        *) base=$rel_version ;;
    esac
    rel_file="$dir/release.txt"
    if [ ! -f "$rel_file" ]; then
        if [ "$skip_version_check" = 1 ]; then
            warn "cannot check the NSD3Recomp version: $rel_file is missing; continuing because --skip-version-check"
            return 0
        fi
        die "cannot check the NSD3Recomp version: $rel_file is missing (use --skip-version-check to ignore)"
    fi
    first=$(head -n 1 "$rel_file" | tr -d '\r')
    if [[ "$first" =~ ^NSD3Recomp[[:space:]]+v?([0-9]+\.[0-9]+\.[0-9]+) ]]; then
        have=${BASH_REMATCH[1]}
    fi
    if [ -z "$have" ]; then
        if [ "$skip_version_check" = 1 ]; then
            warn "cannot read the NSD3Recomp version from $rel_file; continuing because --skip-version-check"
            return 0
        fi
        die "cannot read the NSD3Recomp version from $rel_file (first line: $first); use --skip-version-check to ignore"
    fi
    if [ "$have" != "$base" ]; then
        if [ "$skip_version_check" = 1 ]; then
            warn "D3RPC $rel_version is for NSD3Recomp v$base, but $dir has v$have; continuing because --skip-version-check"
            return 0
        fi
        die "D3RPC $rel_version is for NSD3Recomp v$base, but $dir has NSD3Recomp v$have. Use the matching D3RPC release for v$have, or update NSD3Recomp first."
    fi
    say "NSD3Recomp v$have matches D3RPC $rel_version"
}

resolve_release() {
    local want_zip="D3RPC-$system.zip" base
    if [ -n "$zip_file" ]; then
        [ -f "$zip_file" ] || die "zip file not found: $zip_file"
        zip_path=$(abspath "$(dirname "$zip_file")")/$(basename "$zip_file")
        base=$(basename "$zip_path")
        case "$base" in
            D3RPC-linux.zip|D3RPC-windows.zip) ;;
            *) die "expected D3RPC-linux.zip or D3RPC-windows.zip, got: $base" ;;
        esac
        if [ "$system_given" = 1 ] && [ "$base" != "$want_zip" ]; then
            die "--system $system needs $want_zip, got: $base"
        fi
        if [ -n "$release_dir" ] && [ -f "$release_dir/SHA256SUMS.txt" ]; then
            sums_path="$release_dir/SHA256SUMS.txt"
        else
            sums_path="$(dirname "$zip_path")/SHA256SUMS.txt"
        fi
        [ -f "$sums_path" ] || die "no SHA256SUMS.txt found beside $zip_path; pass --release-dir or put it beside the zip"
        return 0
    fi
    if [ -n "$release_dir" ]; then
        [ -d "$release_dir" ] || die "release folder not found: $release_dir"
        release_dir=$(abspath "$release_dir")
        zip_path="$release_dir/$want_zip"
        sums_path="$release_dir/SHA256SUMS.txt"
        [ -f "$zip_path" ] || die "no $want_zip in $release_dir"
        [ -f "$sums_path" ] || die "no SHA256SUMS.txt in $release_dir"
        return 0
    fi
    if [ "$version" != "latest" ]; then
        case "$version" in
            v*) ;;
            *) version="v$version" ;;
        esac
    fi
    if [ "$version" = "latest" ]; then
        download_base="$base_url/latest/download"
    else
        download_base="$base_url/download/$version"
    fi
    sums_path="$tmp/SHA256SUMS.txt"
    zip_path="$tmp/$want_zip"
    say "Downloading D3RPC release files ($version)..."
    fetch_url "$download_base/SHA256SUMS.txt" "$sums_path"
    fetch_url "$download_base/$want_zip" "$zip_path"
}

refresh_matching_release() {
    local release_version base have tag
    [ -n "$zip_file" ] && return 0
    [ -n "$release_dir" ] && return 0
    [ -f "$drop/VERSION" ] || return 0
    release_version=$(tr -d '\r\n' < "$drop/VERSION")
    [ -n "$release_version" ] || return 0
    [ "$skip_version_check" = 1 ] && return 0
    have=$(recomp_base_version "$recomp")
    [ -n "$have" ] || return 0
    base=${release_version%-*}
    [ "$base" != "$have" ] || return 0
    if ! tag=$(find_matching_tag "$have" "$tmp"); then
        if [ "$version_given" = 1 ]; then
            die "D3RPC $release_version is for NSD3Recomp v$base, but $recomp has NSD3Recomp v$have, and no matching D3RPC release tag was found for v$have; update NSD3Recomp first."
        fi
        die "D3RPC $release_version is for NSD3Recomp v$base, but $recomp has NSD3Recomp v$have. No matching D3RPC release tag was found for v$have; update NSD3Recomp first."
    fi
    if [ "$version_given" = 1 ]; then
        die "D3RPC $release_version is for NSD3Recomp v$base, but $recomp has NSD3Recomp v$have. Use --version $tag or update NSD3Recomp first."
    fi
    say "D3RPC $release_version is for NSD3Recomp v$base; downloading D3RPC $tag for NSD3Recomp v$have..."
    version=$tag
    rm -rf "$tmp/unpack" "$zip_path" "$sums_path" 2>/dev/null || true
    zip_sum_ok=0
    resolve_release
    verify_zip_sum "$zip_path" "$sums_path"
    extract_zip "$zip_path" "$tmp/unpack"
    drop="$tmp/unpack/D3RPC"
    [ -d "$drop" ] || die "release zip has no D3RPC folder"
}

find_cmake() {
    local bundled
    for bundled in "$recomp/toolchain/cmake/bin/cmake" "$recomp/toolchain/cmake/bin/cmake.exe"; do
        if [ -x "$bundled" ]; then
            printf '%s\n' "$bundled"
            return 0
        fi
    done
    if command -v cmake >/dev/null 2>&1; then
        command -v cmake
        return 0
    fi
    return 1
}

rebuild_after_change() {
    if [ "$no_build" = 1 ]; then
        say "Skipped the build (--no-build). Build target d3 in the game build and, when present, the server build before you start the game."
        return 0
    fi
    local builds=() build out line cmake_cmd="" rebuild_path="" rel dir
    if out=$(run_support build-dirs --data "$data" 2>/dev/null); then
        while IFS= read -r line; do
            [ -n "$line" ] && builds+=("$line")
        done <<< "$out"
    fi
    [ ${#builds[@]} -gt 0 ] || builds=("$data/build")
    for build in "${builds[@]}"; do
        if [ ! -f "$build/CMakeCache.txt" ]; then
            if [ -f "$build/d3" ] || [ -f "$build/d3.exe" ]; then
                say "The build folder $build has d3 but no CMakeCache.txt. Rebuild target d3 with the NSD3Recomp toolchain, or run its setup again."
            else
                say "No build folder found in $build. Finish the NSD3Recomp setup first; it makes the build tree before any game start."
            fi
            continue
        fi
        if [ ! -f "$build/build.ninja" ]; then
            if [ -f "$build/d3" ] || [ -f "$build/d3.exe" ]; then
                if [ "${build##*/}" = "build-server" ]; then
                    die "The build folder $build has CMakeCache.txt but no build.ninja. Rebuild the server with NSD3Recomp's --prepare --server setup (delete $data/built-server.txt first if setup says it is already built), then run repair again."
                fi
                say "The build folder $build has CMakeCache.txt but no build.ninja. Rebuild target d3 with the NSD3Recomp setup, or run its setup again."
            elif [ "${build##*/}" = "build-server" ]; then
                say "The build folder $build has CMakeCache.txt but no build.ninja; the installer will try the server setup to make the build tree."
            else
                say "The build folder $build has CMakeCache.txt but no build.ninja. Finish the NSD3Recomp setup first; it makes the build tree. Then run repair again."
            fi
            continue
        fi
        if [ -z "$cmake_cmd" ]; then
            if ! cmake_cmd=$(find_cmake); then
                warn "cmake is not on PATH and no bundled cmake was found in $recomp/toolchain; rebuild target d3 with CMake from the NSD3Recomp toolchain"
                return 0
            fi
            rebuild_path=$PATH
            for rel in llvm-mingw/bin llvm/bin cmake/bin ninja python python/Scripts python/bin glslang/bin ffmpeg/bin protoc/bin; do
                dir="$recomp/toolchain/$rel"
                if [ -d "$dir" ]; then
                    rebuild_path="$dir:$rebuild_path"
                fi
            done
        fi
        say "Building only changed files in $build ..."
        if ! PATH="$rebuild_path" "$cmake_cmd" --build "$build" --target d3; then
            die "cmake --build failed in $build; the files are changed but the build did not finish"
        fi
        say "Rebuild finished."
    done
}

server_setup_complete() {
    local server_build="$data/build-server" server_save="$data/server-save" server_stamp="$data/built-server.txt"
    [ -d "$server_save" ] && [ -f "$server_stamp" ] &&
        { [ -f "$server_build/d3" ] || [ -f "$server_build/d3.exe" ]; }
}

has_saved_hero() {
    local profile="$data/saves/44330000000000000000000000000001" hero
    [ -f "$profile/prefs.dat" ] || return 1
    [ -d "$profile/heroes" ] || return 1
    for hero in "$profile/heroes/"*.dat; do
        [ -f "$hero" ] && return 0
    done
    return 1
}

ensure_server_setup() {
    local server_build="$data/build-server" server_save="$data/server-save" server_stamp="$data/built-server.txt"
    local game_exe="$data/build/d3" launcher="$recomp/NSD3Recomp.sh" rc=0
    server_setup_complete && return 0
    say "Online host/join server setup is incomplete: $server_build/d3 (or d3.exe), $server_stamp and $server_save are needed."
    if ! has_saved_hero; then
        say "  Cannot set up the online server without a hero save in $data/saves."
        say "  Start the game, make a hero, close the game, then run this installer repair again."
        return 0
    fi
    if [ "$no_build" = 1 ]; then
        say "  Skipped the server setup because --no-build was given. Run NSD3Recomp's --prepare --server setup, then run this installer repair."
        return 0
    fi
    [ -f "$game_exe" ] || game_exe="$data/build/d3.exe"
    if [ ! -f "$data/built.txt" ] || [ ! -f "$data/build/CMakeCache.txt" ] || [ ! -f "$game_exe" ]; then
        say "  Cannot set up the online server automatically: the game setup build in $data/build is not ready."
        say "  Finish the NSD3Recomp setup first, then run this installer repair."
        return 0
    fi
    if [ ! -f "$launcher" ] && [ -f "$recomp/AppRun" ]; then
        launcher="$recomp/AppRun"
    fi
    if [ ! -f "$launcher" ]; then
        say "  Cannot find NSD3Recomp.sh in $recomp to run the server setup automatically."
        say "  Run NSD3Recomp's --prepare --server setup from its folder, then run this installer repair."
        return 0
    fi
    say "Building the online host/join server with NSD3Recomp (--prepare --server)..."
    if [ -x "$launcher" ]; then
        "$launcher" --prepare --server "--data=$data" || rc=$?
    else
        bash "$launcher" --prepare --server "--data=$data" || rc=$?
    fi
    if [ "$rc" -eq 0 ] && server_setup_complete; then
        say "Online host/join server setup is ready."
    else
        die "NSD3Recomp server setup did not finish (exit code $rc). The lines above show why. Run NSD3Recomp's --prepare --server setup, then run this installer repair."
    fi
}

apply_overlay() {
    local drop=$1 release_version=$2 py state_dir
    py=$(find_python) || die "python3 is needed to apply the D3RPC overlay"
    [ -f "$drop/tools/overlay.py" ] || die "release is incomplete: tools/overlay.py is missing"
    [ -f "$drop/tools/d3_data.py" ] || die "release is incomplete: tools/d3_data.py is missing"
    [ -f "$drop/PATCHES.json" ] || die "release is incomplete: PATCHES.json is missing"
    if [ "$dry_run" = 1 ]; then
        "$py" "$drop/tools/overlay.py" apply --recomp "$recomp" --data "$data" \
            --manifest "$drop/PATCHES.json" --drop "$drop" --dry-run || die "overlay check failed"
        say "Dry run: no files were changed."
        return 0
    fi
    local made_saves=0
    [ -d "$data/saves" ] || made_saves=1
    "$py" "$drop/tools/overlay.py" apply --recomp "$recomp" --data "$data" \
        --manifest "$drop/PATCHES.json" --drop "$drop" || die "overlay apply failed; no release files were changed by the installer after the error above"
    if [ "$made_saves" = 1 ]; then
        ensure_data_saves 1
    fi
    state_dir="$data/d3rpc-installer"
    if [ "$(abspath "$drop")" != "$(abspath "$state_dir/drop")" ]; then
        rm -rf "$state_dir/drop" || die "cannot replace $state_dir/drop"
        mkdir -p "$state_dir/drop" || die "cannot create $state_dir/drop"
        cp -R "$drop/." "$state_dir/drop/" || die "cannot keep the release files in $state_dir/drop"
        chmod +x "$state_dir/drop/tools/"*.sh 2>/dev/null || true
    fi
    say "D3RPC $release_version applied as an add-only overlay in $recomp"
    say "  added files and marked blocks are recorded in $state_dir/state.json"
    local mods_file=""
    if mods_file=$(run_support mods-file --data "$data" 2>/dev/null); then :; else
        mods_file="$data/saves/mods.txt"
    fi
    [ -n "$mods_file" ] || mods_file="$data/saves/mods.txt"
    say "  settings file: $mods_file"
    rebuild_after_change
    ensure_server_setup
    say "To undo: $PROG uninstall --data $(printf '%q' "$data")"
}

apply_drop() {
    local drop=$1 release_version
    release_version=$(tr -d '\r\n' < "$drop/VERSION" 2>/dev/null || true)
    [ -n "$release_version" ] || die "release is incomplete: VERSION is empty"
    verify_manifest "$drop"
    check_recomp_version "$recomp" "$release_version"
    [ -f "$drop/PATCHES.json" ] || die "release is incomplete: PATCHES.json is missing"
    apply_overlay "$drop" "$release_version"
}

state_json_recomp() {
    local state_file=$1 py
    py=$(find_python) || return 1
    "$py" - "$state_file" <<'PY' 2>/dev/null
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as f:
        data = json.load(f)
    recomp = data.get("recomp")
    if isinstance(recomp, str) and recomp:
        print(recomp)
except Exception:
    pass
PY
}

do_uninstall() {
    local state_dir="$data/d3rpc-installer"
    local state_file="$state_dir/state.json" py overlay
    [ -f "$state_file" ] || die "D3RPC is not installed by this installer (no $state_file)"
    if [ -f "$state_dir/drop/tools/d3_data.py" ]; then
        data_module="$state_dir/drop/tools/d3_data.py"
    fi
    py=$(find_python) || die "python3 is needed to remove the D3RPC overlay"
    if [ -z "$recomp" ]; then
        recomp=$(state_json_recomp "$state_file" || true)
    fi
    if [ -z "$recomp" ]; then
        find_recomp
    else
        [ -d "$recomp" ] || die "NSD3Recomp folder not found: $recomp"
        recomp=$(abspath "$recomp") || die "cannot read NSD3Recomp folder: $recomp"
    fi
    overlay="$state_dir/drop/tools/overlay.py"
    if [ ! -f "$overlay" ]; then
        local script_dir=""
        if [ -n "${BASH_SOURCE[0]:-}" ]; then
            script_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")" 2>/dev/null && pwd) || script_dir=""
        fi
        [ -n "$script_dir" ] && overlay="$script_dir/overlay.py"
    fi
    [ -f "$overlay" ] || die "overlay.py was not found; cannot uninstall safely"
    if [ "$dry_run" = 1 ]; then
        "$py" "$overlay" uninstall --recomp "$recomp" --data "$data" --dry-run || die "uninstall check failed"
        say "Dry run: no files were changed."
        return 0
    fi
    "$py" "$overlay" uninstall --recomp "$recomp" --data "$data" || die "overlay uninstall failed"
    rm -rf "$state_dir/drop" "$state_dir/backup" || die "cannot remove $state_dir"
    rmdir "$state_dir" 2>/dev/null || true
    rebuild_after_change
}

cleanup() {
    if [ -n "$tmp" ] && [ -d "$tmp" ]; then
        rm -rf "$tmp"
    fi
    if [ -n "$data_module_tmp" ] && [ -f "$data_module_tmp" ]; then
        rm -f "$data_module_tmp"
    fi
}
trap cleanup EXIT

if [ "$action" = "uninstall" ]; then
    if [ -z "$data" ] && [ -n "$recomp" ]; then
        [ -d "$recomp" ] || die "NSD3Recomp folder not found: $recomp"
        recomp=$(abspath "$recomp")
    fi
    find_data
    do_uninstall
    exit 0
fi

find_recomp

if [ "$action" = "repair" ] && [ -z "$zip_file" ] && [ -z "$release_dir" ] && [ "$version_given" -eq 0 ]; then
    find_data
    state_dir="$data/d3rpc-installer"
    if [ -f "$state_dir/state.json" ] && [ -d "$state_dir/drop" ]; then
        drop="$state_dir/drop"
        if [ -f "$drop/tools/d3_data.py" ]; then
            data_module="$drop/tools/d3_data.py"
        fi
        apply_drop "$drop"
        exit 0
    fi
    if [ ! -f "$state_dir/state.json" ]; then
        die "D3RPC has no installer state in $data; run install first, or give --zip FILE / --release-dir DIR"
    fi
fi

tmp=$(mktemp -d "${TMPDIR:-/tmp}/d3rpc-install.XXXXXX") || die "cannot make a temporary folder"
resolve_release
verify_zip_sum "$zip_path" "$sums_path"
extract_zip "$zip_path" "$tmp/unpack"
drop="$tmp/unpack/D3RPC"
[ -d "$drop" ] || die "release zip has no D3RPC folder"
refresh_matching_release
if [ -f "$drop/tools/d3_data.py" ]; then
    data_module="$drop/tools/d3_data.py"
fi
find_data
state_dir="$data/d3rpc-installer"
apply_drop "$drop"
