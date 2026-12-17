#!/usr/bin/env bash
# D3RPC installer. Run install.sh --help for options.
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

usage() {
    cat <<'EOF'
D3RPC installer: install, repair or uninstall the D3RPC drop on NSD3Recomp.

Usage:
  install.sh install   [options]
  install.sh repair    [options]
  install.sh uninstall [options] [--recomp DIR] [--data DIR]

Options:
  --recomp DIR         the NSD3Recomp folder (holds release.txt and src/recomp)
  --data DIR           the game data folder (holds saves/mods.txt and logs/)
  --release-dir DIR    a folder with D3RPC-linux.zip / D3RPC-windows.zip and
                       SHA256SUMS.txt (offline use)
  --zip FILE           one release zip; SHA256SUMS.txt must be beside it or in
                       --release-dir
  --version TAG        release tag to download (default: latest)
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
and still match the saved state.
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

sha256_file() {
    local out
    if command -v sha256sum >/dev/null 2>&1; then
        out=$(sha256sum "$1" | awk '{print $1}') || return 1
    elif command -v shasum >/dev/null 2>&1; then
        out=$(shasum -a 256 "$1" | awk '{print $1}') || return 1
    else
        die "need sha256sum or shasum to check the release files"
    fi
    printf '%s\n' "$out"
}

in_list() {
    local want=$1 item
    local -n arr=$2
    for item in "${arr[@]+"${arr[@]}"}"; do
        [ "$item" = "$want" ] && return 0
    done
    return 1
}

add_unique() {
    local name=$1 value=$2
    local -n arr=$name
    if ! in_list "$value" "$name"; then
        arr+=("$value")
    fi
}

safe_rel() {
    case "$1" in
        ''|/*|\\*|../*|*/../*|*/..|..|[A-Za-z]:*) return 1 ;;
        *\\*) return 1 ;;
    esac
    return 0
}

