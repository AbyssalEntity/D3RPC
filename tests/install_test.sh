#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
if [ ! -f "$root/tools/install.sh" ] || [ ! -f "$root/tools/overlay.py" ]; then
    echo "install test: no installer or overlay script in $root"
    exit 2
fi
rel_version=$(tr -d '\r\n' < "$root/VERSION")
rel_base=${rel_version%-*}
wrong_base=$(printf '%s' "$rel_base" | awk -F. '{printf "%s.%s.%d", $1, $2, $3 + 1}')

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

checks=0
ok() {
    checks=$((checks + 1))
    echo "ok    $1"
}
fail() {
    echo "FAIL: $*"
    exit 1
}
sha() {
    sha256sum "$1" | awk '{print $1}'
}
snapdir() {
    (cd "$1" && find . -type f -printf '%P\n' | LC_ALL=C sort | while IFS= read -r f; do
        printf '%s ' "$f"; sha256sum "$f" | awk '{print $1}'
    done)
}

make_dist() {
    local out=$1 ver=${2:-$rel_version}
    if ! D3RPC_RELEASE_VERSION="$ver" D3RPC_SKIP_ASSETS=1 \
            "$root/tools/package.sh" "$out" > "$work/package.log" 2>&1; then
        cat "$work/package.log"
        fail "tools/package.sh failed"
    fi
}

# Make a synthetic NSD3Recomp source tree that holds each real anchor once.
make_recomp() {
    local dir=$1 ver=$2
    mkdir -p "$dir"
    python3 - "$root" "$dir" "$ver" <<'PY'
import json
import pathlib
import sys

root, dir_text, ver = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
recomp = pathlib.Path(dir_text)
manifest = json.loads((root / "PATCHES.json").read_text(encoding="utf-8"))
by_path = {}
for anchor in manifest["anchor"]:
    target = anchor["target"]
    if isinstance(target, str):
        target = [target]
    by_path.setdefault(anchor["path"], []).extend(
        anchor.get("context_before", []) + target + anchor.get("context_after", []))
    by_path[anchor["path"]].append("// fixture separator")
for rel, lines in by_path.items():
    path = recomp / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
rows = recomp / "src/recomp/src/mods/mod_rows.h"
rows.write_text("// local mod row line\n" + rows.read_text(encoding="utf-8"), encoding="utf-8")
opts = recomp / "src/recomp/src/mods/options_page.inc"
opts.write_text("// local mod options line\n" + opts.read_text(encoding="utf-8"), encoding="utf-8")
cmake = recomp / "src/recomp/CMakeLists.txt"
cmake.write_text(cmake.read_text(encoding="utf-8") + "upstream cmake\n", encoding="utf-8")
(recomp / "release.txt").write_text(
    "NSD3Recomp v%s\nNSD3Recomp deadbeef\n" % ver, encoding="utf-8")
PY
}

make_data() {
    local dir=$1
    mkdir -p "$dir/saves" "$dir/logs"
    cat > "$dir/saves/mods.txt" <<'EOF'
# my settings
discord = 0
discord_image = act1
sheet_key = test-not-real-key
custom = keep me
EOF
    printf 'save-bytes' > "$dir/saves/character.dat"
}

check_installed() {
    local dir=$1 rel
    for rel in $(cd "$root/src/recomp" && find . -type f -printf '%P\n' | LC_ALL=C sort); do
        cmp -s "$dir/src/recomp/$rel" "$root/src/recomp/$rel" || \
            fail "installed $rel does not match the release source"
    done
    grep -qF 'D3RPC-BEGIN:menu-rows-include' "$dir/src/recomp/src/mods/mod_rows.h" || \
        fail "mod_rows.h has no D3RPC block"
    grep -qF '// local mod row line' "$dir/src/recomp/src/mods/mod_rows.h" || \
        fail "mod_rows.h lost the local mod line"
    grep -qF 'D3RPC-BEGIN:page-entry' "$dir/src/recomp/src/mods/options_page.inc" || \
        fail "options_page.inc has no page entry block"
    grep -qF 'D3RPC-BEGIN:discord-disable' "$dir/src/recomp/src/host/discord.cpp" || \
        fail "discord.cpp has no disable block"
    grep -qF 'D3RPC-BEGIN:presence-d3rpc' "$dir/src/recomp/src/mods/presence.cpp" || \
        fail "presence.cpp has no D3RPC block"
    grep -qF 'D3RPC-BEGIN:host-session-cmake' "$dir/src/recomp/cmake/DecompSources.cmake" || \
        fail "DecompSources.cmake has no host session block"
    grep -qF 'list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/host_session.cpp")' \
        "$dir/src/recomp/cmake/DecompSources.cmake" || \
        fail "DecompSources.cmake does not compile host_session.cpp"
    grep -qF '#include "d3rpc_presence.inc"' "$dir/src/recomp/src/mods/presence.cpp" || \
        fail "presence.cpp does not include d3rpc_presence.inc"
    [ -f "$dir/src/recomp/src/host/d3rpc_settings.h" ] || \
        fail "add-only d3rpc_settings.h was not installed"\
    [ ! -e "$dir/src/recomp/src/compat/d3_mod_settings.h" ] || \
        fail "upstream d3_mod_settings.h should not be changed by the helper"
    grep -qF '// local mod options line' "$dir/src/recomp/src/mods/options_page.inc" || \
        fail "options_page.inc lost the local mod line"
}

make_dist "$work/dist"

