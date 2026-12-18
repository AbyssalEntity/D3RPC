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

# Stage Linux and Windows drops in the add-only layout, like tools/package.sh,
# without building the release zips or the asset zip.
make_dist() {
    local out=$1 ver=${2:-$rel_version}
    mkdir -p "$out"
    python3 - "$root" "$out" "$ver" <<'PY'
import hashlib
import importlib.util
import os
import pathlib
import shutil
import sys
import tempfile
import zipfile

root = pathlib.Path(sys.argv[1])
out = pathlib.Path(sys.argv[2])
version = sys.argv[3]

spec = importlib.util.spec_from_file_location("make_manifest", root / "tools" / "make_manifest.py")
make_manifest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_manifest)

tools = ["d3rpc.py", "check.sh", "find-data.sh", "settings.sh", "doctor.sh",
         "install.sh", "overlay.py"]
win_tools = ["check.cmd", "doctor.cmd", "d3rpc.cmd", "find-data.cmd", "settings.cmd",
             "install.ps1"]


def stage(drop, system):
    (drop / "settings").mkdir(parents=True)
    (drop / "tools").mkdir()
    shutil.copy2(root / "README.txt", drop / "README.txt")
    shutil.copy2(root / "LICENSE", drop / "LICENSE")
    shutil.copy2(root / "NOTICE.txt", drop / "NOTICE.txt")
    (drop / "VERSION").write_text(version + "\n", encoding="utf-8")
    shutil.copy2(root / "settings" / "mods.txt", drop / "settings" / "mods.txt")
    shutil.copytree(root / "src" / "recomp", drop / "files")
    if system == "Windows":
        shutil.copy2(root / "src" / "windows" / "host" / "discord.cpp",
                     drop / "files" / "src" / "host" / "d3rpc_discord.inc")
    shutil.copytree(root / "blocks", drop / "blocks")
    for name in tools:
        shutil.copy2(root / "tools" / name, drop / "tools" / name)
    if system == "Windows":
        for name in win_tools:
            src = root / "tools" / "windows" / name if name.endswith(".cmd") else root / "tools" / name
            shutil.copy2(src, drop / "tools" / name)
    data = make_manifest.manifest(drop / "files", drop / "blocks", version)
    (drop / "PATCHES.json").write_text(
        __import__("json").dumps(data, indent=2) + "\n", encoding="utf-8")
    lines = [
        "D3RPC for NSD3Recomp",
        "",
        "This add-only overlay is for %s: files/src/host/d3rpc_discord.inc is the %s Discord code."
        % (system, system),
        "",
        "%-46s %9s  %s" % ("path", "bytes", "sha256 (first 16)"),
    ]
    files = sorted(p for p in drop.rglob("*") if p.is_file() and p.name != "MANIFEST.txt")
    for path in files:
        rel = path.relative_to(drop).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()[:16]
        lines.append("%-46s %9d  %s" % (rel, path.stat().st_size, digest))
    (drop / "MANIFEST.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


sums = []
with tempfile.TemporaryDirectory() as tmp:
    for name, system in (("D3RPC-linux.zip", "Linux"), ("D3RPC-windows.zip", "Windows")):
        drop = pathlib.Path(tmp) / system
        stage(drop, system)
        zpath = out / name
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
            for path in sorted(p for p in drop.rglob("*") if p.is_file()):
                rel = "D3RPC/" + path.relative_to(drop).as_posix()
                info = zipfile.ZipInfo(rel, (2020, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                mode = 0o755 if path.suffix in (".sh", ".py") or path.name == "d3rpc.py" else 0o644
                info.external_attr = (0o100000 | mode) << 16
                z.writestr(info, path.read_bytes())
        digest = hashlib.sha256(zpath.read_bytes()).hexdigest()
        sums.append("%s  %s" % (digest, name))
(out / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
PY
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
(recomp / "src/recomp/CMakeLists.txt").write_text("upstream cmake\n", encoding="utf-8")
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
    grep -qF '#include "d3rpc_presence.inc"' "$dir/src/recomp/src/mods/presence.cpp" || \
        fail "presence.cpp does not include d3rpc_presence.inc"
    grep -qF 'D3RPC-BEGIN:settings-helper' "$dir/src/recomp/src/compat/d3_mod_settings.h" || \
        fail "d3_mod_settings.h has no helper block"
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
if ! out=$(bash -s -- uninstall --data "$data5" --no-build < "$root/tools/install.sh" 2>&1); then
    printf '%s\n' "$out"
    fail "piped uninstall failed"
fi
[ "$(snapdir "$recomp5")" = "$recomp5_before" ] || fail "piped uninstall did not restore the source files"
[ ! -e "$recomp5/src/recomp/src/host/sheet_json.h" ] || fail "piped uninstall left an added file"
ok "--zip and the piped one-line form work"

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

recomp9="$work/rebuild/NSD3Recomp"
data9="$work/rebuild/data"
make_recomp "$recomp9" "$rel_base"
make_data "$data9"
if ! out=$(bash "$root/tools/install.sh" install --recomp "$recomp9" --data "$data9" \
        --release-dir "$work/dist" --no-build 2>&1); then
    printf '%s\n' "$out"
    fail "install for rebuild check failed"
fi
mkdir -p "$recomp9/toolchain/cmake/bin" "$recomp9/toolchain/ninja" "$data9/build"
printf 'CMAKE_BUILD_TYPE:STRING=Release\n' > "$data9/build/CMakeCache.txt"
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
grep -qF "$recomp9/toolchain/cmake/bin" "$work/rebuild.path" || \
    fail "rebuild did not put the bundled cmake folder on PATH"
grep -qF "$recomp9/toolchain/ninja" "$work/rebuild.path" || \
    fail "rebuild did not put the bundled ninja folder on PATH"
ok "rebuild uses the bundled cmake and toolchain PATH"

if command -v pwsh >/dev/null 2>&1; then
    D3RPC_INSTALL_PS1="$root/tools/install.ps1" pwsh -NoProfile -NonInteractive -Command \
        '$t = $null; $e = $null; [void][System.Management.Automation.Language.Parser]::ParseFile($env:D3RPC_INSTALL_PS1, [ref]$t, [ref]$e); if ($e -and $e.Count) { $e | ForEach-Object { [Console]::Error.WriteLine($_.Message) }; exit 1 }' \
        || fail "install.ps1 does not parse"
    ok "install.ps1 parses"
else
    echo "skip  install.ps1 parse (pwsh not found)"
fi

echo "install test: ok, $checks checks"