looks_like_data() {
    [ -d "$1/saves" ] || return 1
    [ -f "$1/saves/mods.txt" ] || [ -f "$1/logs/d3.log" ] || \
        [ -f "$1/build/d3" ] || [ -f "$1/build/d3.exe" ]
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
    local found=() roots=() root p
    [ -n "${PWD:-}" ] && roots+=("$PWD")
    roots+=("$HOME/Games" "$HOME/games" "$HOME/.local/share/NSD3Recomp" \
            "$HOME/.steam/steam/steamapps/common")
    for p in /mnt/*/; do
        [ -d "$p" ] && roots+=("${p%/}")
    done
    for root in "${roots[@]}"; do
        [ -d "$root" ] || continue
        while IFS= read -r p; do
            looks_like_recomp "$p" || continue
            [ -f "$p/release.txt" ] || continue
            head -n 1 "$p/release.txt" 2>/dev/null | grep -q '^NSD3Recomp ' || continue
            add_unique found "$(abspath "$p")"
        done < <(find "$root" -maxdepth 5 -type f -name release.txt -printf '%h\n' 2>/dev/null | head -50)
    done
    if [ ${#found[@]} -eq 0 ]; then
        die "no NSD3Recomp folder found. Give it with --recomp /path/to/NSD3Recomp"
    fi
    if [ ${#found[@]} -gt 1 ]; then
        die "several NSD3Recomp folders found: ${found[*]}. Choose one with --recomp"
    fi
    recomp=${found[0]}
}

find_data() {
    if [ -n "$data" ]; then
        [ -d "$data" ] || die "data folder not found: $data"
        data=$(abspath "$data") || die "cannot read data folder: $data"
        [ -d "$data/saves" ] || die "not a game data folder (no saves/ in it): $data"
        return 0
    fi
    local found=() candidates=() roots=() hit parent
    if [ -n "${D3_DATA:-}" ]; then
        if looks_like_data "$D3_DATA"; then
            data=$(abspath "$D3_DATA")
            return 0
        fi
        die "D3_DATA=$D3_DATA is not a data folder (no saves/ in it)"
    fi
    if [ -n "$recomp" ]; then
        parent=$(dirname "$recomp")
        candidates=("$recomp/recompdata" "$parent/recompdata" "$parent/data")
        [ -n "${PWD:-}" ] && candidates+=("$PWD/recompdata")
        for hit in "${candidates[@]}"; do
            [ -d "$hit" ] || continue
            if looks_like_data "$hit"; then
                add_unique found "$(abspath "$hit")"
            fi
        done
        if [ ${#found[@]} -eq 0 ] && [ -d "$parent" ]; then
            while IFS= read -r hit; do
                looks_like_data "$hit" || continue
                add_unique found "$(abspath "$hit")"
            done < <(find "$parent" -maxdepth 4 -type d -name saves -printf '%h\n' 2>/dev/null | head -20)
        fi
    else
        roots+=("$PWD" "$HOME/Games" "$HOME/games" "$HOME/.local/share/NSD3Recomp" \
                "$HOME/.steam/steam/steamapps/common")
        for hit in /mnt/*/; do
            [ -d "$hit" ] && roots+=("${hit%/}")
        done
        for root in "${roots[@]}"; do
            [ -d "$root" ] || continue
            while IFS= read -r hit; do
                looks_like_data "$hit" || continue
                add_unique found "$(abspath "$hit")"
            done < <(find "$root" -maxdepth 5 -type d -name saves -printf '%h\n' 2>/dev/null | head -50)
        done
    fi
    if [ ${#found[@]} -eq 0 ]; then
        die "no game data folder found. Start NSD3Recomp once, or give it with --data /path/to/data"
    fi
    if [ ${#found[@]} -gt 1 ]; then

        local picked=""
        for hit in "${found[@]}"; do
            if [ -f "$hit/d3rpc-installer/state" ] || [ -f "$hit/d3rpc-installer/state.json" ]; then
                picked=$hit
                break
            fi
        done
        if [ -z "$picked" ] && [ "$action" != "uninstall" ]; then
            local with_settings=()
            for hit in "${found[@]}"; do
                if [ -f "$hit/saves/mods.txt" ] && grep -qi 'discord_app' "$hit/saves/mods.txt" 2>/dev/null; then
                    with_settings+=("$hit")
                fi
            done
            if [ ${#with_settings[@]} -eq 1 ]; then
                picked=${with_settings[0]}
            fi
        fi
        [ -n "$picked" ] || die "several game data folders found: ${found[*]}. Choose one with --data"
        data=$picked
    else
        data=${found[0]}
    fi
}

fetch_url() {
    local url=$1 out=$2
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL --retry 2 -o "$out" "$url" || die "download failed: $url (is the repository public yet?)"
    elif command -v wget >/dev/null 2>&1; then
        wget -q -O "$out" "$url" || die "download failed: $url (is the repository public yet?)"
    else
        die "need curl or wget to download $url"
    fi
}

verify_zip_sum() {
    local zip=$1 sums=$2 base want="" got line hash name
    [ -f "$sums" ] || die "no checksum file: $sums"
    base=$(basename "$zip")
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        line=${line#"${line%%[![:space:]]*}"}
        [ -n "$line" ] || continue
        hash=${line%%[[:space:]]*}
        name=${line#"$hash"}
        name=${name# }
        name=${name#\*}
        name=${name# }
        [ "$name" = "$base" ] && want=$hash
    done < "$sums"
    [ -n "$want" ] || die "$sums has no checksum for $base"
    got=$(sha256_file "$zip") || die "cannot hash $zip"
    want=$(printf '%s' "$want" | tr 'A-F' 'a-f')
    got=$(printf '%s' "$got" | tr 'A-F' 'a-f')
    [ "$want" = "$got" ] || die "checksum mismatch for $base: the file is not the published release (expected $want, got $got)"
    say "checksum ok: $base"
}

extract_zip() {
    local zip=$1 dest=$2
    mkdir -p "$dest"
    if command -v python3 >/dev/null 2>&1; then
        python3 - "$zip" "$dest" <<'PY' || die "cannot unpack $zip"
import os
import stat
import sys
import zipfile

zpath, dest = sys.argv[1], sys.argv[2]
with zipfile.ZipFile(zpath) as z:
    for info in z.infolist():
        name = info.filename
        norm = name.replace("\\", "/")
        if (norm.startswith("/") or (len(norm) > 1 and norm[1] == ":") or
                ".." in norm.split("/")):
            raise SystemExit("unsafe path in zip: %s" % name)
    z.extractall(dest)
    for info in z.infolist():
        mode = (info.external_attr >> 16) & 0o777
        if info.is_dir():
            continue
        path = os.path.join(dest, info.filename)
        if not os.path.isfile(path):
            continue
        if mode & 0o111:
            os.chmod(path, 0o755)
        elif mode:
            os.chmod(path, 0o644)
PY
    elif command -v unzip >/dev/null 2>&1; then
        local entry list
        list=$(unzip -Z1 "$zip") || die "cannot list $zip"
        while IFS= read -r entry; do
            [ -n "$entry" ] || continue
            safe_rel "$entry" || die "unsafe path in zip: $entry"
        done <<< "$list"
        unzip -q "$zip" -d "$dest" || die "cannot unpack $zip"
    else
        die "need python3 or unzip to unpack $zip"
    fi
}

verify_manifest() {   # verify_manifest <drop folder>
    local drop=$1 manifest="$1/MANIFEST.txt" line rel size short file actual_size actual_short count=0 in_entries=0
    local -A listed=()
    [ -f "$manifest" ] || die "release is incomplete: MANIFEST.txt is missing"
    [ -f "$drop/VERSION" ] || die "release is incomplete: VERSION is missing"
    [ -f "$drop/LICENSE" ] || die "release is incomplete: LICENSE is missing"
    [ -f "$drop/NOTICE.txt" ] || die "release is incomplete: NOTICE.txt is missing"
    if [ ! -d "$drop/src/recomp" ]; then
        if [ ! -d "$drop/files" ] || [ ! -f "$drop/PATCHES.json" ] || [ ! -f "$drop/tools/overlay.py" ]; then
            die "release is incomplete: src/recomp or overlay files are missing"
        fi
    fi
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        if [[ "$line" =~ ^path[[:space:]]+bytes[[:space:]]+sha256 ]]; then
            in_entries=1
            continue
        fi
        if [[ "$line" =~ ^([^[:space:]]+)[[:space:]]+([0-9]+)[[:space:]]+([0-9a-f]{16})$ ]]; then
            rel=${BASH_REMATCH[1]}
            size=${BASH_REMATCH[2]}
            short=${BASH_REMATCH[3]}
            safe_rel "$rel" || die "MANIFEST.txt has an unsafe path: $rel"
            file="$drop/$rel"
            [ -f "$file" ] || die "release is incomplete: MANIFEST.txt lists a missing file: $rel"
            actual_size=$(wc -c < "$file" | tr -d ' ')
            [ "$actual_size" = "$size" ] || die "release file has the wrong size: $rel"
            actual_short=$(sha256_file "$file" | cut -c1-16) || die "cannot hash $file"
            [ "$actual_short" = "$short" ] || die "release file has the wrong checksum: $rel"
            listed["$rel"]=1
            count=$((count + 1))
        elif [ "$in_entries" = 1 ] && [ -n "${line//[[:space:]]/}" ]; then
            die "MANIFEST.txt has a malformed line: $line"
        fi
    done < "$manifest"
    [ "$count" -gt 0 ] || die "MANIFEST.txt has no file entries"
    while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        [ -n "${listed[$rel]+x}" ] || die "MANIFEST.txt does not list $rel"
    done < <(cd "$drop" && find . -type f ! -name MANIFEST.txt -printf '%P\n' | LC_ALL=C sort)
}

check_recomp_version() {   # check_recomp_version <recomp> <release version>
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

# State kept under <data>/d3rpc-installer:
#   state       one "kind<TAB>value" line per record
#   backup/     the NSD3Recomp files replaced on the first install
#   drop/       the release drop (LICENSE, NOTICE.txt, VERSION, ...) last installed
state_version=""
state_recomp=""
state_data=""
orig_exists=()
orig_missing=()
installed=()
added_setting_keys=()
added_setting_values=()

load_state() {
    local state_file=$1 kind value pending_key=""
    [ -f "$state_file" ] || return 1
    while IFS=$'\t' read -r kind value || [ -n "$kind" ]; do
        kind=${kind%$'\r'}
        value=${value%$'\r'}
        case "$kind" in
            version) state_version=$value ;;
            recomp) state_recomp=$value ;;
            data) state_data=$value ;;
            orig_exists) orig_exists+=("$value") ;;
            orig_missing) orig_missing+=("$value") ;;
            installed) installed+=("$value") ;;
            added_setting_key) pending_key=$value ;;
            added_setting_value)
                added_setting_keys+=("$pending_key")
                added_setting_values+=("$value")
                pending_key=""
                ;;
        esac
    done < "$state_file"
    return 0
}

write_state() {
    local state_file=$1 rel i tmp
    tmp="$state_file.tmp.$$"
    {
        printf 'version\t%s\n' "$state_version"
        printf 'recomp\t%s\n' "$state_recomp"
        printf 'data\t%s\n' "$state_data"
        for rel in "${orig_exists[@]+"${orig_exists[@]}"}"; do
            printf 'orig_exists\t%s\n' "$rel"
        done
        for rel in "${orig_missing[@]+"${orig_missing[@]}"}"; do
            printf 'orig_missing\t%s\n' "$rel"
        done
        for rel in "${installed[@]+"${installed[@]}"}"; do
            printf 'installed\t%s\n' "$rel"
        done
        for i in "${!added_setting_keys[@]}"; do
            printf 'added_setting_key\t%s\n' "${added_setting_keys[$i]}"
            printf 'added_setting_value\t%s\n' "${added_setting_values[$i]}"
        done
    } > "$tmp" || die "cannot write $state_file"
    mv "$tmp" "$state_file" || die "cannot save $state_file"
}

mods_has_key() {   # mods_has_key <mods file> <name>
    awk -v name="$2" '
        {
            line = $0
            sub(/\r$/, "", line)
            sub(/^[ \t]+/, "", line)
            if (line == "") next
            c = substr(line, 1, 1)
            if (c == "#" || c == ";" || c == "[") next
            split(line, kv, /[ \t=]+/)
            if (kv[1] == name) found = 1
        }
        END { exit(found ? 0 : 1) }
    ' "$1"
}

mods_add_setting() {   # mods_add_setting <mods file> <name> <value>
    local mods=$1 name=$2 value=$3 newline=$'\n' last
    if grep -q $'\r' "$mods" 2>/dev/null; then
        newline=$'\r\n'
    fi
    if [ -s "$mods" ]; then
        last=$(tail -c 1 "$mods" | od -An -tuC | tr -d ' \n')
        if [ "$last" != "10" ] && [ "$last" != "13" ]; then
            printf '%s' "$newline" >> "$mods" || return 1
        fi
    fi
    printf '%s = %s%s' "$name" "$value" "$newline" >> "$mods" || return 1
}

merge_settings() {   # merge_settings <drop settings file>
    local settings=$1 line key value tmp changed=0
    local mods_file="$data/saves/mods.txt"
    [ -f "$settings" ] || die "release is incomplete: settings/mods.txt is missing"
    [ -d "$data/saves" ] || die "not a game data folder (no saves/ in it): $data"
    if [ ! -f "$mods_file" ]; then
        : > "$mods_file" || die "cannot create $mods_file"
    fi
    tmp=$(mktemp "$mods_file.d3rpc-tmp.XXXXXX") || die "cannot make a temporary settings file"
    cp -p "$mods_file" "$tmp" || { rm -f "$tmp"; die "cannot copy $mods_file"; }
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        [ -n "$line" ] || continue
        case "$line" in
            '#'*|';'*|'['*) continue ;;
        esac
        case "$line" in
            *=*) ;;
            *) continue ;;
        esac
        key=${line%%=*}
        value=${line#*=}
        key=$(printf '%s' "$key" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
        value=$(printf '%s' "$value" | sed 's/^[[:space:]]*//; s/[[:space:]]*$//')
        [ -n "$key" ] || continue
        if mods_has_key "$mods_file" "$key"; then
            continue
        fi
        if mods_has_key "$tmp" "$key"; then
            continue
        fi
        mods_add_setting "$tmp" "$key" "$value" || { rm -f "$tmp"; die "cannot add $key to $mods_file"; }
        changed=1
        if ! in_list "$key" added_setting_keys; then
            added_setting_keys+=("$key")
            added_setting_values+=("$value")
        fi
        say "settings: added $key = $value to $mods_file"
    done < "$settings"
    if [ "$changed" = 1 ]; then
        mv "$tmp" "$mods_file" || { rm -f "$tmp"; die "cannot save $mods_file"; }
    else
        rm -f "$tmp"
    fi
}

remove_one_setting() {   # remove_one_setting <mods file> <name> <value>
    local mods=$1 name=$2 value=$3 tmp out
    tmp=$(mktemp "$mods.d3rpc-tmp.XXXXXX") || return 1
    chmod --reference="$mods" "$tmp" 2>/dev/null || true
    awk -v name="$name" -v val="$value" '
        {
            orig = $0
            line = $0
            sub(/\r$/, "", line)
            trimmed = line
            sub(/^[ \t]+/, "", trimmed)
            keep = 1
            if (trimmed != "") {
                c = substr(trimmed, 1, 1)
                if (c != "#" && c != ";" && c != "[") {
                    split(trimmed, kv, /[ \t=]+/)
                    if (kv[1] == name) {
                        cur = trimmed
                        sub(/^[^ \t=]+[ \t]*=?[ \t]*/, "", cur)
                        sub(/[ \t]+$/, "", cur)
                        if (cur == val) keep = 0
                    }
                }
            }
            if (keep) print orig
        }
    ' "$mods" > "$tmp" || { rm -f "$tmp"; return 1; }
    if cmp -s "$tmp" "$mods"; then
        rm -f "$tmp"
        return 0
    fi
    out=$tmp
    mv "$out" "$mods" || { rm -f "$out"; return 1; }
}

resolve_release() {   # sets zip_path and sums_path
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

is_menu_patch_file() {
    case "$1" in
        src/mods/mod_rows.h|src/mods/options_page.inc) return 0 ;;
    esac
    return 1
}

replace_menu_file() {   # replace_menu_file <file> <tmp>
    local file=$1 tmp=$2
    chmod --reference="$file" "$tmp" 2>/dev/null || true
    mv "$tmp" "$file" || { rm -f "$tmp"; die "cannot write $file"; }
}

patch_menu_rows_file() {   # patch_menu_rows_file <mod_rows.h>
    local file=$1 part
    grep -Fq '#include "d3rpc_options.h"' "$file" && return 0
    part="$file.d3rpc-tmp.$$"
    if ! awk '
        { lines[NR] = $0 }
        END {
            at = 0
            for (i = NR; i >= 1; i--) {
                line = lines[i]
                sub(/\r$/, "", line)
                if (line == "}  // namespace D3ModRows") { at = i; break }
            }
            if (at == 0) exit 2
            for (i = 1; i <= NR; i++) {
                if (i == at) {
                    print "// D3RPC: the rows of the in-game Mods > D3RPC page."
                    print "#include \"d3rpc_options.h\""
                    print ""
                }
                print lines[i]
            }
        }' "$file" > "$part"; then
        rm -f "$part"
        die "cannot add the Mods > D3RPC rows to $file (is mod_rows.h changed?)"
    fi
    replace_menu_file "$file" "$part"
}

patch_menu_options_file() {   # patch_menu_options_file <options_page.inc>
    local file=$1 part
    if ! grep -Fq 'const int32 PAGE_D3RPC = cnModPages - 1;' "$file"; then
        if grep -Fq 'PAGE_D3RPC' "$file"; then
            die "cannot add PAGE_D3RPC to $file: its name is already used"
        fi
        part="$file.d3rpc-tmp.$$"
        if ! awk '
            { lines[NR] = $0 }
            END {
                at = 0
                for (i = 1; i <= NR; i++) {
                    line = lines[i]
                    sub(/\r$/, "", line)
                    if (line == "const int32 cnModPages = (int32)(sizeof(sgarModPages) / sizeof(sgarModPages[0]));") { at = i; break }
                }
                if (at == 0) exit 2
                for (i = 1; i <= NR; i++) {
                    print lines[i]
                    if (i == at) print "const int32 PAGE_D3RPC = cnModPages - 1;  // D3RPC: its page is always added last"
                }
            }' "$file" > "$part"; then
            rm -f "$part"
            die "cannot add PAGE_D3RPC to $file (is cnModPages changed?)"
        fi
        replace_menu_file "$file" "$part"
    fi
    if ! grep -Fq 'D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),' "$file"; then
        if grep -Fq 'Mods: D3RPC' "$file"; then
            die "cannot add the Mods > D3RPC page to $file: its name is already used"
        fi
        part="$file.d3rpc-tmp.$$"
        if ! awk '
            { lines[NR] = $0 }
            END {
                inside = 0; at = 0
                for (i = 1; i <= NR; i++) {
                    line = lines[i]
                    sub(/\r$/, "", line)
                    if (line == "const ModPage sgarModPages[] = {") { inside = 1; continue }
                    if (inside && line == "};") { at = i; break }
                }
                if (at == 0) exit 2
                for (i = 1; i <= NR; i++) {
                    if (i == at) print "    D3_MOD_PAGE(\"Mods: D3RPC\", kD3RpcRows, -1, -1),  // PAGE_D3RPC"
                    print lines[i]
                }
            }' "$file" > "$part"; then
            rm -f "$part"
            die "cannot add the Mods > D3RPC page to $file (is sgarModPages changed?)"
        fi
        replace_menu_file "$file" "$part"
    fi
    if ! grep -Fq 'if (nPage == PAGE_D3RPC) return;' "$file"; then
        part="$file.d3rpc-tmp.$$"
        if ! awk '
            { lines[NR] = $0 }
            END {
                at = 0
                for (i = 1; i < NR; i++) {
                    line = lines[i]
                    sub(/\r$/, "", line)
                    nextline = lines[i + 1]
                    sub(/\r$/, "", nextline)
                    if (line == "void sAddRestart(SelectionArray & tList, int32 nPage)" && nextline == "{") { at = i + 1; break }
                }
                if (at == 0) exit 2
                for (i = 1; i <= NR; i++) {
                    print lines[i]
                    if (i == at) print "    if (nPage == PAGE_D3RPC) return;  // D3RPC: its rows need no restart"
                }
            }' "$file" > "$part"; then
            rm -f "$part"
            die "cannot skip Restart now for the D3RPC page in $file (is sAddRestart changed?)"
        fi
        replace_menu_file "$file" "$part"
    fi
    if ! grep -Fq 'tSelection.m_eOptionID == MOD_TAB + PAGE_D3RPC' "$file"; then
        part="$file.d3rpc-tmp.$$"
        if ! awk '
            { lines[NR] = $0 }
            END {
                at = 0
                for (i = 1; i <= NR; i++) {
                    line = lines[i]
                    sub(/\r$/, "", line)
                    if (line == "    if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)") { at = i; break }
                }
                if (at == 0) exit 2
                for (i = 1; i <= NR; i++) {
                    if (i == at) {
                        print "    if ((int32)tSelection.m_eOptionID == MOD_TAB + PAGE_D3RPC && !d3_mods_reverted())"
                        print "    {"
                        print "        return CRefString(\"Discord presence: what your friends see on your Discord profile.\");"
                        print "    }"
                    }
                    print lines[i]
                }
            }' "$file" > "$part"; then
            rm -f "$part"
            die "cannot add the D3RPC page description to $file (is D3ModOptionsTooltip changed?)"
        fi
        replace_menu_file "$file" "$part"
    fi
}

stage_menu_files() {   # stage_menu_files <recomp> <drop>
    local recomp=$1 drop=$2 rel dest staged
    menu_stage="$data/.d3rpc-menu-stage.$$"
    rm -rf "$menu_stage" || die "cannot reset the menu staging folder"
    mkdir -p "$menu_stage" || die "cannot create the menu staging folder"
    for rel in src/mods/mod_rows.h src/mods/options_page.inc; do
        dest="$recomp/src/recomp/$rel"
        staged="$menu_stage/${rel##*/}"
        if [ -f "$dest" ]; then
            cp -p "$dest" "$staged" || die "cannot stage $dest"
        else
            cp -p "$drop/src/recomp/$rel" "$staged" || die "release is incomplete: missing src/recomp/$rel"
        fi
    done
    patch_menu_rows_file "$menu_stage/mod_rows.h"
    patch_menu_options_file "$menu_stage/options_page.inc"
}

find_python() {
    local py
    for py in python3 python; do
        if command -v "$py" >/dev/null 2>&1; then
            printf '%s\n' "$py"
            return 0
        fi
    done
    return 1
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
        say "Skipped the build (--no-build). Build NSD3Recomp again before you start the game."
        return 0
    fi
    if [ ! -f "$data/build/CMakeCache.txt" ]; then
        say "No build folder found in $data/build. One full build is needed before the game can use the changes."
        return 0
    fi
    local cmake_cmd rebuild_path rel dir
    if ! cmake_cmd=$(find_cmake); then
        warn "cmake is not on PATH and no bundled cmake was found in $recomp/toolchain; rebuild with $recomp/NSD3Recomp.sh --rebuild --data=$data"
        return 0
    fi
    rebuild_path=$PATH
    for rel in llvm-mingw/bin llvm/bin cmake/bin ninja python python/Scripts python/bin glslang/bin ffmpeg/bin protoc/bin; do
        dir="$recomp/toolchain/$rel"
        if [ -d "$dir" ]; then
            rebuild_path="$dir:$rebuild_path"
        fi
    done
    say "Building only changed files in $data/build ..."
    if ! PATH="$rebuild_path" "$cmake_cmd" --build "$data/build" --target d3; then
        die "cmake --build failed; the files are changed but the game was not rebuilt"
    fi
    say "Rebuild finished."
}

apply_overlay() {   # apply_overlay <drop folder> <release version>
    local drop=$1 release_version=$2 py state_dir
    py=$(find_python) || die "python3 is needed to apply the D3RPC overlay"
    [ -f "$drop/tools/overlay.py" ] || die "release is incomplete: tools/overlay.py is missing"
    [ -f "$drop/PATCHES.json" ] || die "release is incomplete: PATCHES.json is missing"
    if [ "$dry_run" = 1 ]; then
        "$py" "$drop/tools/overlay.py" apply --recomp "$recomp" --data "$data" \
            --manifest "$drop/PATCHES.json" --drop "$drop" --dry-run || die "overlay check failed"
        say "Dry run: no files were changed."
        return 0
    fi
    "$py" "$drop/tools/overlay.py" apply --recomp "$recomp" --data "$data" \
        --manifest "$drop/PATCHES.json" --drop "$drop" || die "overlay apply failed; no release files were changed by the installer after the error above"
    state_dir="$data/d3rpc-installer"
    if [ "$(abspath "$drop")" != "$(abspath "$state_dir/drop")" ]; then
        rm -rf "$state_dir/drop" || die "cannot replace $state_dir/drop"
        mkdir -p "$state_dir/drop" || die "cannot create $state_dir/drop"
        cp -R "$drop/." "$state_dir/drop/" || die "cannot keep the release files in $state_dir/drop"
        chmod +x "$state_dir/drop/tools/"*.sh 2>/dev/null || true
    fi
    say "D3RPC $release_version applied as an add-only overlay in $recomp"
    say "  added files and marked blocks are recorded in $state_dir/state.json"
    say "  settings file: $data/saves/mods.txt"
    rebuild_after_change
    say "To undo: $PROG uninstall --data $(printf '%q' "$data")"
}

apply_drop() {   # apply_drop <drop folder>
    local drop=$1 rel dest src old i staged tmp_dest release_version
    local state_dir="$data/d3rpc-installer"
    release_version=$(tr -d '\r\n' < "$drop/VERSION" 2>/dev/null || true)
    [ -n "$release_version" ] || die "release is incomplete: VERSION is empty"
    verify_manifest "$drop"
    check_recomp_version "$recomp" "$release_version"
    if [ -f "$drop/PATCHES.json" ]; then
        apply_overlay "$drop" "$release_version"
        return 0
    fi

    # Prepare the menu options patches before changing any file, so a changed
    # upstream anchor stops the install with the tree untouched.
    stage_menu_files "$recomp" "$drop"

    mkdir -p "$state_dir" "$state_dir/backup" || die "cannot create $state_dir"
    if [ -f "$state_dir/state" ]; then
        load_state "$state_dir/state"
        if [ -n "$state_recomp" ] && [ "$state_recomp" != "$recomp" ]; then
            die "D3RPC is installed into $state_recomp, not $recomp. Use the same --recomp folder, or uninstall first."
        fi
        if [ -n "$state_data" ] && [ "$state_data" != "$data" ]; then
            die "the installer state in $data belongs to another data folder: $state_data"
        fi
    fi
    state_version=$release_version
    state_recomp=$recomp
    state_data=$data

    # Check every existing backup before changing any file.
    for rel in "${orig_exists[@]+"${orig_exists[@]}"}"; do
        safe_rel "$rel" || die "unsafe path in installer state: $rel"
        [ -f "$state_dir/backup/$rel" ] || die "backup file missing: $state_dir/backup/$rel (cannot safely continue)"
    done
    local installed_old=("${installed[@]+"${installed[@]}"}")

    # First pass: check every release file and back up every file we replace,
    # before any drop file is overwritten.
    local new_installed=()
    while IFS= read -r rel; do
        [ -n "$rel" ] || continue
        safe_rel "$rel" || die "release has an unsafe file path: $rel"
        src="$drop/src/recomp/$rel"
        [ -f "$src" ] || die "release is incomplete: missing src/recomp/$rel"
        dest="$recomp/src/recomp/$rel"
        if in_list "$rel" orig_exists; then
            [ -f "$state_dir/backup/$rel" ] || die "backup file missing: $state_dir/backup/$rel (cannot safely continue)"
        elif in_list "$rel" orig_missing; then
            :
        elif [ -e "$dest" ]; then
            mkdir -p "$(dirname "$state_dir/backup/$rel")" || die "cannot create backup folder"
            cp -p "$dest" "$state_dir/backup/$rel" || die "cannot back up $dest"
            orig_exists+=("$rel")
        else
            orig_missing+=("$rel")
        fi
        new_installed+=("$rel")
    done < <(cd "$drop/src/recomp" && find . -type f -printf '%P\n' | LC_ALL=C sort)

    [ ${#new_installed[@]} -gt 0 ] || die "release has no drop files under src/recomp"

    # Record the planned state before overwriting files, so an interrupted
    # install can still be uninstalled.
    installed=("${new_installed[@]}")
    write_state "$state_dir/state"

    # Second pass: copy the drop files. The two shared options files use the
    # staged additions, so other mods' changes in them are kept.
    for rel in "${new_installed[@]}"; do
        src="$drop/src/recomp/$rel"
        dest="$recomp/src/recomp/$rel"
        if is_menu_patch_file "$rel"; then
            staged="$menu_stage/${rel##*/}"
            [ -f "$staged" ] || die "the staged $rel file is missing"
            mkdir -p "$(dirname "$dest")" || die "cannot create $(dirname "$dest")"
            tmp_dest="$dest.d3rpc-new.$$"
            cp -p "$staged" "$tmp_dest" || die "cannot copy $rel to $dest"
            mv "$tmp_dest" "$dest" || { rm -f "$tmp_dest"; die "cannot copy $rel to $dest"; }
            continue
        fi
        mkdir -p "$(dirname "$dest")" || die "cannot create $(dirname "$dest")"
        cp "$src" "$dest" || die "cannot copy $rel to $dest"
    done

    # If an older install had a drop file this release no longer has, put the
    # original back (or remove the file D3RPC added).
    for old in "${installed_old[@]+"${installed_old[@]}"}"; do
        in_list "$old" new_installed && continue
        safe_rel "$old" || die "unsafe path in installer state: $old"
        dest="$recomp/src/recomp/$old"
        if in_list "$old" orig_exists; then
            if [ -f "$state_dir/backup/$old" ]; then
                cp -p "$state_dir/backup/$old" "$dest" || die "cannot restore $dest"
            fi
        elif in_list "$old" orig_missing; then
            rm -f "$dest"
        fi
    done

    # Save the file state before touching mods.txt, so an uninstall can still
    # put the files back if the settings write fails.
    write_state "$state_dir/state"
    merge_settings "$drop/settings/mods.txt"

    if [ "$(abspath "$drop")" != "$(abspath "$state_dir/drop")" ]; then
        rm -rf "$state_dir/drop" || die "cannot replace $state_dir/drop"
        mkdir -p "$state_dir/drop" || die "cannot create $state_dir/drop"
        cp -R "$drop/." "$state_dir/drop/" || die "cannot keep the release files in $state_dir/drop"
        chmod +x "$state_dir/drop/tools/"*.sh 2>/dev/null || true
    fi

    write_state "$state_dir/state"
    say "D3RPC $state_version installed in $recomp"
    say "  drop files copied: ${#installed[@]}"
    say "  original NSD3Recomp files backed up: ${#orig_exists[@]}"
    say "  release files kept in: $state_dir/drop"
    say "  settings file: $data/saves/mods.txt"
    say "Build NSD3Recomp again before you start the game."
    say "To undo: $PROG uninstall --data $(printf '%q' "$data")"
}

state_json_recomp() {   # state_json_recomp <state.json>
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
    local state_file="$state_dir/state" rel dest backup i key value restored=0 removed=0 py overlay
    if [ -f "$state_dir/state.json" ]; then
        py=$(find_python) || die "python3 is needed to remove the D3RPC overlay"
        if [ -z "$recomp" ]; then
            recomp=$(state_json_recomp "$state_dir/state.json" || true)
        fi
        if [ -z "$recomp" ]; then
            find_recomp
        else
            [ -d "$recomp" ] || die "NSD3Recomp folder not found: $recomp"
            recomp=$(abspath "$recomp") || die "cannot read NSD3Recomp folder: $recomp"
        fi
        overlay="$state_dir/drop/tools/overlay.py"
        if [ ! -f "$overlay" ]; then
            overlay="$(cd "$(dirname "$0")" 2>/dev/null && pwd)/overlay.py"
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
        return 0
    fi
    [ -f "$state_file" ] || die "D3RPC is not installed by this installer (no $state_file)"
    load_state "$state_file"
    if [ -z "$recomp" ]; then
        [ -n "$state_recomp" ] || die "the installer state has no NSD3Recomp folder; pass --recomp"
        recomp=$state_recomp
        [ -d "$recomp" ] || die "NSD3Recomp folder from installer state not found: $recomp (pass --recomp)"
    else
        [ -d "$recomp" ] || die "NSD3Recomp folder not found: $recomp"
        recomp=$(abspath "$recomp")
    fi
    [ -n "$state_recomp" ] && [ "$state_recomp" != "$recomp" ] && \
        die "the installer state belongs to $state_recomp, not $recomp"
    [ -n "$state_data" ] && [ "$state_data" != "$data" ] && \
        die "the installer state belongs to data folder $state_data, not $data"
    [ -d "$data/saves" ] || die "not a game data folder (no saves/ in it): $data"

    # Check every backup first, before changing any file.
    for rel in "${installed[@]+"${installed[@]}"}"; do
        safe_rel "$rel" || die "unsafe path in installer state: $rel"
        if in_list "$rel" orig_exists; then
            [ -f "$state_dir/backup/$rel" ] || die "backup file missing: $state_dir/backup/$rel"
        fi
    done

    for rel in "${installed[@]+"${installed[@]}"}"; do
        dest="$recomp/src/recomp/$rel"
        if in_list "$rel" orig_exists; then
            mkdir -p "$(dirname "$dest")" || die "cannot create $(dirname "$dest")"
            cp -p "$state_dir/backup/$rel" "$dest" || die "cannot restore $dest"
            restored=$((restored + 1))
        else
            rm -f "$dest"
            removed=$((removed + 1))
        fi
    done

    if [ -f "$data/saves/mods.txt" ]; then
        for i in "${!added_setting_keys[@]}"; do
            key=${added_setting_keys[$i]}
            value=${added_setting_values[$i]}
            remove_one_setting "$data/saves/mods.txt" "$key" "$value" || die "cannot update $data/saves/mods.txt"
        done
    fi

    rm -rf "$state_dir/backup" "$state_dir/drop" || die "cannot remove $state_dir"
    rm -f "$state_file"
    rmdir "$state_dir" 2>/dev/null || true
    say "D3RPC uninstalled from $recomp"
    say "  NSD3Recomp files restored: $restored"
    say "  D3RPC-only files removed: $removed"
    say "Build NSD3Recomp again before you start the game."
}

menu_stage=""
tmp=""
cleanup() {
    if [ -n "$menu_stage" ] && [ -d "$menu_stage" ]; then
        rm -rf "$menu_stage"
    fi
    if [ -n "$tmp" ] && [ -d "$tmp" ]; then
        rm -rf "$tmp"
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
find_data
state_dir="$data/d3rpc-installer"

if [ "$action" = "repair" ] && [ -z "$zip_file" ] && [ -z "$release_dir" ] && [ "$version_given" -eq 0 ] \
   && { [ -f "$state_dir/state" ] || [ -f "$state_dir/state.json" ]; } && [ -d "$state_dir/drop" ]; then
    drop="$state_dir/drop"
    apply_drop "$drop"
    exit 0
fi

if [ "$action" = "repair" ] && [ ! -f "$state_dir/state" ] && [ ! -f "$state_dir/state.json" ] \
   && [ -z "$zip_file" ] && [ -z "$release_dir" ]; then
    die "D3RPC has no installer state in $data; run install first, or give --zip FILE / --release-dir DIR"
fi

tmp=$(mktemp -d "$data/.d3rpc-install-tmp.XXXXXX") || die "cannot make a temporary folder in $data"
resolve_release
verify_zip_sum "$zip_path" "$sums_path"
extract_zip "$zip_path" "$tmp/unpack"
drop="$tmp/unpack/D3RPC"
[ -d "$drop" ] || die "release zip has no D3RPC folder"
apply_drop "$drop"
