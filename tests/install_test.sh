#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
if [ ! -f "$root/tools/install.sh" ] || [ ! -f "$root/tools/package.sh" ]; then
    echo "install test: no installer or package script in $root"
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

if ! "$root/tools/package.sh" "$work/dist" > "$work/package.log" 2>&1; then
    cat "$work/package.log"
    fail "tools/package.sh failed"
fi
zip="$work/dist/D3RPC-linux.zip"
winzip="$work/dist/D3RPC-windows.zip"
[ -f "$zip" ] || fail "package.sh did not make D3RPC-linux.zip"
[ -f "$winzip" ] || fail "package.sh did not make D3RPC-windows.zip"
unzip -Z1 "$zip" | grep -qx 'D3RPC/tools/install.sh' || fail "Linux zip lacks tools/install.sh"
unzip -Z1 "$winzip" | grep -qx 'D3RPC/tools/install.ps1' || fail "Windows zip lacks tools/install.ps1"

make_recomp() {
    local dir=$1 ver=$2
    mkdir -p "$dir/src/recomp/src/host" "$dir/src/recomp/src/mods" "$dir/src/recomp/src/compat"
    printf 'NSD3Recomp v%s\nNSD3Recomp deadbeef\n' "$ver" > "$dir/release.txt"
    printf 'upstream cmake\n' > "$dir/src/recomp/CMakeLists.txt"
    printf 'upstream dev\n' > "$dir/src/recomp/src/mods/dev.cpp"
    printf 'upstream discord\n' > "$dir/src/recomp/src/host/discord.cpp"
    printf 'upstream mod_settings\n' > "$dir/src/recomp/src/host/mod_settings.cpp"
    printf 'upstream presence\n' > "$dir/src/recomp/src/mods/presence.cpp"
    printf 'namespace D3ModRows {\n// local mod row line\n}  // namespace D3ModRows\n' > "$dir/src/recomp/src/mods/mod_rows.h"
    cat > "$dir/src/recomp/src/mods/options_page.inc" <<'EOF'
// local mod options line
const ModPage sgarModPages[] = {
    D3_MOD_PAGE("Mods: Loot Filter", kD3ModLootRows, -1, -1),
};
#undef D3_MOD_PAGE
const int32 cnModPages = (int32)(sizeof(sgarModPages) / sizeof(sgarModPages[0]));
void sAddRestart(SelectionArray & tList, int32 nPage)
{
    if (nPage == PAGE_LOOT) return;
}
CRefString D3ModOptionsTooltip(const Selection & tSelection)
{
    if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)
    {
        return CRefString("local mod page");
    }
    return StringListFetch(tSelection.m_sToolTip);
}
EOF
    printf 'upstream compat\n' > "$dir/src/recomp/src/compat/d3_mod_settings.h"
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
    for rel in src/host/discord.cpp src/host/mod_settings.cpp src/host/presence_activity.h \
               src/host/sheet_json.h src/host/sheet_post.h src/mods/presence.cpp \
               src/mods/d3rpc_options.h src/compat/d3_mod_settings.h; do
        cmp -s "$dir/src/recomp/$rel" <(unzip -p "$zip" "D3RPC/src/recomp/$rel") || \
            fail "installed $rel does not match the release zip"
    done
    grep -qF '#include "d3rpc_options.h"' "$dir/src/recomp/src/mods/mod_rows.h" || \
        fail "mod_rows.h does not include d3rpc_options.h"
    grep -qF '// local mod row line' "$dir/src/recomp/src/mods/mod_rows.h" || \
        fail "mod_rows.h lost the local mod line"
    grep -qF 'D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),  // PAGE_D3RPC' "$dir/src/recomp/src/mods/options_page.inc" || \
        fail "options_page.inc has no Mods: D3RPC page entry"
    grep -qF 'if (nPage == PAGE_D3RPC) return;' "$dir/src/recomp/src/mods/options_page.inc" || \
        fail "options_page.inc does not skip Restart now for D3RPC"
    grep -qF '// local mod options line' "$dir/src/recomp/src/mods/options_page.inc" || \
        fail "options_page.inc lost the local mod line"
}

