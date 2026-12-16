#!/usr/bin/env bash
# Checks what tools/package.sh builds: both system zips, their files, manifests
# and checksums. It builds in a temporary folder; dist/ is untouched.
#
#   ./tests/package_test.sh [root, default: this repo]
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "${1:-$here/..}" && pwd)
if [ ! -f "$root/src/recomp/src/host/presence_activity.h" ] || [ ! -f "$root/src/windows/host/discord.cpp" ]; then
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

# Every file in the generated drop tree must be in both zips.
recomp = os.path.join(root, "src", "recomp")
drop_files = []
for base, dirs, files in os.walk(recomp):
    dirs.sort()
    files.sort()
    for fn in files:
        rel = os.path.relpath(os.path.join(base, fn), recomp).replace(os.sep, "/")
        if rel != "MANIFEST.txt":
            drop_files.append(rel)
drop_files.sort()
if "src/host/discord.cpp" not in drop_files:
    problems.append("src/recomp has no src/host/discord.cpp")

want_version = read(os.path.join(root, "VERSION"))
want_readme = read(os.path.join(root, "README.txt"))
want_license = read(os.path.join(root, "LICENSE"))
want_notice = read(os.path.join(root, "NOTICE.txt"))
want_settings = read(os.path.join(root, "settings", "mods.txt"))
want_tool = read(os.path.join(root, "tools", "d3rpc.py"))
win_only = ["check.cmd", "doctor.cmd", "d3rpc.cmd", "find-data.cmd", "settings.cmd", "install.ps1"]
want_install_sh = read(os.path.join(root, "tools", "install.sh"))
want_install_ps1 = read(os.path.join(root, "tools", "install.ps1"))
zip_names = []
for name, system, discord_source in (
        ("D3RPC-linux.zip", "Linux", os.path.join(root, "src", "recomp", "src", "host", "discord.cpp")),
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
                 "settings/mods.txt", "tools/d3rpc.py", "tools/check.sh",
                 "tools/find-data.sh", "tools/settings.sh", "tools/doctor.sh",
                 "tools/install.sh"):
        if PREFIX + need not in held:
            problems.append("%s lacks %s" % (name, need))
    if held.get(PREFIX + "tools/d3rpc.py") != want_tool:
        problems.append("%s has the wrong tools/d3rpc.py" % name)
    if held.get(PREFIX + "tools/install.sh") != want_install_sh:
        problems.append("%s has the wrong tools/install.sh" % name)
    for script in ("check.sh", "find-data.sh", "settings.sh", "doctor.sh", "install.sh"):
        mode = (infos.get(PREFIX + "tools/" + script).external_attr >> 16) & 0o777
        if not mode & 0o111:
            problems.append("%s tools/%s is not executable" % (name, script))
    for cmd in win_only:
        entry = PREFIX + "tools/" + cmd
        if system == "Windows":
            if entry not in held:
                problems.append("%s lacks tools/%s" % (name, cmd))
            else:
                src = (os.path.join(root, "tools", "windows", cmd) if cmd.endswith(".cmd")
                       else os.path.join(root, "tools", cmd))
                if held[entry] != read(src):
                    problems.append("%s has the wrong tools/%s" % (name, cmd))
        elif entry in held:
            problems.append("%s should not hold the Windows tool tools/%s" % (name, cmd))
    listed = set()
    for rel in drop_files:
        entry = PREFIX + "src/recomp/" + rel
        listed.add(entry)
        if entry not in held:
            problems.append("%s lacks src/recomp/%s" % (name, rel))
    for entry in held:
        if entry.startswith(PREFIX + "src/recomp/") and entry not in listed:
            problems.append("%s has an extra file under src/recomp: %s" % (name, entry[len(PREFIX):]))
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
    if held.get(PREFIX + "src/recomp/src/host/discord.cpp") != want_discord:
        problems.append("%s does not hold the %s discord.cpp" % (name, system))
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
    if held.get("D3RPC-assets/README.txt") != read(os.path.join(assets_dir, "README.txt")):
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

bot_dir = os.path.join(root, "bot")
bot_zip = os.path.join(dist, "d3rpc-board.zip")
bot_classes = ("barbarian.png", "crusader.png", "demon_hunter.png", "monk.png",
               "necromancer.png", "witch_doctor.png", "wizard.png")
want_bot = sorted(["bot.py", "board.py", "requirements.txt", "LICENSE", "NOTICE.txt"]
                  + ["classes/" + n for n in bot_classes])
if not os.path.isfile(bot_zip):
    problems.append("d3rpc-board.zip is missing")
else:
    if "d3rpc-board.zip" not in sums:
        problems.append("d3rpc-board.zip is not in SHA256SUMS.txt")
    if os.path.getsize(bot_zip) > 512 * 1024:
        problems.append("d3rpc-board.zip is over 512 KiB; check the bot host upload limit")
    with zipfile.ZipFile(bot_zip) as z:
        bad = z.testzip()
        if bad:
            problems.append("d3rpc-board.zip has a bad entry: %s" % bad)
        infos = {i.filename: i for i in z.infolist() if not i.is_dir()}
        names = sorted(infos)
        held = {n: z.read(n) for n in names}
    if names != want_bot:
        missing = sorted(set(want_bot) - set(names))
        extra = sorted(set(names) - set(want_bot))
        if missing:
            problems.append("d3rpc-board.zip lacks: " + ", ".join(missing))
        if extra:
            problems.append("d3rpc-board.zip has extra files: " + ", ".join(extra))
    for rel in want_bot:
        src = os.path.join(bot_dir, rel)
        if not os.path.isfile(src):
            problems.append("bot/%s is missing" % rel)
        elif held.get(rel) != read(src):
            problems.append("d3rpc-board.zip has the wrong %s" % rel)
    for name, info in infos.items():
        if info.date_time != (2020, 1, 1, 0, 0, 0):
            problems.append("d3rpc-board.zip has an unstable timestamp: %s" % name)
            break
        if ((info.external_attr >> 16) & 0o777) != 0o644:
            problems.append("d3rpc-board.zip has an unstable mode: %s" % name)
            break
    for bad_name in names:
        if "bot.txt" in bad_name or "__pycache__" in bad_name or bad_name.endswith(".pyc"):
            problems.append("d3rpc-board.zip holds a private or test file: %s" % bad_name)

if problems:
    print("FAIL: " + "; ".join(problems))
    sys.exit(1)
print("package test: ok, Linux and Windows zips, bot deploy zip, manifests and checksums")
PY