recomp="$work/game/NSD3Recomp"
data="$work/game/data"
make_recomp "$recomp" "$rel_base"
make_data "$data"
save_hash=$(sha "$data/saves/character.dat")
orig_discord=$(sha "$recomp/src/recomp/src/host/discord.cpp")
orig_opts=$(sha "$recomp/src/recomp/src/mods/options_page.inc")
recomp_before=$(snapdir "$recomp")
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp" --data "$data" \
        --release-dir "$work/dist" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "install failed"
fi
check_installed "$recomp"
[ "$(sha "$data/d3rpc-installer/backup/src/recomp/src/host/discord.cpp")" = "$orig_discord" ] || \
    fail "original discord.cpp was not backed up"
[ "$(sha "$data/d3rpc-installer/backup/src/recomp/src/mods/options_page.inc")" = "$orig_opts" ] || \
    fail "original options_page.inc was not backed up"
[ -f "$data/d3rpc-installer/drop/LICENSE" ] && [ -f "$data/d3rpc-installer/drop/NOTICE.txt" ] && \
    [ -f "$data/d3rpc-installer/drop/VERSION" ] || fail "release license/notice/version files were not kept"
[ "$(cat "$data/d3rpc-installer/drop/VERSION")" = "$(cat "$root/VERSION")" ] || fail "kept VERSION is wrong"
grep -qx 'discord = 0' "$data/saves/mods.txt" || fail "existing discord setting was changed"
grep -qx 'discord_image = act1' "$data/saves/mods.txt" || fail "existing discord_image was changed"
grep -qx 'discord_app = 962491557716566056' "$data/saves/mods.txt" || fail "discord_app was not added"
grep -qx 'discord_act_images = 0' "$data/saves/mods.txt" || fail "discord_act_images was not added"
grep -qx 'sheet_key = test-not-real-key' "$data/saves/mods.txt" || fail "existing sheet_key line was lost"
grep -qx 'custom = keep me' "$data/saves/mods.txt" || fail "unrelated mods.txt line was lost"
[ "$(grep -c '^discord =' "$data/saves/mods.txt")" = 1 ] || fail "discord line was duplicated"
python3 - "$data/d3rpc-installer/state.json" "$rel_version" "$recomp" "$root" <<'PY'
import json, pathlib, sys
state = json.load(open(sys.argv[1], encoding="utf-8"))
manifest = json.load(open(pathlib.Path(sys.argv[4]) / "PATCHES.json", encoding="utf-8"))
assert state["release"] == sys.argv[2], state["release"]
assert pathlib.Path(state["recomp"]).resolve() == pathlib.Path(sys.argv[3]).resolve(), state.get("recomp")
assert set(state["added"]) == {item["path"] for item in manifest["add"]}, state["added"]
assert set(state["blocks"]) == {item["id"] for item in manifest["block"]}, state["blocks"]
assert {x["key"] for x in state["settings"]} == {"discord_app", "discord_act_images"}, state["settings"]
PY
[ "$(sha "$data/saves/character.dat")" = "$save_hash" ] || fail "a save file was changed"
[ -z "$(find "$data" -maxdepth 1 -name '.d3rpc-install-tmp.*' -print -quit)" ] || fail "temp folder left behind"
ok "install applies the add-only overlay, keeps originals and merges settings"

mods_hash=$(sha "$data/saves/mods.txt")
installed_hash=$(snapdir "$recomp")
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp" --data "$data" \
        --release-dir "$work/dist" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "second install failed"
fi
[ "$(sha "$data/saves/mods.txt")" = "$mods_hash" ] || fail "re-run changed mods.txt"
[ "$(snapdir "$recomp")" = "$installed_hash" ] || fail "re-run changed a source file"
[ "$(grep -c '^discord_app =' "$data/saves/mods.txt")" = 1 ] || fail "re-run duplicated a setting"
ok "re-run is safe and idempotent"

up_version="${rel_base}-$(( ${rel_version#*-} + 1 ))"
updist="$work/dist-up"
make_dist "$updist" "$up_version"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp" --data "$data" \
        --release-dir "$updist" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "upgrade install failed"
fi
[ "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["release"])' \
        "$data/d3rpc-installer/state.json")" = "$up_version" ] || \
    fail "upgrade wrote the wrong state version"
[ "$(tr -d '\r\n' < "$data/d3rpc-installer/drop/VERSION")" = "$up_version" ] || \
    fail "upgrade kept the wrong drop VERSION"
echo "$out" | grep -qF "D3RPC $up_version applied" || fail "upgrade message has the wrong version"
[ "$(sha "$data/saves/mods.txt")" = "$mods_hash" ] || fail "upgrade changed mods.txt"
[ "$(snapdir "$recomp")" = "$installed_hash" ] || fail "upgrade changed a source file"
ok "upgrade records the new release version in overlay state"

badrecomp="$work/bad/NSD3Recomp"
baddata="$work/bad/data"
make_recomp "$badrecomp" "$rel_base"
make_data "$baddata"
sed -i '/return strncmp(tRow.szName, "filter_"/d' \
    "$badrecomp/src/recomp/src/mods/mod_rows.h"
bad_recomp_hash=$(snapdir "$badrecomp")
bad_mods=$(sha "$baddata/saves/mods.txt")
if out=$(bash "$root/tools/install.sh" install --recomp "$badrecomp" --data "$baddata" \
        --release-dir "$work/dist" --no-build 2>&1); then
    fail "install passed with a missing anchor"