recomp="$work/game/NSD3Recomp"
data="$work/game/data"
make_recomp "$recomp" "$rel_base"
make_data "$data"
save_hash=$(sha "$data/saves/character.dat")
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp" --data "$data" \
        --release-dir "$work/dist" 2>&1); then
    printf '%s\n' "$out"
    fail "install failed"
fi
check_installed "$recomp"
[ "$(cat "$data/d3rpc-installer/backup/src/host/discord.cpp")" = "upstream discord" ] || \
    fail "original discord.cpp was not backed up"
[ "$(cat "$data/d3rpc-installer/backup/src/mods/presence.cpp")" = "upstream presence" ] || \
    fail "original presence.cpp was not backed up"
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
[ "$(sha "$data/saves/character.dat")" = "$save_hash" ] || fail "a save file was changed"
[ -z "$(find "$data" -maxdepth 1 -name '.d3rpc-install-tmp.*' -print -quit)" ] || fail "temp folder left behind"
ok "install copies the drop, backs up originals, merges settings and keeps saves"

mods_hash=$(sha "$data/saves/mods.txt")
drop_hash=$(sha "$recomp/src/recomp/src/host/discord.cpp")
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp" --data "$data" \
        --release-dir "$work/dist" 2>&1); then
    printf '%s\n' "$out"
    fail "second install failed"
fi
[ "$(sha "$data/saves/mods.txt")" = "$mods_hash" ] || fail "re-run changed mods.txt"
[ "$(sha "$recomp/src/recomp/src/host/discord.cpp")" = "$drop_hash" ] || fail "re-run changed a drop file"
[ "$(cat "$data/d3rpc-installer/backup/src/host/discord.cpp")" = "upstream discord" ] || \
    fail "re-run overwrote the original backup"
[ "$(grep -c '^discord_app =' "$data/saves/mods.txt")" = 1 ] || fail "re-run duplicated a setting"
ok "re-run is safe and idempotent"

up_version="${rel_base}-$(( ${rel_version#*-} + 1 ))"
updist="$work/dist-up"
mkdir -p "$updist"
python3 - "$zip" "$updist/D3RPC-linux.zip" "$up_version" <<'PY'
import hashlib
import sys
import zipfile

src, dst, version = sys.argv[1:4]
version_data = (version + "\n").encode("utf-8")
with zipfile.ZipFile(src) as zin, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
    for info in zin.infolist():
        data = zin.read(info)
        if info.filename == "D3RPC/VERSION":
            data = version_data
        elif info.filename == "D3RPC/MANIFEST.txt":
            lines = []
            for line in data.decode("utf-8").splitlines():
                parts = line.split()
                if len(parts) == 3 and parts[0] == "VERSION":
                    line = "VERSION %d %s" % (len(version_data), hashlib.sha256(version_data).hexdigest()[:16])
                lines.append(line)
            data = ("\n".join(lines) + "\n").encode("utf-8")
        entry = zipfile.ZipInfo(info.filename, info.date_time)
        entry.compress_type = info.compress_type
        entry.external_attr = info.external_attr
        entry.create_system = info.create_system
        zout.writestr(entry, data)
PY
sha256sum "$updist/D3RPC-linux.zip" | awk '{print $1 "  D3RPC-linux.zip"}' > "$updist/SHA256SUMS.txt"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp" --data "$data" \
        --release-dir "$updist" 2>&1); then
    printf '%s\n' "$out"
    fail "upgrade install failed"
fi
[ "$(awk -F '\t' '$1 == "version" {print $2}' "$data/d3rpc-installer/state")" = "$up_version" ] || \
    fail "upgrade wrote the wrong state version"
[ "$(tr -d '\r\n' < "$data/d3rpc-installer/drop/VERSION")" = "$up_version" ] || \
    fail "upgrade kept the wrong drop VERSION"
