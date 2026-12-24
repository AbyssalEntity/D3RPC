#!/usr/bin/env python3
import argparse
import glob
import hashlib
import os
import re
import sys
import zipfile

BUILD_MARKERS = ("CMakeCache.txt", "d3", "d3.exe")
RECOMP_GAMES = ("ps4", "switch")


def same_path(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def recomp_launcher_root(folder):
    """Return RecompLauncher's shared data folder for a game data folder, or ''."""
    if not folder:
        return ""
    folder = os.path.abspath(folder)
    if os.path.basename(folder).lower() not in RECOMP_GAMES:
        return ""
    parent = os.path.dirname(folder)
    if not parent or not os.path.isdir(parent):
        return ""
    env = os.environ.get("RECOMPLAUNCHER_DATA", "")
    if env and same_path(env, parent):
        return parent
    if (os.path.isfile(os.path.join(parent, "games.txt")) or
            os.path.isfile(os.path.join(parent, "mods.txt"))):
        return parent
    games = [kind for kind in RECOMP_GAMES if os.path.isdir(os.path.join(parent, kind))]
    if len(games) > 1:
        return parent
    return ""


def mods_file(folder):
    """Return the mods.txt the game reads for this data folder."""
    root = recomp_launcher_root(folder)
    if root:
        return os.path.join(root, "mods.txt")
    return os.path.join(os.path.abspath(folder), "saves", "mods.txt")


def server_build_folders(folder):
    """Return the server build folders that are present for this data folder."""
    folder = os.path.abspath(folder)
    root = recomp_launcher_root(folder)
    found = []
    if root:
        for kind in RECOMP_GAMES:
            build = os.path.join(root, kind, "build-server")
            if os.path.isdir(build) and build not in found:
                found.append(build)
    else:
        build = os.path.join(folder, "build-server")
        if os.path.isdir(build):
            found.append(build)
    return found


def build_folders(folder):
    """Return the game and server build folders to rebuild for this data folder."""
    folder = os.path.abspath(folder)
    root = recomp_launcher_root(folder)
    builds = []
    if root:
        for kind in RECOMP_GAMES:
            build = os.path.join(root, kind, "build")
            if any(os.path.exists(os.path.join(build, name)) for name in BUILD_MARKERS):
                builds.append(build)
    if not builds:
        builds = [os.path.join(folder, "build")]
    for build in server_build_folders(folder):
        if build not in builds:
            builds.append(build)
    return builds


def has_setup_build(folder):
    if not folder or not os.path.isdir(folder):
        return False
    build = os.path.join(folder, "build")
    return any(os.path.isfile(os.path.join(build, name)) for name in BUILD_MARKERS)


def looks_like_data(folder):
    if has_setup_build(folder):
        return True
    if not os.path.isdir(os.path.join(folder, "saves")):
        return False
    root = recomp_launcher_root(folder)
    if root and os.path.isfile(os.path.join(root, "mods.txt")):
        return True
    return (os.path.isfile(os.path.join(folder, "saves", "mods.txt")) or
            os.path.isfile(os.path.join(folder, "logs", "d3.log")))


def is_data_folder(folder):
    return bool(folder) and os.path.isdir(folder) and (
        os.path.isdir(os.path.join(folder, "saves")) or has_setup_build(folder))


def has_our_settings(folder):
    path = mods_file(folder)
    try:
        with open(path, "rb") as f:
            return b"discord_app" in f.read().lower()
    except OSError:
        return False


def state_present(folder):
    state = os.path.join(folder, "d3rpc-installer")
    return (os.path.isfile(os.path.join(state, "state")) or
            os.path.isfile(os.path.join(state, "state.json")))


def steam_library_roots(home):
    vdfs = [os.path.join(home, ".steam", "steam", "steamapps", "libraryfolders.vdf")]
    for pf in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pf:
            vdfs.append(os.path.join(pf, "Steam", "steamapps", "libraryfolders.vdf"))
    roots = []
    for vdf in vdfs:
        try:
            with open(vdf, "r", encoding="utf-8", errors="replace") as f:
                text = f.read()
        except OSError:
            continue
        for lib in re.findall(r'"path"[^"]*"([^"]*)"', text):
            if lib:
                roots.append(os.path.join(lib, "steamapps", "common"))
    return roots


def default_roots(cwd=None):
    home = os.path.expanduser("~")
    here = os.path.dirname(os.path.abspath(__file__))
    roots = [
        cwd or os.getcwd(),
        os.path.dirname(here),
        os.path.join(home, "Games"),
        os.path.join(home, "games"),
        os.path.join(home, "Games", "Recomp Library"),
        os.path.join(home, ".local", "share", "NSD3Recomp"),
        os.path.join(home, ".steam", "steam", "steamapps", "common"),
    ]
    local = os.environ.get("LOCALAPPDATA")
    if local:
        roots.append(os.path.join(local, "NSD3Recomp"))
    for pf in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pf:
            roots.append(os.path.join(pf, "NSD3Recomp"))
            roots.append(os.path.join(pf, "Steam", "steamapps", "common"))
    if os.name == "nt":
        system_drive = os.environ.get("SystemDrive", "C:")
        roots.append(os.path.join(system_drive + os.sep, "Recomp Library"))
    else:
        for d in sorted(glob.glob("/mnt/*")):
            if os.path.isdir(d):
                roots.append(d)
    roots.extend(steam_library_roots(home))
    out = []
    seen = set()
    for path in roots:
        if not path:
            continue
        path = os.path.abspath(path)
        if path not in seen:
            seen.add(path)
            out.append(path)
    return out


def scan_folders(root, pick, limit=50, max_depth=5):
    found = []
    root = os.path.abspath(root)
    if not os.path.isdir(root):
        return found
    base_depth = root.rstrip(os.sep).count(os.sep)
    for current, dirs, _files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        depth = current.rstrip(os.sep).count(os.sep) - base_depth
        if depth >= max_depth:
            dirs[:] = []
        picked = pick(current)
        if picked is not None:
            if picked not in found:
                found.append(picked)
            dirs[:] = []
            if len(found) >= limit:
                break
    return found


def scan_saves_dirs(root, limit=50, max_depth=5):
    return scan_folders(
        root, lambda path: path if os.path.basename(path) == "saves" else None,
        limit, max_depth)


def scan_build_dirs(root, limit=50, max_depth=5):
    def pick(path):
        if os.path.basename(path) == "build":
            parent = os.path.dirname(path)
            if has_setup_build(parent):
                return parent
        return None
    return scan_folders(root, pick, limit, max_depth)


def find_folders(roots=None, recomp=None, cwd=None):
    found = []

    def add(path):
        path = os.path.abspath(path)
        if looks_like_data(path) and path not in found:
            found.append(path)

    def add_with_launcher_games(candidate):
        if not os.path.isdir(candidate):
            return
        add(candidate)
        if (os.path.isfile(os.path.join(candidate, "games.txt")) or
                os.path.isfile(os.path.join(candidate, "mods.txt"))):
            for kind in RECOMP_GAMES:
                add(os.path.join(candidate, kind))

    if recomp:
        recomp = os.path.abspath(recomp)
        parent = os.path.dirname(recomp)
        candidates = [os.path.join(recomp, "recompdata")]
        if parent:
            candidates.append(os.path.join(parent, "recompdata"))
            candidates.append(os.path.join(parent, "data"))
        for candidate in candidates:
            add_with_launcher_games(candidate)
        if not found and os.path.isdir(parent):
            for saves in scan_saves_dirs(parent, limit=20, max_depth=4):
                add(os.path.dirname(saves))
        if not found and os.path.isdir(parent):
            for data in scan_build_dirs(parent, limit=20, max_depth=5):
                add(data)
    else:
        root_list = roots if roots is not None else default_roots(cwd)
        for root in root_list:
            if not root or not os.path.isdir(root):
                continue
            for saves in scan_saves_dirs(root, limit=50, max_depth=5):
                add(os.path.dirname(saves))
            for data in scan_build_dirs(root, limit=50, max_depth=5):
                add(data)
    return found


def choose_installer_data(found, action, flag, hint):
    if not found:
        return "", "no game data folder found. Give its path with %s %s" % (flag, hint)
    if len(found) == 1:
        return found[0], ""
    for candidate in found:
        if state_present(candidate):
            return candidate, ""
    if action != "uninstall":
        with_settings = [c for c in found if has_our_settings(c)]
        if len(with_settings) == 1:
            return with_settings[0], ""
        roots = set(recomp_launcher_root(c) for c in found)
        if len(roots) == 1 and "" not in roots:
            ordered = sorted(found, key=lambda c: (os.path.basename(c).lower() != "ps4", c))
            return ordered[0], ""
    return "", "several game data folders found: %s. Choose one with %s %s" % (
        " ".join(found), flag, hint)


def cmd_find(args):
    flag = args.data_flag
    hint = args.hint
    data = args.data
    if data:
        if not os.path.isdir(data):
            print("data folder not found: %s" % data)
            return 1
        path = os.path.abspath(data)
        if not is_data_folder(path):
            print("not a game data folder (no saves/ or setup build in it): %s" % path)
            return 1
        print(path)
        return 0
    env = os.environ.get("D3_DATA", "")
    if env:
        if is_data_folder(env):
            print(os.path.abspath(env))
            return 0
        print("D3_DATA=%s is not a data folder (no saves/ or setup build in it)" % env)
        return 1
    found = find_folders(recomp=args.recomp or None, cwd=args.cwd or os.getcwd())
    if not found:
        print("no game data folder found. Finish NSD3Recomp setup, or give it with %s %s"
              % (flag, hint))
        return 1
    pick, error = choose_installer_data(found, args.action, flag, hint)
    if error:
        print(error)
        return 1
    print(pick)
    return 0


def cmd_mods_file(args):
    if not args.data or not os.path.isdir(args.data):
        print("data folder not found: %s" % args.data)
        return 1
    path = os.path.abspath(args.data)
    if not is_data_folder(path):
        print("not a game data folder (no saves/ or setup build in it): %s" % path)
        return 1
    print(mods_file(path))
    return 0


def cmd_build_dirs(args):
    if not args.data or not os.path.isdir(args.data):
        print("data folder not found: %s" % args.data)
        return 1
    path = os.path.abspath(args.data)
    if not is_data_folder(path):
        print("not a game data folder (no saves/ or setup build in it): %s" % path)
        return 1
    for build in build_folders(path):
        print(build)
    return 0


def safe_rel(rel):
    if not rel or rel.startswith("/") or rel.startswith("\\"):
        return False
    if len(rel) > 1 and rel[1] == ":":
        return False
    if "\\" in rel:
        return False
    return ".." not in rel.split("/")


def cmd_verify_sums(args):
    if not os.path.isfile(args.sums):
        print("no checksum file: %s" % args.sums)
        return 1
    base = os.path.basename(args.zip)
    want = ""
    try:
        with open(args.sums, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                parts = line.strip().split(None, 1)
                if len(parts) < 2:
                    continue
                name = parts[1].strip()
                if name.startswith("*"):
                    name = name[1:]
                if name == base:
                    want = parts[0].lower()
    except OSError as e:
        print("cannot read %s: %s" % (args.sums, e))
        return 1
    if not want:
        print("%s has no checksum for %s" % (args.sums, base))
        return 1
    try:
        digest = hashlib.sha256()
        with open(args.zip, "rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
        got = digest.hexdigest()
    except OSError as e:
        print("cannot hash %s: %s" % (args.zip, e))
        return 1
    if want != got:
        print("checksum mismatch for %s: the file is not the published release (expected %s, got %s)"
              % (base, want, got))
        return 1
    print("checksum ok: %s" % base)
    return 0


def cmd_verify_manifest(args):
    drop = args.drop
    manifest = os.path.join(drop, "MANIFEST.txt")
    if not os.path.isfile(manifest):
        print("release is incomplete: MANIFEST.txt is missing")
        return 1
    for need in ("VERSION", "LICENSE", "NOTICE.txt"):
        if not os.path.isfile(os.path.join(drop, need)):
            print("release is incomplete: %s is missing" % need)
            return 1
    if not os.path.isdir(os.path.join(drop, "src", "recomp")):
        if not (os.path.isdir(os.path.join(drop, "files")) and
                os.path.isfile(os.path.join(drop, "PATCHES.json")) and
                os.path.isfile(os.path.join(drop, "tools", "overlay.py"))):
            print("release is incomplete: src/recomp or overlay files are missing")
            return 1
    count = 0
    in_entries = False
    listed = set()
    try:
        with open(manifest, "r", encoding="utf-8", errors="replace", newline=None) as f:
            lines = f.read().splitlines()
    except OSError as e:
        print("cannot read %s: %s" % (manifest, e))
        return 1
    for line in lines:
        if re.match(r"^path\s+bytes\s+sha256", line):
            in_entries = True
            continue
        match = re.match(r"^(\S+)\s+(\d+)\s+([0-9a-f]{16})$", line)
        if match:
            rel, size_text, short = match.groups()
            if not safe_rel(rel):
                print("MANIFEST.txt has an unsafe path: %s" % rel)
                return 1
            if rel in listed:
                print("MANIFEST.txt lists a file twice: %s" % rel)
                return 1
            path = os.path.join(drop, *rel.split("/"))
            if not os.path.isfile(path):
                print("release is incomplete: MANIFEST.txt lists a missing file: %s" % rel)
                return 1
            if os.path.getsize(path) != int(size_text):
                print("release file has the wrong size: %s" % rel)
                return 1
            digest = hashlib.sha256()
            try:
                with open(path, "rb") as f:
                    for block in iter(lambda: f.read(1 << 20), b""):
                        digest.update(block)
            except OSError as e:
                print("cannot hash %s: %s" % (path, e))
                return 1
            if digest.hexdigest()[:16] != short:
                print("release file has the wrong checksum: %s" % rel)
                return 1
            listed.add(rel)
            count += 1
        elif in_entries and line.strip():
            print("MANIFEST.txt has a malformed line: %s" % line)
            return 1
    if count == 0:
        print("MANIFEST.txt has no file entries")
        return 1
    for current, dirs, files in os.walk(drop):
        dirs.sort()
        files.sort()
        for name in files:
            path = os.path.join(current, name)
            rel = os.path.relpath(path, drop).replace(os.sep, "/")
            if rel == "MANIFEST.txt":
                continue
            if rel not in listed:
                print("MANIFEST.txt does not list %s" % rel)
                return 1
    return 0


def cmd_extract_zip(args):
    try:
        os.makedirs(args.dest, exist_ok=True)
        with zipfile.ZipFile(args.zip) as z:
            for info in z.infolist():
                name = info.filename
                norm = name.replace("\\", "/")
                if (norm.startswith("/") or (len(norm) > 1 and norm[1] == ":") or
                        ".." in norm.split("/")):
                    print("unsafe path in zip: %s" % name)
                    return 1
            z.extractall(args.dest)
            for info in z.infolist():
                if info.is_dir():
                    continue
                path = os.path.join(args.dest, info.filename)
                if not os.path.isfile(path):
                    continue
                mode = (info.external_attr >> 16) & 0o777
                if mode & 0o111:
                    os.chmod(path, 0o755)
                elif mode:
                    os.chmod(path, 0o644)
    except (OSError, zipfile.BadZipFile, RuntimeError, NotImplementedError) as e:
        print("cannot unpack %s: %s" % (args.zip, e))
        return 1
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description="Shared D3RPC data and release checks.")
    sub = parser.add_subparsers(dest="command", required=True)
    find = sub.add_parser("find", help="print the game data folder")
    find.add_argument("--data", default="")
    find.add_argument("--recomp", default="")
    find.add_argument("--cwd", default="")
    find.add_argument("--action", default="install")
    find.add_argument("--data-flag", default="--data")
    find.add_argument("--hint", default="/path/to/data")
    sums = sub.add_parser("verify-sums", help="check a release zip against SHA256SUMS.txt")
    sums.add_argument("--zip", required=True)
    sums.add_argument("--sums", required=True)
    manifest = sub.add_parser("verify-manifest", help="check a release drop against MANIFEST.txt")
    manifest.add_argument("--drop", required=True)
    extract = sub.add_parser("extract-zip", help="unpack a release zip safely")
    extract.add_argument("--zip", required=True)
    extract.add_argument("--dest", required=True)
    mods = sub.add_parser("mods-file", help="print the mods.txt file the game reads")
    mods.add_argument("--data", required=True)
    builds = sub.add_parser("build-dirs", help="print the build folders to rebuild")
    builds.add_argument("--data", required=True)
    args = parser.parse_args(argv)
    if args.command == "find":
        return cmd_find(args)
    if args.command == "verify-sums":
        return cmd_verify_sums(args)
    if args.command == "verify-manifest":
        return cmd_verify_manifest(args)
    if args.command == "extract-zip":
        return cmd_extract_zip(args)
    if args.command == "mods-file":
        return cmd_mods_file(args)
    if args.command == "build-dirs":
        return cmd_build_dirs(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