fi
echo "$out" | grep -q 'CONFLICT' || fail "missing anchor gave the wrong error"
[ "$(snapdir "$badrecomp")" = "$bad_recomp_hash" ] || \
    fail "failed install changed an existing source file"
[ "$(sha "$baddata/saves/mods.txt")" = "$bad_mods" ] || \
    fail "failed install changed mods.txt"
[ ! -e "$badrecomp/src/recomp/src/host/d3rpc_discord.inc" ] || fail "failed install added a file"
[ ! -e "$baddata/d3rpc-installer" ] || fail "failed install wrote installer state"
[ -z "$(find "$baddata" -maxdepth 1 -name '.d3rpc-*' -print -quit)" ] || fail "failed install left temp files"
ok "missing anchor stops before changing anything"

rm -f "$recomp/src/recomp/src/host/presence_activity.h"
grep -v '^discord_act_images = ' "$data/saves/mods.txt" > "$work/mods.tmp"
mv "$work/mods.tmp" "$data/saves/mods.txt"
if ! out=$(bash "$root/tools/install.sh" repair --recomp "$recomp" --data "$data" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "repair failed"
fi
check_installed "$recomp"
grep -qx 'discord_act_images = 0' "$data/saves/mods.txt" || fail "repair did not restore the missing setting"
[ "$(sha "$data/saves/mods.txt")" = "$mods_hash" ] || fail "repair changed mods.txt"
[ "$(sha "$data/saves/character.dat")" = "$save_hash" ] || fail "repair changed a save file"
ok "repair restores missing added files and settings from the saved drop"

sed -i 's/^discord_app = .*/discord_app = 12345/' "$data/saves/mods.txt"
if ! out=$(bash "$root/tools/install.sh" uninstall --data "$data" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "uninstall failed"
fi
[ "$(snapdir "$recomp")" = "$recomp_before" ] || fail "uninstall did not restore the original source files"
grep -qF '// local mod row line' "$recomp/src/recomp/src/mods/mod_rows.h" || fail "mod_rows.h local mod line was not restored"
! grep -qF 'D3RPC-BEGIN' "$recomp/src/recomp/src/mods/mod_rows.h" || fail "mod_rows.h kept a D3RPC block after uninstall"
! grep -qF 'D3RPC-BEGIN' "$recomp/src/recomp/src/mods/options_page.inc" || fail "options_page.inc kept a D3RPC block after uninstall"
[ ! -e "$recomp/src/recomp/src/host/presence_activity.h" ] || fail "added presence_activity.h was not removed"
[ ! -e "$recomp/src/recomp/src/host/d3rpc_discord.inc" ] || fail "added d3rpc_discord.inc was not removed"
[ ! -e "$recomp/src/recomp/src/mods/d3rpc_presence.inc" ] || fail "added d3rpc_presence.inc was not removed"
grep -qx 'discord_app = 12345' "$data/saves/mods.txt" || fail "uninstall removed a user-edited setting"
! grep -q '^discord_act_images' "$data/saves/mods.txt" || fail "uninstall kept an untouched added setting"
grep -qx 'discord = 0' "$data/saves/mods.txt" || fail "uninstall changed an original setting"
grep -qx 'sheet_key = test-not-real-key' "$data/saves/mods.txt" || fail "uninstall lost sheet_key"
grep -qx 'custom = keep me' "$data/saves/mods.txt" || fail "uninstall lost an unrelated line"
[ ! -e "$data/d3rpc-installer" ] || fail "installer state folder was not removed"
[ "$(sha "$data/saves/character.dat")" = "$save_hash" ] || fail "uninstall changed a save file"
ok "uninstall removes matching added files and blocks, and keeps user edits"

recomp2="$work/wrong/NSD3Recomp"
data2="$work/wrong/data"
make_recomp "$recomp2" "$wrong_base"
make_data "$data2"
recomp2_before=$(snapdir "$recomp2")
mods_hash2=$(sha "$data2/saves/mods.txt")
if bash "$root/tools/install.sh" install --recomp "$recomp2" --data "$data2" \
        --release-dir "$work/dist" --no-build > "$work/wrong.log" 2>&1; then
    fail "install accepted the wrong NSD3Recomp version"
fi
grep -q "for NSD3Recomp v$rel_base" "$work/wrong.log" || fail "wrong-version error is unclear"
[ "$(snapdir "$recomp2")" = "$recomp2_before" ] || fail "wrong version changed a file"
[ ! -e "$recomp2/src/recomp/src/host/d3rpc_discord.inc" ] || fail "wrong version copied a file"
[ "$(sha "$data2/saves/mods.txt")" = "$mods_hash2" ] || fail "wrong version changed mods.txt"
[ ! -e "$data2/d3rpc-installer" ] || fail "wrong version left state behind"
ok "wrong NSD3Recomp version stops before any change"

online="$work/online"
mkdir -p "$online/latest/download" "$online/download/v$rel_version" "$online/download/v${wrong_base}-1"
wrong_dist="$work/dist-wrong"
make_dist "$wrong_dist" "${wrong_base}-1"
cp "$wrong_dist/D3RPC-linux.zip" "$wrong_dist/SHA256SUMS.txt" "$online/latest/download/"
cp "$wrong_dist/D3RPC-linux.zip" "$wrong_dist/SHA256SUMS.txt" "$online/download/v${wrong_base}-1/"
cp "$work/dist/D3RPC-linux.zip" "$work/dist/SHA256SUMS.txt" "$online/download/v$rel_version/"
python3 - "$work/releases.json" "$rel_version" "$wrong_base" <<'PY'
import json
import sys

path, rel, wrong = sys.argv[1:4]
base, _, suffix = rel.partition("-")
suffix = int(suffix or 1)
tags = [
    {"tag_name": "v%s-1" % wrong, "draft": False},
    {"tag_name": "v%s-%d" % (base, max(1, suffix - 1)), "draft": False},
    {"tag_name": "v%s-%d" % (base, suffix), "draft": False},
    {"tag_name": "v%s-%d" % (base, suffix + 1), "draft": True},
    {"tag_name": "v%s-%d" % (base, suffix + 1), "draft": False, "prerelease": True},
]
json.dump(tags, open(path, "w", encoding="utf-8"))
PY
online_recomp="$work/online/NSD3Recomp"
online_data="$work/online/data"
make_recomp "$online_recomp" "$rel_base"
make_data "$online_data"
if ! out=$(D3RPC_RELEASE_BASE_URL="file://$online" D3RPC_RELEASES_JSON="$work/releases.json" \
        bash "$root/tools/install.sh" install --recomp "$online_recomp" --data "$online_data" \
        --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "install did not switch to the matching release tag"
fi
check_installed "$online_recomp"
echo "$out" | grep -qF "downloading D3RPC v$rel_version for NSD3Recomp v$rel_base" || \
    fail "install did not print the matching release tag"
[ "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["release"])' \
        "$online_data/d3rpc-installer/state.json")" = "$rel_version" ] || \
    fail "matching release wrote the wrong state version"
[ -z "$(find "$online_data" -maxdepth 1 -name '.d3rpc-*' -print -quit)" ] || \
    fail "matching release left temp files"
ok "default latest looks up and downloads the matching NSD3Recomp version"

explicit_recomp="$work/explicit/NSD3Recomp"
explicit_data="$work/explicit/data"
make_recomp "$explicit_recomp" "$rel_base"
make_data "$explicit_data"
if out=$(D3RPC_RELEASE_BASE_URL="file://$online" D3RPC_RELEASES_JSON="$work/releases.json" \
        bash "$root/tools/install.sh" install --recomp "$explicit_recomp" --data "$explicit_data" \
        --version "v${wrong_base}-1" --no-build 2>&1); then
    fail "explicit wrong version install passed"
fi
echo "$out" | grep -qF "Use --version v$rel_version or update NSD3Recomp first" || \
    fail "explicit wrong version gave no matching tag hint: $out"
[ ! -e "$explicit_data/d3rpc-installer" ] || fail "explicit wrong version left state behind"
ok "explicit --version stays pinned and names the matching tag"

badrel="$work/badrel"
cp -R "$work/dist" "$badrel"
python3 - "$badrel/SHA256SUMS.txt" <<'PY'
import sys
path = sys.argv[1]
lines = []
with open(path, encoding="utf-8") as f:
    for line in f:
        if line.rstrip().endswith("D3RPC-linux.zip"):
            line = "0" * 64 + "  D3RPC-linux.zip\n"
        lines.append(line)
with open(path, "w", encoding="utf-8") as f:
    f.writelines(lines)
PY
recomp3="$work/badsum/NSD3Recomp"
data3="$work/badsum/data"
make_recomp "$recomp3" "$rel_base"
make_data "$data3"
recomp3_before=$(snapdir "$recomp3")
mods_hash3=$(sha "$data3/saves/mods.txt")
if bash "$root/tools/install.sh" install --recomp "$recomp3" --data "$data3" \
        --release-dir "$badrel" --no-build > "$work/badsum.log" 2>&1; then
    fail "install accepted a bad checksum"
fi
grep -q 'checksum mismatch' "$work/badsum.log" || fail "bad-checksum error is unclear"
[ "$(snapdir "$recomp3")" = "$recomp3_before" ] || fail "bad checksum changed a file"
[ "$(sha "$data3/saves/mods.txt")" = "$mods_hash3" ] || fail "bad checksum changed mods.txt"
[ ! -e "$data3/d3rpc-installer" ] || fail "bad checksum left state behind"
ok "bad checksum stops before any change"

nosum="$work/nosum"
cp -R "$work/dist" "$nosum"
rm -f "$nosum/SHA256SUMS.txt"
recomp4="$work/nosum/NSD3Recomp"
data4="$work/nosum/data"
make_recomp "$recomp4" "$rel_base"
make_data "$data4"
recomp4_before=$(snapdir "$recomp4")
mods_hash4=$(sha "$data4/saves/mods.txt")
if bash "$root/tools/install.sh" install --recomp "$recomp4" --data "$data4" \
        --release-dir "$nosum" --no-build > "$work/nosum.log" 2>&1; then
    fail "install ran without SHA256SUMS.txt"
fi
grep -q 'no SHA256SUMS.txt' "$work/nosum.log" || fail "missing-checksum error is unclear"
[ "$(snapdir "$recomp4")" = "$recomp4_before" ] || fail "missing checksum changed a file"
[ "$(sha "$data4/saves/mods.txt")" = "$mods_hash4" ] || fail "missing checksum changed mods.txt"
[ ! -e "$data4/d3rpc-installer" ] || fail "missing checksum left state behind"
ok "missing checksum file stops before any change"

if bash "$root/tools/install.sh" install --recomp "$work/nope" --data "$data" \
        --release-dir "$work/dist" > "$work/nopath.log" 2>&1; then
    fail "install accepted a missing NSD3Recomp folder"
fi
grep -q 'NSD3Recomp folder not found' "$work/nopath.log" || fail "missing recomp error is unclear"
if bash "$root/tools/install.sh" install --recomp "$recomp" --data "$work/nope" \
        --release-dir "$work/dist" > "$work/nodata.log" 2>&1; then
    fail "install accepted a missing data folder"
fi
grep -q 'data folder not found' "$work/nodata.log" || fail "missing data error is unclear"
if bash "$root/tools/install.sh" install --bogus > "$work/bogus.log" 2>&1; then
    fail "install accepted an unknown argument"
fi
bash "$root/tools/install.sh" --help > "$work/help.log" 2>&1 || fail "--help failed"
grep -q 'uninstall' "$work/help.log" || fail "--help has no uninstall line"
[ ! -e "$data/d3rpc-installer" ] || fail "failed run left state behind"
ok "missing paths and bad arguments fail clearly"

recomp5="$work/zip/NSD3Recomp"
data5="$work/zip/data"
make_recomp "$recomp5" "$rel_base"
make_data "$data5"
recomp5_before=$(snapdir "$recomp5")
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp5" --data "$data5" \
        --zip "$work/dist/D3RPC-linux.zip" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "--zip install failed"
fi
check_installed "$recomp5"
if ! out=$(cd "$root" && bash -s -- uninstall --data "$data5" --no-build < "$root/tools/install.sh" 2>&1); then
    printf '%s\n' "$out"
    fail "piped uninstall failed"
fi
[ "$(snapdir "$recomp5")" = "$recomp5_before" ] || fail "piped uninstall did not restore the source files"
[ ! -e "$recomp5/src/recomp/src/host/sheet_json.h" ] || fail "piped uninstall left an added file"
ok "--zip and the piped one-line form work"

recomp13="$work/piped one/NSD3Recomp"
data13="$work/piped one/data folder"
make_recomp "$recomp13" "$rel_base"
make_data "$data13"
mkdir -p "$recomp13/toolchain/python/bin" "$recomp13/toolchain/cmake/bin" "$recomp13/toolchain/ninja" "$data13/build" "$work/neutral"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$data13/build/CMakeCache.txt"
: > "$data13/build/build.ninja"
cat > "$recomp13/toolchain/python/bin/python3" <<EOF
#!/bin/sh
printf '%s\n' "\$0" >> "$work/piped-python.log"
exec "$(command -v python3)" "\$@"
EOF
chmod +x "$recomp13/toolchain/python/bin/python3"
cat > "$recomp13/toolchain/cmake/bin/cmake" <<EOF
#!/bin/sh
printf '%s\n' "\$*" >> "$work/piped-rebuild.log"
EOF
chmod +x "$recomp13/toolchain/cmake/bin/cmake"
if ! out=$(cd "$work/neutral" && bash -s -- install --recomp "$recomp13" --data "$data13" \
        --release-dir "$work/dist" < "$root/tools/install.sh" 2>&1); then
    printf '%s\n' "$out"
    fail "piped one-line install without local tools failed"
fi
check_installed "$recomp13"
grep -qF "$recomp13/toolchain/python/bin/python3" "$work/piped-python.log" || \
    fail "one-line install did not use the bundled Python"
grep -qF -- "--build $data13/build --target d3" "$work/piped-rebuild.log" || \
    fail "one-line install did not rebuild target d3"
echo "$out" | grep -qF "Rebuild finished." || fail "one-line install did not report the rebuild"
[ -z "$(find "$data13" -maxdepth 1 -name '.d3rpc-*' -print -quit)" ] || fail "one-line install left temp files"
ok "piped install uses the bundled Python, zip tools, spaces and auto-rebuild"

recomp6="$work/auto/NSD3Recomp"
data6="$recomp6/recompdata"
make_recomp "$recomp6" "$rel_base"
make_data "$data6"
if ! out=$(cd "$work/auto" && bash "$root/tools/install.sh" install --recomp "$recomp6" \
        --release-dir "$work/dist" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "install without --data failed"
fi
check_installed "$recomp6"
grep -qx 'discord_app = 962491557716566056' "$data6/saves/mods.txt" || fail "auto-found data folder was not updated"
ok "data folder is found beside the NSD3Recomp folder"

recomp10="$work/switch/NSD3Recomp"
data10="$recomp10/recompdata"
make_recomp "$recomp10" "$rel_base"
mkdir -p "$data10/build"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$data10/build/CMakeCache.txt"
: > "$data10/build/d3"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp10" \
        --release-dir "$work/dist" --dry-run --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "dry-run for a finished setup without saves failed"
fi
[ ! -e "$data10/saves" ] || fail "dry-run created the saves folder"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp10" \
        --release-dir "$work/dist" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "install for a finished setup without saves failed"
fi
[ -d "$data10/saves" ] || fail "installer did not create the saves folder"
grep -qx 'discord_app = 962491557716566056' "$data10/saves/mods.txt" || \
    fail "installer wrote no settings to the new saves folder"
echo "$out" | grep -qF "Created $data10/saves" || fail "saves folder message is missing"
check_installed "$recomp10"
ok "a finished setup without saves gets a saves folder"

recomp12="$work/switchbin/NSD3Recomp"
data12="$work/switchbin/other/recompdata"
make_recomp "$recomp12" "$rel_base"
mkdir -p "$data12/build"
: > "$data12/build/d3"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp12" \
        --release-dir "$work/dist" 2>&1); then
    printf '%s\n' "$out"
    fail "install for a build-only setup failed"
fi
echo "$out" | grep -qF "no CMakeCache.txt" || fail "build-only install did not explain the missing build tree"
case "$out" in *"No build folder found"*) fail "build-only install gave the wrong build message" ;; esac
[ -d "$data12/saves" ] || fail "installer did not find the build-only setup or make saves"
check_installed "$recomp12"
rm -rf "$data12/saves"
if ! out=$(bash "$root/tools/install.sh" uninstall --data "$data12" 2>&1); then
    printf '%s\n' "$out"
    fail "uninstall for a build-only setup without saves failed"
fi
echo "$out" | grep -qF "no CMakeCache.txt" || fail "build-only uninstall did not explain the missing build tree"
[ ! -e "$data12/saves" ] || fail "uninstall created the saves folder"
ok "a build-only setup is found, gets saves, and uninstall does not make saves"

recomp11="$work/notsetup/NSD3Recomp"
data11="$work/notsetup/data"
make_recomp "$recomp11" "$rel_base"
mkdir -p "$data11"
if bash "$root/tools/install.sh" install --recomp "$recomp11" --data "$data11" \
        --release-dir "$work/dist" --no-build > "$work/notsetup.log" 2>&1; then
    fail "install accepted a data folder without saves or setup build"
fi
grep -q 'not a game data folder' "$work/notsetup.log" || fail "non-setup data error is unclear"
[ ! -e "$data11/saves" ] || fail "rejected data folder got a saves folder"
ok "a folder without saves or setup build is still rejected"

recomp7="$work/win/NSD3Recomp"
data7="$work/win/data"
make_recomp "$recomp7" "$rel_base"
make_data "$data7"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp7" --data "$data7" \
        --zip "$work/dist/D3RPC-windows.zip" --system windows --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "--system windows install failed"
fi
cmp -s "$recomp7/src/recomp/src/host/d3rpc_discord.inc" \
    <(unzip -p "$work/dist/D3RPC-windows.zip" "D3RPC/files/src/host/d3rpc_discord.inc") || \
    fail "--system windows did not install the Windows discord code"
recomp8="$work/mismatch/NSD3Recomp"
data8="$work/mismatch/data"
make_recomp "$recomp8" "$rel_base"
make_data "$data8"
if bash "$root/tools/install.sh" install --recomp "$recomp8" --data "$data8" \
        --zip "$work/dist/D3RPC-linux.zip" --system windows > "$work/mismatch.log" 2>&1; then
    fail "--system windows accepted D3RPC-linux.zip"
fi
grep -q 'needs D3RPC-windows.zip' "$work/mismatch.log" || fail "--system mismatch error is unclear"
[ ! -e "$data8/d3rpc-installer" ] || fail "--system mismatch left state behind"
ok "--system windows installs the Windows overlay and refuses a linux zip"

mv "$recomp7" "$recomp7-moved"
if bash "$root/tools/install.sh" uninstall --data "$data7" --no-build > "$work/norecomp.log" 2>&1; then
    fail "uninstall ran with a missing NSD3Recomp folder"
fi
grep -q 'NSD3Recomp folder not found' "$work/norecomp.log" || fail "missing recomp error is unclear"
mv "$recomp7-moved" "$recomp7"
ok "uninstall reports a missing NSD3Recomp folder"

mutate_release() {
    python3 - "$1" "$2" <<'PY'
import hashlib
import os
import sys
import zipfile

dist, mode = sys.argv[1], sys.argv[2]
zip_path = os.path.join(dist, "D3RPC-linux.zip")
with zipfile.ZipFile(zip_path) as z:
    items = [(i, z.read(i.filename)) for i in z.infolist()]
with zipfile.ZipFile(zip_path, "w") as z:
    for info, data in items:
        if info.filename == "D3RPC/MANIFEST.txt" and mode == "malformed":
            data = data + b"this line is not a manifest entry\n"
        z.writestr(info, data)
    if mode == "extra":
        z.writestr("D3RPC/files/src/host/unlisted.h", b"extra\n")
digest = hashlib.sha256(open(zip_path, "rb").read()).hexdigest()
sums = os.path.join(dist, "SHA256SUMS.txt")
lines = []
with open(sums, encoding="utf-8") as f:
    for line in f:
        if line.rstrip().endswith("D3RPC-linux.zip"):
            line = digest + "  D3RPC-linux.zip\n"
        lines.append(line)
with open(sums, "w", encoding="utf-8") as f:
    f.writelines(lines)
PY
}
for mode in extra malformed; do
    rel_bad="$work/broken-$mode"
    cp -R "$work/dist" "$rel_bad"
    mutate_release "$rel_bad" "$mode"
    rc="$work/broken-$mode/NSD3Recomp"
    dc="$work/broken-$mode/data"
    make_recomp "$rc" "$rel_base"
    make_data "$dc"
    rc_before=$(snapdir "$rc")
    if bash "$root/tools/install.sh" install --recomp "$rc" --data "$dc" \
            --release-dir "$rel_bad" --no-build > "$work/broken-$mode.log" 2>&1; then
        fail "install accepted a release with $mode manifest"
    fi
    [ "$(snapdir "$rc")" = "$rc_before" ] || fail "broken $mode release changed a file"
    [ ! -e "$dc/d3rpc-installer" ] || fail "broken $mode release left state behind"
done
grep -q 'does not list' "$work/broken-extra.log" || fail "unlisted-file error is unclear"
grep -q 'malformed line' "$work/broken-malformed.log" || fail "malformed-manifest error is unclear"
ok "unlisted files and malformed manifest lines stop before any change"

recomp_rl="$work/recomplauncher/NSD3Recomp"
root_rl="$recomp_rl/recompdata"
ps4_rl="$root_rl/ps4"
switch_rl="$root_rl/switch"
make_recomp "$recomp_rl" "$rel_base"
mkdir -p "$ps4_rl/build" "$ps4_rl/saves" "$switch_rl/build" "$switch_rl/saves" "$recomp_rl/toolchain/cmake/bin"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$ps4_rl/build/CMakeCache.txt"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$switch_rl/build/CMakeCache.txt"
: > "$ps4_rl/build/build.ninja"
: > "$switch_rl/build/build.ninja"
: > "$ps4_rl/build/d3"
: > "$switch_rl/build/d3"
mkdir -p "$ps4_rl/build-server" "$switch_rl/build-server"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$ps4_rl/build-server/CMakeCache.txt"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$switch_rl/build-server/CMakeCache.txt"
: > "$ps4_rl/build-server/build.ninja"
: > "$switch_rl/build-server/build.ninja"
cat > "$root_rl/mods.txt" <<'EOF'
# RecompLauncher settings
discord = 1
render_size = 1920x1080
EOF
printf 'ps4\nswitch\n' > "$root_rl/games.txt"
cat > "$recomp_rl/toolchain/cmake/bin/cmake" <<EOF
#!/bin/sh
printf '%s\\n' "\$*" >> "$work/rl-rebuild.log"
EOF
chmod +x "$recomp_rl/toolchain/cmake/bin/cmake"
rl_mods_before=$(sha "$root_rl/mods.txt")
rl_src_before=$(snapdir "$recomp_rl/src/recomp")
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp_rl" \
        --release-dir "$work/dist" 2>&1); then
    printf '%s\n' "$out"
    fail "RecompLauncher install failed"
fi
check_installed "$recomp_rl"
echo "$out" | grep -qF "settings file: $root_rl/mods.txt" || \
    fail "RecompLauncher settings file message is wrong: $out"
grep -qx 'discord_app = 962491557716566056' "$root_rl/mods.txt" || \
    fail "RecompLauncher shared mods.txt did not get discord_app"
grep -qx 'discord_act_images = 0' "$root_rl/mods.txt" || \
    fail "RecompLauncher shared mods.txt did not get discord_act_images"
grep -qx 'render_size = 1920x1080' "$root_rl/mods.txt" || \
    fail "RecompLauncher shared mods.txt lost its launcher line"
[ ! -e "$ps4_rl/saves/mods.txt" ] || fail "RecompLauncher install wrote saves/mods.txt"
[ -f "$ps4_rl/d3rpc-installer/state.json" ] || \
    fail "RecompLauncher install state was not stored in the ps4 data folder"
grep -qF -- "--build $ps4_rl/build --target d3" "$work/rl-rebuild.log" || \
    fail "RecompLauncher install did not rebuild the ps4 build"
grep -qF -- "--build $switch_rl/build --target d3" "$work/rl-rebuild.log" || \
    fail "RecompLauncher install did not rebuild the switch build"
grep -qF -- "--build $ps4_rl/build-server --target d3" "$work/rl-rebuild.log" || \
    fail "RecompLauncher install did not rebuild the ps4 server build"
grep -qF -- "--build $switch_rl/build-server --target d3" "$work/rl-rebuild.log" || \
    fail "RecompLauncher install did not rebuild the switch server build"
if ! out=$(bash "$root/tools/install.sh" uninstall --recomp "$recomp_rl" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "RecompLauncher uninstall failed"
fi
[ "$(sha "$root_rl/mods.txt")" = "$rl_mods_before" ] || \
    fail "RecompLauncher uninstall did not restore the shared mods.txt"
[ "$(snapdir "$recomp_rl/src/recomp")" = "$rl_src_before" ] || \
    fail "RecompLauncher uninstall did not restore the source files"
[ ! -e "$ps4_rl/d3rpc-installer" ] || fail "RecompLauncher uninstall left state behind"
ok "RecompLauncher shared mods.txt and both game builds"

recomp9="$work/rebuild/NSD3Recomp"
data9="$work/rebuild/data"
make_recomp "$recomp9" "$rel_base"
make_data "$data9"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp9" --data "$data9" \
        --release-dir "$work/dist" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "install for rebuild check failed"
fi
printf '%s\n' "$out" | grep -qF "Online host/join server setup is incomplete" || \
    fail "install did not print the missing server setup reminder"
mkdir -p "$recomp9/toolchain/cmake/bin" "$recomp9/toolchain/ninja" "$data9/build" \
    "$data9/build-server" "$data9/server-save"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$data9/build/CMakeCache.txt"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$data9/build-server/CMakeCache.txt"
: > "$data9/build/build.ninja"
: > "$data9/build-server/build.ninja"
: > "$data9/build-server/d3"
: > "$data9/built-server.txt"
cat > "$recomp9/toolchain/cmake/bin/cmake" <<EOF
#!/bin/sh
printf '%s\\n' "\$*" >> "$work/rebuild.log"
printf '%s\\n' "\$PATH" >> "$work/rebuild.path"
EOF
chmod +x "$recomp9/toolchain/cmake/bin/cmake"
if ! out=$(bash "$root/tools/install.sh" repair --recomp "$recomp9" --data "$data9" 2>&1); then
    printf '%s\n' "$out"
    fail "repair with a build folder failed"
fi
grep -qF -- "--build $data9/build --target d3" "$work/rebuild.log" || \
    fail "repair did not rebuild with the bundled cmake"
grep -qF -- "--build $data9/build-server --target d3" "$work/rebuild.log" || \
    fail "repair did not rebuild the server build"
grep -qF "$recomp9/toolchain/cmake/bin" "$work/rebuild.path" || \
    fail "rebuild did not put the bundled cmake folder on PATH"
grep -qF "$recomp9/toolchain/ninja" "$work/rebuild.path" || \
    fail "rebuild did not put the bundled ninja folder on PATH"
ok "rebuild uses the bundled cmake and toolchain PATH"

recomp14="$work/server/NSD3Recomp"
data14="$work/server/auto data"
make_recomp "$recomp14" "$rel_base"
make_data "$data14"
mkdir -p "$recomp14/toolchain/cmake/bin" "$data14/build"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$data14/build/CMakeCache.txt"
: > "$data14/build/build.ninja"
: > "$data14/build/d3"
printf 'test build stamp\n' > "$data14/built.txt"
cat > "$recomp14/toolchain/cmake/bin/cmake" <<EOF
#!/bin/sh
printf '%s\\n' "\$*" >> "$work/server-rebuild.log"
EOF
chmod +x "$recomp14/toolchain/cmake/bin/cmake"
cat > "$recomp14/NSD3Recomp.sh" <<EOF
#!/bin/sh
for arg in "\$@"; do printf '%s\\n' "\$arg"; done > "$work/server-setup.args"
mkdir -p "$data14/build-server" "$data14/server-save"
: > "$data14/build-server/d3"
: > "$data14/build-server/build.ninja"
: > "$data14/built-server.txt"
EOF
chmod +x "$recomp14/NSD3Recomp.sh"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp14" --data "$data14" \
        --release-dir "$work/dist" 2>&1); then
    printf '%s\n' "$out"
    fail "install without a hero save failed"
fi
check_installed "$recomp14"
printf '%s\n' "$out" | grep -qF "Cannot set up the online server without a hero save" || \
    fail "install without a hero did not explain the server setup"
[ ! -e "$work/server-setup.args" ] || fail "install ran server setup without a hero save"
[ ! -e "$data14/build-server" ] || fail "install made build-server without a hero save"
profile14="$data14/saves/44330000000000000000000000000001"
mkdir -p "$profile14/heroes"
: > "$profile14/prefs.dat"
: > "$profile14/heroes/hero.dat"
mkdir -p "$data14/build-server"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$data14/build-server/CMakeCache.txt"
if ! out=$(bash "$root/tools/install.sh" repair --recomp "$recomp14" --data "$data14" 2>&1); then
    printf '%s\n' "$out"
    fail "repair with a hero save failed"
fi
[ -f "$work/server-setup.args" ] || fail "repair did not run NSD3Recomp server setup"
grep -qxF -- "--prepare" "$work/server-setup.args" || fail "server setup is missing --prepare"
grep -qxF -- "--server" "$work/server-setup.args" || fail "server setup is missing --server"
grep -qxF -- "--data=$data14" "$work/server-setup.args" || \
    fail "server setup got the wrong data folder"
printf '%s\n' "$out" | grep -qF "Online host/join server setup is ready." || \
    fail "repair did not report the server setup ready"
[ -f "$data14/build-server/d3" ] && [ -f "$data14/build-server/build.ninja" ] && \
    [ -f "$data14/built-server.txt" ] && [ -d "$data14/server-save" ] || \
    fail "server setup files are incomplete"
printf '%s\n' "$out" | grep -qF "has CMakeCache.txt but no build.ninja" || \
    fail "repair did not explain the half-made server build"
grep -qF -- "--build $data14/build --target d3" "$work/server-rebuild.log" || \
    fail "repair did not rebuild the game build beside a half-made server build"
if grep -qF -- "--build $data14/build-server --target d3" "$work/server-rebuild.log"; then
    fail "repair ran cmake on the half-made server build"
fi
rm -f "$data14/build-server/build.ninja"
if bash "$root/tools/install.sh" repair --recomp "$recomp14" --data "$data14" \
        > "$work/server-broken-build.log" 2>&1; then
    fail "repair accepted a complete server build without build.ninja"
fi
grep -qF "has CMakeCache.txt but no build.ninja" "$work/server-broken-build.log" || \
    fail "server build without build.ninja error is unclear"
ok "installer skips a half-made server build and runs NSD3Recomp --prepare --server when a hero save exists"

if command -v pwsh >/dev/null 2>&1; then
    D3RPC_INSTALL_PS1="$root/tools/install.ps1" pwsh -NoProfile -NonInteractive -Command \
        '$t = $null; $e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($env:D3RPC_INSTALL_PS1, [ref]$t, [ref]$e); if ($e -and $e.Count) { $e | ForEach-Object { [Console]::Error.WriteLine($_.Message) }; exit 1 }' \
        || fail "install.ps1 does not parse"
    ok "install.ps1 parses"
else
    echo "skip  install.ps1 parse (pwsh not found)"
fi

echo "install test: ok, $checks checks"