echo "$out" | grep -qF "D3RPC $up_version installed" || fail "upgrade message has the wrong version"
[ "$(sha "$data/saves/mods.txt")" = "$mods_hash" ] || fail "upgrade changed mods.txt"
[ "$(cat "$data/d3rpc-installer/backup/src/host/discord.cpp")" = "upstream discord" ] || \
    fail "upgrade overwrote the original backup"
ok "upgrade records the new release version in installer state"

badrecomp="$work/bad/NSD3Recomp"
baddata="$work/bad/data"
make_recomp "$badrecomp" "$rel_base"
make_data "$baddata"
sed -i 's/void sAddRestart(SelectionArray & tList, int32 nPage)/void sAddRestart(Changed & tList, int32 nPage)/' \
    "$badrecomp/src/recomp/src/mods/options_page.inc"
bad_opts=$(sha "$badrecomp/src/recomp/src/mods/options_page.inc")
bad_discord=$(sha "$badrecomp/src/recomp/src/host/discord.cpp")
if out=$(bash "$root/tools/install.sh" install --recomp "$badrecomp" --data "$baddata" \
        --release-dir "$work/dist" 2>&1); then
    fail "install passed with a missing menu hook"
fi
echo "$out" | grep -q 'cannot skip Restart now' || fail "missing hook gave the wrong error"
[ "$(sha "$badrecomp/src/recomp/src/mods/options_page.inc")" = "$bad_opts" ] || \
    fail "failed install changed options_page.inc"
[ "$(sha "$badrecomp/src/recomp/src/host/discord.cpp")" = "$bad_discord" ] || \
    fail "failed install changed an unrelated drop file"
[ ! -e "$badrecomp/src/recomp/src/mods/d3rpc_options.h" ] || fail "failed install added a drop file"
[ ! -e "$baddata/d3rpc-installer" ] || fail "failed install wrote installer state"
[ -z "$(find "$baddata" -maxdepth 1 -name '.d3rpc-*' -print -quit)" ] || fail "failed install left temp files"
ok "missing menu hook stops before changing anything"

printf 'broken\n' > "$recomp/src/recomp/src/host/discord.cpp"
rm -f "$recomp/src/recomp/src/host/presence_activity.h"
grep -v '^discord_act_images = ' "$data/saves/mods.txt" > "$work/mods.tmp"
mv "$work/mods.tmp" "$data/saves/mods.txt"
if ! out=$(bash "$root/tools/install.sh" repair --recomp "$recomp" --data "$data" 2>&1); then
    printf '%s\n' "$out"
    fail "repair failed"
fi
check_installed "$recomp"
grep -qx 'discord_act_images = 0' "$data/saves/mods.txt" || fail "repair did not restore the missing setting"
[ "$(sha "$data/saves/character.dat")" = "$save_hash" ] || fail "repair changed a save file"
ok "repair restores damaged or missing drop files and settings offline"

sed -i 's/^discord_app = .*/discord_app = 12345/' "$data/saves/mods.txt"
if ! out=$(bash "$root/tools/install.sh" uninstall --data "$data" 2>&1); then
    printf '%s\n' "$out"
    fail "uninstall failed"
