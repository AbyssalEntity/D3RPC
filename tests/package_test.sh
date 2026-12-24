#!/usr/bin/env bash
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
if [ ! -f "$root/src/recomp/src/host/presence_activity.h" ] || [ ! -f "$root/src/windows/host/discord.cpp" ] || [ ! -d "$root/blocks" ]; then
    echo "package test: no drop in $root"
    exit 2
fi

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

if [ "${D3RPC_REQUIRE_ASSETS:-0}" = "1" ] && [ ! -f "$root/assets/diff_normal.webp" ]; then
    echo "FAIL: assets are missing but D3RPC_REQUIRE_ASSETS=1"
    exit 1
fi

if ! "$root/tools/package.sh" "$work/dist" > "$work/package.log" 2>&1; then
    cat "$work/package.log"
    echo "FAIL: tools/package.sh failed"
    exit 1
fi
if ! "$root/tools/package.sh" "$work/dist2" > "$work/package2.log" 2>&1; then
    cat "$work/package2.log"
    echo "FAIL: the second tools/package.sh run failed"
    exit 1
fi
for f in "$work/dist"/*; do
    name=$(basename "$f")
    if ! cmp -s "$f" "$work/dist2/$name"; then
        echo "FAIL: the package is not reproducible: $name"
        exit 1
    fi
done
[ "$(ls "$work/dist" | LC_ALL=C sort)" = "$(ls "$work/dist2" | LC_ALL=C sort)" ] || {
    echo "FAIL: the two package runs made different file names"
    exit 1
}

python3 - "$root" "$work/dist" <<'PY'
import hashlib
import os
import re
import sys
import zipfile

root, dist = sys.argv[1], sys.argv[2]
problems = []
PREFIX = "D3RPC/"

def sha256(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    with open(path, "rb") as f:
        return f.read()

sums = {}
with open(os.path.join(dist, "SHA256SUMS.txt"), encoding="utf-8") as f:
    for line in f:
        line = line.strip()
        if line:
            digest, name = line.split(None, 1)
            sums[name.strip()] = digest
for name, digest in sums.items():
    path = os.path.join(dist, name)
    if not os.path.isfile(path):
        problems.append("SHA256SUMS.txt names a missing file: %s" % name)
    elif sha256(read(path)) != digest:
        problems.append("SHA256SUMS.txt is wrong for %s" % name)

recomp = os.path.join(root, "src", "recomp")
file_rels = []
for base, dirs, files in os.walk(recomp):
    dirs.sort()
    files.sort()
    for fn in files:
        rel = os.path.relpath(os.path.join(base, fn), recomp).replace(os.sep, "/")
        if rel != "MANIFEST.txt":
            file_rels.append(rel)
file_rels.sort()
block_rels = []
blocks_dir = os.path.join(root, "blocks")
for base, dirs, files in os.walk(blocks_dir):
    dirs.sort()
    files.sort()
    for fn in files:
        rel = os.path.relpath(os.path.join(base, fn), blocks_dir).replace(os.sep, "/")
        block_rels.append(rel)
block_rels.sort()
if "src/host/d3rpc_discord.inc" not in file_rels:
    problems.append("src/recomp has no src/host/d3rpc_discord.inc")
if not block_rels:
    problems.append("blocks has no block source files")

want_version = read(os.path.join(root, "VERSION"))
want_readme = read(os.path.join(root, "docs", "quick-start.md"))
want_license = read(os.path.join(root, "LICENSE"))
want_notice = read(os.path.join(root, "NOTICE.txt"))
want_settings = read(os.path.join(root, "settings", "mods.txt"))
want_tool = read(os.path.join(root, "tools", "d3rpc.py"))
want_data = read(os.path.join(root, "tools", "d3_data.py"))
win_only = ["check.cmd", "doctor.cmd", "d3rpc.cmd", "find-data.cmd", "settings.cmd", "install.ps1", "install.cmd"]
want_install_sh = read(os.path.join(root, "tools", "install.sh"))
want_install_ps1 = read(os.path.join(root, "tools", "install.ps1"))
want_overlay = read(os.path.join(root, "tools", "overlay.py"))
want_patches = read(os.path.join(root, "PATCHES.json"))
zip_names = []
for name, system, discord_source in (
        ("D3RPC-linux.zip", "Linux", os.path.join(root, "src", "recomp", "src", "host", "d3rpc_discord.inc")),
        ("D3RPC-windows.zip", "Windows", os.path.join(root, "src", "windows", "host", "discord.cpp"))):
    path = os.path.join(dist, name)
    if not os.path.isfile(path):
        problems.append("%s is missing" % name)
        continue
    if name not in sums:
        problems.append("%s is not in SHA256SUMS.txt" % name)
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        if bad:
            problems.append("%s has a bad entry: %s" % (name, bad))
        infos = {i.filename: i for i in z.infolist() if not i.is_dir()}
        names = sorted(infos)
        zip_names.append(names)
        held = {n: z.read(n) for n in names}
    for need in ("MANIFEST.txt", "README.txt", "LICENSE", "NOTICE.txt", "VERSION",
                 "settings/mods.txt", "PATCHES.json", "tools/d3rpc.py", "tools/d3_data.py",
                 "tools/check.sh", "tools/find-data.sh", "tools/settings.sh", "tools/doctor.sh",
                 "tools/install.sh", "tools/overlay.py"):
        if PREFIX + need not in held:
            problems.append("%s lacks %s" % (name, need))
    if held.get(PREFIX + "tools/d3rpc.py") != want_tool:
        problems.append("%s has the wrong tools/d3rpc.py" % name)
    if held.get(PREFIX + "tools/d3_data.py") != want_data:
        problems.append("%s has the wrong tools/d3_data.py" % name)
    if held.get(PREFIX + "tools/install.sh") != want_install_sh:
        problems.append("%s has the wrong tools/install.sh" % name)
    if held.get(PREFIX + "tools/overlay.py") != want_overlay:
        problems.append("%s has the wrong tools/overlay.py" % name)
    patches_bytes = held.get(PREFIX + "PATCHES.json")
    if patches_bytes is None:
        problems.append("%s lacks PATCHES.json" % name)
    else:
        try:
            patches = __import__("json").loads(patches_bytes.decode("utf-8"))
        except ValueError as err:
            problems.append("%s has bad PATCHES.json: %s" % (name, err))
            patches = {}
        if patches.get("format") != 1 or patches.get("release") != want_version.decode("utf-8").strip():
            problems.append("%s PATCHES.json has the wrong format or release" % name)
        for entry in patches.get("add", []):
            rel = entry.get("source", "")
            data = held.get(PREFIX + rel)
            if data is None or sha256(data.replace(b"\r\n", b"\n")) != entry.get("sha256"):
                problems.append("%s PATCHES.json does not match %s" % (name, rel))
        for entry in patches.get("block", []):
            rel = entry.get("source", "")
            data = held.get(PREFIX + rel)
            if data is None or sha256(data.replace(b"\r\n", b"\n")) != entry.get("sha256"):
                problems.append("%s PATCHES.json does not match %s" % (name, rel))
        if system == "Linux":
            expected = __import__("json").loads(want_patches.decode("utf-8"))
            for entry in expected.get("add", []):
                src = entry.get("source", "")
                if src.startswith("src/recomp/"):
                    entry["source"] = "files/" + src[len("src/recomp/"):]
            if patches != expected:
                problems.append("%s has PATCHES.json that does not match the repository manifest" % name)
    for script in ("check.sh", "find-data.sh", "settings.sh", "doctor.sh", "install.sh", "overlay.py"):
        mode = (infos.get(PREFIX + "tools/" + script).external_attr >> 16) & 0o777
        if not mode & 0o111:
            problems.append("%s tools/%s is not executable" % (name, script))
    for cmd in win_only:
        entry = PREFIX + "tools/" + cmd
        if system == "Windows":
            if entry not in held:
                problems.append("%s lacks tools/%s" % (name, cmd))
            else:
                src = (os.path.join(root, "tools", "install.cmd") if cmd == "install.cmd"
                       else os.path.join(root, "tools", "windows", cmd) if cmd.endswith(".cmd")
                       else os.path.join(root, "tools", cmd))
                if held[entry] != read(src):
                    problems.append("%s has the wrong tools/%s" % (name, cmd))
        elif entry in held:
            problems.append("%s should not hold the Windows tool tools/%s" % (name, cmd))
    listed = set()
    for rel in file_rels:
        entry = PREFIX + "files/" + rel
        listed.add(entry)
        if rel == "src/host/d3rpc_discord.inc":
            continue
        if entry not in held:
            problems.append("%s lacks files/%s" % (name, rel))
        elif held[entry] != read(os.path.join(recomp, rel.replace("/", os.sep))):
            problems.append("%s has the wrong files/%s" % (name, rel))
    for rel in block_rels:
        entry = PREFIX + "blocks/" + rel
        listed.add(entry)
        if entry not in held:
            problems.append("%s lacks blocks/%s" % (name, rel))
        elif held[entry] != read(os.path.join(blocks_dir, rel.replace("/", os.sep))):
            problems.append("%s has the wrong blocks/%s" % (name, rel))
    for entry in held:
        if entry.startswith(PREFIX + "files/") and entry not in listed:
            problems.append("%s has an extra file under files: %s" % (name, entry[len(PREFIX):]))
        if entry.startswith(PREFIX + "blocks/") and entry not in listed:
            problems.append("%s has an extra file under blocks: %s" % (name, entry[len(PREFIX):]))
    if held.get(PREFIX + "VERSION") != want_version:
        problems.append("%s has the wrong VERSION" % name)
    if held.get(PREFIX + "README.txt") != want_readme:
        problems.append("%s has the wrong README.txt" % name)
    if held.get(PREFIX + "LICENSE") != want_license:
        problems.append("%s has the wrong LICENSE" % name)
    if held.get(PREFIX + "NOTICE.txt") != want_notice:
        problems.append("%s has the wrong NOTICE.txt" % name)
    if held.get(PREFIX + "settings/mods.txt") != want_settings:
        problems.append("%s has the wrong settings/mods.txt" % name)
    want_discord = read(discord_source)
    if held.get(PREFIX + "files/src/host/d3rpc_discord.inc") != want_discord:
        problems.append("%s does not hold the %s discord code" % (name, system))
    manifest = held.get(PREFIX + "MANIFEST.txt", b"").decode("utf-8", "replace")
    if ("for %s:" % system) not in manifest:
        problems.append("%s MANIFEST.txt does not name %s" % (name, system))
    listed_manifest = set()
    for line in manifest.splitlines():
        m = re.match(r"^(\S+)\s+(\d+)\s+([0-9a-f]{16})$", line)
        if not m:
            continue
        rel, size, short = m.groups()
        listed_manifest.add(rel)
        data = held.get(PREFIX + rel)
        if data is None:
            problems.append("%s MANIFEST.txt lists a missing file: %s" % (name, rel))
        elif len(data) != int(size) or sha256(data)[:16] != short:
            problems.append("%s MANIFEST.txt is wrong for %s" % (name, rel))
    expected_manifest = set()
    for entry in held:
        if entry.startswith(PREFIX) and entry != PREFIX + "MANIFEST.txt":
            expected_manifest.add(entry[len(PREFIX):])
    if listed_manifest != expected_manifest:
        missing = sorted(expected_manifest - listed_manifest)
        extra = sorted(listed_manifest - expected_manifest)
        if missing:
            problems.append("%s MANIFEST.txt omits: %s" % (name, ", ".join(missing)))
        if extra:
            problems.append("%s MANIFEST.txt has extra: %s" % (name, ", ".join(extra)))
if len(zip_names) == 2:
    linux_names, windows_names = set(zip_names[0]), set(zip_names[1])
    want_extra = set(PREFIX + "tools/" + cmd for cmd in win_only)
    if linux_names - windows_names:
        problems.append("the Windows zip lacks files the Linux zip holds: %s"
                        % ", ".join(sorted(linux_names - windows_names)))
    if windows_names - linux_names != want_extra:
        problems.append("the Windows zip's extra files are not the expected Windows tools: %s"
                        % ", ".join(sorted(windows_names - linux_names)))

assets_dir = os.path.join(root, "assets")
assets_zip = os.path.join(dist, "D3RPC-assets.zip")
want_assets = ["README.txt", "NOTICE.txt", "game.webp", "game-1024.webp", "difficulty-sheet.webp"]
want_assets += ["act%d.webp" % i for i in range(1, 6)]
want_assets += ["rift.webp"]
want_assets += ["diff_%s.webp" % name for name in ("normal", "hard", "expert", "master")]
want_assets += ["diff_torment%d.webp" % i for i in range(1, 17)]
if os.path.isfile(os.path.join(assets_dir, "diff_normal.webp")):
    if not os.path.isfile(assets_zip):
        problems.append("D3RPC-assets.zip is missing")
if os.path.isfile(assets_zip):
    if "D3RPC-assets.zip" not in sums:
        problems.append("D3RPC-assets.zip is not in SHA256SUMS.txt")
    with zipfile.ZipFile(assets_zip) as z:
        bad = z.testzip()
        if bad:
            problems.append("D3RPC-assets.zip has a bad entry: %s" % bad)
        names = sorted(n for n in z.namelist() if not n.endswith("/"))
        held = {n: z.read(n) for n in names}
    expected = sorted("D3RPC-assets/" + n for n in want_assets)
    missing = sorted(set(expected) - set(names))
    extra = sorted(set(names) - set(expected))
    if missing:
        problems.append("D3RPC-assets.zip lacks: " + ", ".join(missing))
    if extra:
        problems.append("D3RPC-assets.zip has extra files: " + ", ".join(extra))
    for n in names:
        if n.lower().endswith((".png", ".jpg", ".jpeg")):
            problems.append("D3RPC-assets.zip holds an old picture: %s" % n)
    if held.get("D3RPC-assets/README.txt") != read(os.path.join(root, "docs", "assets.md")):
        problems.append("D3RPC-assets.zip has the wrong README.txt")
    if held.get("D3RPC-assets/NOTICE.txt") != read(os.path.join(root, "NOTICE.txt")):
        problems.append("D3RPC-assets.zip has the wrong NOTICE.txt")
    for n in want_assets:
        if not n.endswith(".webp"):
            continue
        src = os.path.join(assets_dir, n)
        if not os.path.isfile(src):
            problems.append("assets/%s is missing" % n)
        elif held.get("D3RPC-assets/" + n) != read(src):
            problems.append("D3RPC-assets.zip has the wrong %s" % n)

if problems:
    print("FAIL: " + "; ".join(problems))
    sys.exit(1)
print("package test: ok, Linux and Windows zips, manifests and checksums")
PY