fi
[ "$(cat "$recomp/src/recomp/src/host/discord.cpp")" = "upstream discord" ] || fail "discord.cpp was not restored"
[ "$(cat "$recomp/src/recomp/src/host/mod_settings.cpp")" = "upstream mod_settings" ] || fail "mod_settings.cpp was not restored"
[ "$(cat "$recomp/src/recomp/src/mods/presence.cpp")" = "upstream presence" ] || fail "presence.cpp was not restored"
grep -qF 'local mod row line' "$recomp/src/recomp/src/mods/mod_rows.h" || fail "mod_rows.h local mod line was not restored"
! grep -qF '#include "d3rpc_options.h"' "$recomp/src/recomp/src/mods/mod_rows.h" || fail "mod_rows.h kept the D3RPC include after uninstall"
grep -qF 'local mod options line' "$recomp/src/recomp/src/mods/options_page.inc" || fail "options_page.inc local mod line was not restored"
! grep -qF 'Mods: D3RPC' "$recomp/src/recomp/src/mods/options_page.inc" || fail "options_page.inc kept the D3RPC page after uninstall"
[ "$(cat "$recomp/src/recomp/src/compat/d3_mod_settings.h")" = "upstream compat" ] || fail "d3_mod_settings.h was not restored"
[ ! -e "$recomp/src/recomp/src/host/presence_activity.h" ] || fail "added presence_activity.h was not removed"
[ ! -e "$recomp/src/recomp/src/host/sheet_json.h" ] || fail "added sheet_json.h was not removed"
[ ! -e "$recomp/src/recomp/src/host/sheet_post.h" ] || fail "added sheet_post.h was not removed"
[ ! -e "$recomp/src/recomp/src/mods/d3rpc_options.h" ] || fail "added d3rpc_options.h was not removed"
grep -qx 'discord_app = 12345' "$data/saves/mods.txt" || fail "uninstall removed a user-edited setting"
! grep -q '^discord_act_images' "$data/saves/mods.txt" || fail "uninstall kept an untouched added setting"
grep -qx 'discord = 0' "$data/saves/mods.txt" || fail "uninstall changed an original setting"
grep -qx 'sheet_key = test-not-real-key' "$data/saves/mods.txt" || fail "uninstall lost sheet_key"
grep -qx 'custom = keep me' "$data/saves/mods.txt" || fail "uninstall lost an unrelated line"
[ ! -e "$data/d3rpc-installer" ] || fail "installer state folder was not removed"
[ "$(sha "$data/saves/character.dat")" = "$save_hash" ] || fail "uninstall changed a save file"
ok "uninstall restores originals, removes added files and keeps user edits"

recomp2="$work/wrong/NSD3Recomp"
data2="$work/wrong/data"
make_recomp "$recomp2" "$wrong_base"
make_data "$data2"
mods_hash2=$(sha "$data2/saves/mods.txt")
if bash "$root/tools/install.sh" install --recomp "$recomp2" --data "$data2" \
        --release-dir "$work/dist" > "$work/wrong.log" 2>&1; then
    fail "install accepted the wrong NSD3Recomp version"
fi
grep -q "for NSD3Recomp v$rel_base" "$work/wrong.log" || fail "wrong-version error is unclear"
[ "$(cat "$recomp2/src/recomp/src/host/discord.cpp")" = "upstream discord" ] || fail "wrong version changed a file"
[ ! -e "$recomp2/src/recomp/src/host/presence_activity.h" ] || fail "wrong version copied a file"
[ "$(sha "$data2/saves/mods.txt")" = "$mods_hash2" ] || fail "wrong version changed mods.txt"
[ ! -e "$data2/d3rpc-installer" ] || fail "wrong version left state behind"
ok "wrong NSD3Recomp version stops before any change"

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
mods_hash3=$(sha "$data3/saves/mods.txt")
if bash "$root/tools/install.sh" install --recomp "$recomp3" --data "$data3" \
        --release-dir "$badrel" > "$work/badsum.log" 2>&1; then
    fail "install accepted a bad checksum"
fi
grep -q 'checksum mismatch' "$work/badsum.log" || fail "bad-checksum error is unclear"
[ "$(cat "$recomp3/src/recomp/src/host/discord.cpp")" = "upstream discord" ] || fail "bad checksum changed a file"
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
mods_hash4=$(sha "$data4/saves/mods.txt")
if bash "$root/tools/install.sh" install --recomp "$recomp4" --data "$data4" \
        --release-dir "$nosum" > "$work/nosum.log" 2>&1; then
    fail "install ran without SHA256SUMS.txt"
fi
grep -q 'no SHA256SUMS.txt' "$work/nosum.log" || fail "missing-checksum error is unclear"
[ "$(cat "$recomp4/src/recomp/src/host/discord.cpp")" = "upstream discord" ] || fail "missing checksum changed a file"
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
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp5" --data "$data5" \
        --zip "$zip" 2>&1); then
    printf '%s\n' "$out"
    fail "--zip install failed"
fi
check_installed "$recomp5"
if ! out=$(bash -s -- uninstall --data "$data5" < "$root/tools/install.sh" 2>&1); then
    printf '%s\n' "$out"
    fail "piped uninstall failed"
fi
[ "$(cat "$recomp5/src/recomp/src/host/discord.cpp")" = "upstream discord" ] || fail "piped uninstall did not restore discord.cpp"
[ ! -e "$recomp5/src/recomp/src/host/sheet_json.h" ] || fail "piped uninstall left an added file"
ok "--zip and the piped one-line form work"

recomp6="$work/auto/NSD3Recomp"
data6="$recomp6/recompdata"
make_recomp "$recomp6" "$rel_base"
make_data "$data6"
if ! out=$(cd "$work/auto" && bash "$root/tools/install.sh" install --recomp "$recomp6" \
        --release-dir "$work/dist" 2>&1); then
    printf '%s\n' "$out"
    fail "install without --data failed"
fi
check_installed "$recomp6"
grep -qx 'discord_app = 962491557716566056' "$data6/saves/mods.txt" || fail "auto-found data folder was not updated"
ok "data folder is found beside the NSD3Recomp folder"

recomp7="$work/win/NSD3Recomp"
data7="$work/win/data"
make_recomp "$recomp7" "$rel_base"
make_data "$data7"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp7" --data "$data7" \
        --zip "$winzip" --system windows 2>&1); then
    printf '%s\n' "$out"
    fail "--system windows install failed"
fi
cmp -s "$recomp7/src/recomp/src/host/discord.cpp" \
    <(unzip -p "$winzip" "D3RPC/src/recomp/src/host/discord.cpp") || \
    fail "--system windows did not install the Windows discord.cpp"
recomp8="$work/mismatch/NSD3Recomp"
data8="$work/mismatch/data"
make_recomp "$recomp8" "$rel_base"
make_data "$data8"
if bash "$root/tools/install.sh" install --recomp "$recomp8" --data "$data8" \
        --zip "$zip" --system windows > "$work/mismatch.log" 2>&1; then
    fail "--system windows accepted D3RPC-linux.zip"
fi
grep -q 'needs D3RPC-windows.zip' "$work/mismatch.log" || fail "--system mismatch error is unclear"
[ ! -e "$data8/d3rpc-installer" ] || fail "--system mismatch left state behind"
ok "--system windows installs the Windows drop and refuses a linux zip"

mv "$recomp7" "$recomp7-moved"
if bash "$root/tools/install.sh" uninstall --data "$data7" > "$work/norecomp.log" 2>&1; then
    fail "uninstall ran with a missing NSD3Recomp folder"
fi
grep -q 'from installer state not found' "$work/norecomp.log" || fail "missing recomp error is unclear"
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
        z.writestr("D3RPC/src/recomp/src/host/unlisted.h", b"extra\n")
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
    if bash "$root/tools/install.sh" install --recomp "$rc" --data "$dc" \
            --release-dir "$rel_bad" > "$work/broken-$mode.log" 2>&1; then
        fail "install accepted a release with $mode manifest"
    fi
    [ "$(cat "$rc/src/recomp/src/host/discord.cpp")" = "upstream discord" ] || \
        fail "broken $mode release changed a file"
    [ ! -e "$dc/d3rpc-installer" ] || fail "broken $mode release left state behind"
done
grep -q 'does not list' "$work/broken-extra.log" || fail "unlisted-file error is unclear"
grep -q 'malformed line' "$work/broken-malformed.log" || fail "malformed-manifest error is unclear"
ok "unlisted files and malformed manifest lines stop before any change"

if command -v pwsh >/dev/null 2>&1; then
    D3RPC_INSTALL_PS1="$root/tools/install.ps1" pwsh -NoProfile -NonInteractive -Command \
        '$t = $null; $e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($env:D3RPC_INSTALL_PS1, [ref]$t, [ref]$e); if ($e -and $e.Count) { $e | ForEach-Object { [Console]::Error.WriteLine($_.Message) }; exit 1 }' \
        || fail "install.ps1 does not parse"
    ok "install.ps1 parses"
else
    echo "skip  install.ps1 parse (pwsh not found)"
fi

echo "install test: ok, $checks checks"
