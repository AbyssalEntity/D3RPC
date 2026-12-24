#!/usr/bin/env python3
import contextlib
import glob
import hashlib
import io
import json
import os
import platform
import re
import shutil
import socket
import stat
import sys
import tempfile

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import d3_data

DROP_FILES = [
    'src/host/d3rpc_discord.inc',
    'src/host/d3rpc_mod_settings.inc',
    'src/host/d3rpc_settings.h',
    'src/host/presence_activity.h',
    'src/host/server_control.cpp',
    'src/host/server_control.h',
    'src/host/sheet_json.h',
    'src/host/sheet_post.h',
    'src/mods/d3rpc_options.h',
    'src/mods/d3rpc_presence.inc',
    'src/mods/d3rpc_version.h',
    'src/mods/host_session.cpp',
    'src/mods/host_session.h',
    'src/mods/online_menu_host.inc',
    'src/mods/server_host.cpp',
    'src/mods/server_host.h',
    'src/nn/ldn/ldn_portmap.inc',
    'src/nn/ldn/portmap.cpp',
    'src/nn/ldn/portmap.h',
    'src/nn/ldn/upnp_network.inc',
    'src/nn/ldn/upnp_network_api.inc',
]
SHARED_BLOCKS = [
    ('CMakeLists.txt', 'D3RPC-BEGIN:cmake-headless-define'),
    ('CMakeLists.txt', 'D3RPC-BEGIN:cmake-headless-source'),
    ('CMakeLists.txt', 'D3RPC-BEGIN:d3rpc-recomp-version-cmake'),
    ('cmake/DecompSources.cmake', 'D3RPC-BEGIN:decomp-host-server'),
    ('cmake/DecompSources.cmake', 'D3RPC-BEGIN:host-session-cmake'),
    ('src/host/discord.cpp', 'D3RPC-BEGIN:discord-d3rpc'),
    ('src/host/discord.cpp', 'D3RPC-BEGIN:discord-disable'),
    ('src/host/main.cpp', 'D3RPC-BEGIN:main-server-control-include'),
    ('src/host/main.cpp', 'D3RPC-BEGIN:main-server-control-start'),
    ('src/host/mod_settings.cpp', 'D3RPC-BEGIN:mod-settings-d3rpc'),
    ('src/host/mod_settings.cpp', 'D3RPC-BEGIN:mod-settings-disable'),
    ('src/mods/mod_rows.h', 'D3RPC-BEGIN:menu-rows-include'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-accept'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-count-disable'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-count-enable'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-flow'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-globals'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-host-inc'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-includes'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-kind-disable'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-kind-enable'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-kindof'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-label'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-label-fit'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-open-poll'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-start'),
    ('src/mods/online_menu.cpp', 'D3RPC-BEGIN:online-update-poll'),
    ('src/mods/options_page.inc', 'D3RPC-BEGIN:d3rpc-version-row'),
    ('src/mods/options_page.inc', 'D3RPC-BEGIN:page-entry'),
    ('src/mods/options_page.inc', 'D3RPC-BEGIN:page-id'),
    ('src/mods/options_page.inc', 'D3RPC-BEGIN:restart-skip'),
    ('src/mods/options_page.inc', 'D3RPC-BEGIN:tooltip'),
    ('src/mods/presence.cpp', 'D3RPC-BEGIN:presence-d3rpc'),
    ('src/mods/presence.cpp', 'D3RPC-BEGIN:presence-disable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-close-reset'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-close-stop'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-create-outside-port'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-destroy-stop-disable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-destroy-stop-enable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-include-portmap'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-outside-port-state'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-prologue-disable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-prologue-enable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-protocol-check'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-put-peers'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-read-peers-outside'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-read-peers-port'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-router-disable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-router-enable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-version-disable'),
    ('src/nn/ldn/ldn.cpp', 'D3RPC-BEGIN:ldn-version-enable'),
    ('src/nn/ldn/upnp.cpp', 'D3RPC-BEGIN:upnp-cpp-disable'),
    ('src/nn/ldn/upnp.cpp', 'D3RPC-BEGIN:upnp-cpp-enable'),
    ('src/nn/ldn/upnp.h', 'D3RPC-BEGIN:upnp-h-disable'),
    ('src/nn/ldn/upnp.h', 'D3RPC-BEGIN:upnp-h-enable'),
    ('tools/release.py', 'D3RPC-BEGIN:release-keep-d3rpc'),
]

def here_dir():
    return os.path.dirname(os.path.abspath(__file__))

def tool_name():
    return os.environ.get("D3RPC_TOOL_NAME") or os.path.basename(sys.argv[0])

def read_lines(path):
    with open(path, "r", encoding="utf-8", errors="replace", newline=None) as f:
        return f.read().splitlines()

def find_data_roots(args):
    if args:
        return list(args)
    return d3_data.default_roots()

def find_data(args, show_also=True, emit=True):
    env = os.environ.get("D3_DATA", "")
    if env:
        if d3_data.is_data_folder(env):
            if emit:
                sys.stdout.write(env + "\n")
            return env, 0
        sys.stderr.write("find-data: D3_DATA=%s is not a data folder (no saves/ or setup build in it)\n" % env)
        return "", 1

    found = d3_data.find_folders(roots=find_data_roots(args))
    if not found:
        sys.stderr.write("find-data: no data folder found. Give its path: %s /path/to/data\n"
                         % tool_name())
        return "", 1

    pick = found[0]
    for candidate in found:
        if d3_data.has_our_settings(candidate):
            pick = candidate
            break
    if show_also:
        for candidate in found:
            if candidate != pick:
                sys.stderr.write("find-data: also here: %s\n" % candidate)
    if emit:
        sys.stdout.write(pick + "\n")
    return pick, 0

def read_mods_value(mods, name):
    value = ""
    try:
        lines = read_lines(mods)
    except OSError:
        return ""
    for raw in lines:
        line = raw.lstrip(" \t")
        if line == "" or line[0] in "#;[":
            continue
        parts = re.split(r"[ \t=]+", line)
        if parts and parts[0] == name:
            val = re.sub(r"^[^ \t=]+[ \t]*=?[ \t]*", "", line)
            val = val.replace("\r", "")
            val = val.rstrip(" \t")
            value = val
    return value

def is_on(value):
    low = (value or "").lower()
    if low in ("", "0", "-", "off", "false"):
        return False
    return True

def short_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:16]

def full_hash(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()

def manifest_data():
    path = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)),
                                         "..", "PATCHES.json"))
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("add"), list) and \
                isinstance(data.get("block"), list):
            return data
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None

def manifest_add_hashes():
    data = manifest_data()
    hashes = {}
    if not data:
        return hashes
    prefix = "src/recomp/"
    for item in data.get("add", []):
        rel = item.get("path", "") if isinstance(item, dict) else ""
        digest = item.get("sha256", "") if isinstance(item, dict) else ""
        if isinstance(rel, str) and rel.startswith(prefix) and isinstance(digest, str) and digest:
            hashes[rel[len(prefix):]] = digest.lower()
    return hashes

def drop_version():
    path = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)),
                                         "..", "VERSION"))
    try:
        with open(path, "r", encoding="utf-8") as f:
            version = f.read().strip()
        if version:
            return version
    except OSError:
        pass
    data = manifest_data()
    release = data.get("release", "") if data else ""
    return release if isinstance(release, str) else ""

def release_base(version):
    return version.split("-", 1)[0].strip() if isinstance(version, str) else ""

def recomp_version(recomp):
    try:
        lines = read_lines(os.path.join(recomp, "release.txt"))
    except OSError:
        lines = []
    if lines:
        match = re.match(r"^NSD3Recomp\s+v?(\d+\.\d+\.\d+)", lines[0].strip())
        if match:
            return match.group(1)
    try:
        lines = read_lines(os.path.join(recomp, "VERSION"))
    except OSError:
        lines = []
    if lines:
        match = re.match(r"^v?(\d+\.\d+\.\d+)", lines[0].strip())
        if match:
            return match.group(1)
    return ""

def version_status(recomp):
    installed = drop_version()
    have = recomp_version(recomp)
    lines = ["D3RPC version: %s" % (installed if installed else "(not found)")]
    if have:
        lines.append("NSD3Recomp version: v%s" % have)
    else:
        lines.append("NSD3Recomp version: (not found in %s)"
                     % os.path.join(recomp, "release.txt"))
    mismatch = False
    if installed and have:
        base = release_base(installed)
        if base and base != have:
            mismatch = True
            lines.append("  WARNING: D3RPC %s is for NSD3Recomp v%s, but this folder has "
                         "NSD3Recomp v%s. Install the matching D3RPC release."
                         % (installed, base, have))
    return lines, mismatch

def build_status(data, recomp):
    build_dir = os.path.join(data, "build")
    binary = ""
    for name in ("d3", "d3.exe"):
        path = os.path.join(build_dir, name)
        if os.path.isfile(path):
            binary = path
            break
    if not binary:
        if os.path.isdir(build_dir):
            return "Build: MISSING (no %s/d3 or d3.exe); build target d3." % build_dir
        return "Build: MISSING (no %s); finish setup and build target d3." % build_dir
    parts = manifest_parts()
    add_only, _glue = parts if parts else (DROP_FILES, SHARED_BLOCKS)
    newest = 0.0
    newest_rel = ""
    base = os.path.join(recomp, "src", "recomp")
    for rel in add_only:
        path = os.path.join(base, *rel.split("/"))
        try:
            mtime = os.path.getmtime(path)
        except OSError:
            continue
        if mtime > newest:
            newest = mtime
            newest_rel = rel
    try:
        binary_mtime = os.path.getmtime(binary)
    except OSError:
        return ""
    if newest and binary_mtime < newest:
        return "Build: STALE (%s is older than %s); rebuild target d3." % (binary, newest_rel)
    return "Build: up to date (%s)" % binary

def manifest_parts():
    """Read add-only paths and glue markers from the release manifest."""
    path = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)),
                                         "..", "PATCHES.json"))
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return None
        adds = data.get("add", [])
        blocks = data.get("block", [])
        if not isinstance(adds, list) or not isinstance(blocks, list):
            return None
        prefix = "src/recomp/"
        add_only = []
        for item in adds:
            rel = item.get("path", "")
            if isinstance(rel, str) and rel.startswith(prefix):
                add_only.append(rel[len(prefix):])
        glue = []
        for item in blocks:
            rel = item.get("path", "")
            bid = item.get("id", "")
            if isinstance(rel, str) and rel.startswith(prefix) and isinstance(bid, str) and bid:
                glue.append((rel[len(prefix):], "D3RPC-BEGIN:" + bid))
        if add_only:
            return add_only, glue
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return None

def drop_report(recomp):
    lines = []
    missing = 0
    mismatched = 0
    parts = manifest_parts()
    add_only, glue = parts if parts else (DROP_FILES, SHARED_BLOCKS)
    add_hashes = manifest_add_hashes()
    base = os.path.join(recomp, "src", "recomp")
    for rel in add_only:
        path = os.path.join(base, *rel.split("/"))
        if os.path.isfile(path):
            digest = full_hash(path)
            line = "  %-42s %8s bytes  %s" % (rel, os.path.getsize(path), digest[:16])
            want = add_hashes.get(rel, "")
            if want:
                if digest.lower() == want:
                    line += "  (matches PATCHES.json)"
                else:
                    line += "  (DIFFERS from PATCHES.json)"
                    mismatched += 1
            lines.append(line)
        else:
            lines.append("  %-42s MISSING" % rel)
            missing = 1
    glue_by_path = {}
    for rel, marker in glue:
        glue_by_path.setdefault(rel, []).append(marker)
    for rel in sorted(glue_by_path):
        path = os.path.join(base, *rel.split("/"))
        marked = False
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    text = f.read()
                marked = all(marker in text for marker in glue_by_path[rel])
            except OSError:
                marked = False
        if marked:
            lines.append("  %-42s marked block present" % rel)
        else:
            lines.append("  %-42s MISSING marked block" % rel)
            missing = 1
    if mismatched:
        lines.append("  (%d added file(s) do not match PATCHES.json; install the matching release and build again.)"
                     % mismatched)
    return lines, missing, mismatched

def drop_file_sizes(recomp):
    lines, missing, _mismatched = drop_report(recomp)
    return lines, missing

def find_discord_socket():
    dirs = [
        os.environ.get("XDG_RUNTIME_DIR", ""),
        os.environ.get("TMPDIR", ""),
        os.environ.get("TMP", ""),
        os.environ.get("TEMP", ""),
        "/tmp",
    ]
    for d in dirs:
        if not d:
            continue
        for sub in ("", "/app/com.discordapp.Discord", "/snap.discord"):
            pattern = os.path.join(d + sub, "discord-ipc-*")
            for s in sorted(glob.glob(pattern)):
                try:
                    if stat.S_ISSOCK(os.stat(s).st_mode):
                        return s
                except OSError:
                    pass
    if os.name == "nt":
        for i in range(10):
            pipe = r"\\.\pipe\discord-ipc-%d" % i
            if os.path.exists(pipe):
                return pipe
    return ""

def scrub_line(line, sheet_key, host_key=""):
    line = (line or "").replace("\r", "")
    for secret in (sheet_key, host_key):
        if secret:
            line = line.replace(secret, "(hidden)")
    line = re.sub(r"((token|DISCORD_TOKEN|sheet_key|host_key)\s*[:=]\s*)\S+",
                  r"\1(hidden)", line, flags=re.I)
    line = re.sub(r"(mods:\s+(?:sheet_key|host_key)\s+).*", r"\1(hidden)", line, flags=re.I)
    return line

def cmd_check(args):
    tool = tool_name()
    data = args[0] if len(args) > 0 else ""
    recomp = args[1] if len(args) > 1 else ""
    out = []
    if not data:
        with contextlib.redirect_stderr(io.StringIO()):
            path, code = find_data([], show_also=False, emit=False)
        if code == 0 and path:
            data = path
            out.append("Data folder: %s" % data)
    if not data:
        sys.stdout.write("\n".join(out + [
            "usage: %s <path to the game's data folder (it holds saves/ or a finished setup build)>" % tool
        ]) + "\n")
        return 2

    mods = d3_data.mods_file(data)
    log = os.path.join(data, "logs", "d3.log")
    assets = os.path.join(here_dir(), "..", "assets")
    assets = os.path.normpath(assets) if os.path.isdir(assets) else ""

    def asset_file(key):
        if assets:
            return "%s/%s.webp" % (assets, key)
        return "%s.webp in D3RPC-assets.zip" % key

    if not os.path.isfile(mods):
        sys.stdout.write("\n".join(out + [
            "No %s yet. Start the game once with D3RPC, or run the D3RPC installer first: it makes the file." % mods
        ]) + "\n")
        return 1

    app = read_mods_value(mods, "discord_app")
    image = read_mods_value(mods, "discord_image")
    acts = read_mods_value(mods, "discord_act_images")
    private = read_mods_value(mods, "discord_private")
    hide_menus = read_mods_value(mods, "discord_hide_menus")
    on = read_mods_value(mods, "discord")
    sheet_url = read_mods_value(mods, "sheet_url")
    sheet_key = read_mods_value(mods, "sheet_key")
    sheet_enabled = read_mods_value(mods, "sheet_enabled")
    host_url = read_mods_value(mods, "host_url")
    host_key = read_mods_value(mods, "host_key")
    host_invites = read_mods_value(mods, "host_invites")
    host_passcode = read_mods_value(mods, "host_passcode")
    sheet_on = setting_flag(sheet_enabled, True)

    out.append("discord            %s" % (on if on else "(not set: the presence is off)"))
    out.append("discord_app        %s" % (app if app else "(not set: nothing is sent)"))
    out.append("discord_image      %s" % (image if image else "(not set: no large picture)"))
    out.append("discord_act_images %s   (1: act1..act5 take over the large picture)"
               % (acts if acts else "0"))
    out.append("discord_private    %s   (1: only Playing Diablo III on the profile)"
               % (private if private else "0"))
    out.append("discord_hide_menus %s   (1: no Discord card in the menus)"
               % (hide_menus if hide_menus else "0"))
    out.append("sheet_url          %s"
               % (sheet_url if sheet_url else "(not set: the sheet is off)"))
    if sheet_key:
        out.append("sheet_key          (set, %d bytes)" % len(sheet_key))
    else:
        out.append("sheet_key          (not set: the sheet is off)")
    out.append("sheet_enabled      %s   (0: stop sheet posts; default on)"
               % (sheet_enabled if sheet_enabled else "1 (default)"))
    out.append("host_url           %s" % (host_url if host_url else "(not set)"))
    if host_key:
        out.append("host_key           (set, %d bytes)" % len(host_key))
    else:
        out.append("host_key           (not set)")
    out.append("host_invites       %s   (0: guest join is refused)"
               % (host_invites if host_invites else "1"))
    out.append("host_passcode      %s   (1: send the passcode to the bot; default off)"
               % (host_passcode if host_passcode else "0"))
    out.append("")
    out.append("Keys the game asks for, and the file to upload under each:")
    if image:
        out.append("  %-16s %s" % (image, asset_file(image)))
    for name in ("normal", "hard", "expert", "master"):
        key = "diff_" + name
        out.append("  %-16s %s" % (key, asset_file(key)))
    for i in range(1, 17):
        key = "diff_torment%d" % i
        out.append("  %-16s %s" % (key, asset_file(key)))
    if assets:
        acts_hint = "%s/act1.webp .. act5.webp" % assets
    else:
        acts_hint = "act1.webp .. act5.webp in D3RPC-assets.zip"
    out.append("  %-16s %s   (only with discord_act_images = 1)"
               % ("act1 .. act5", acts_hint))
    out.append("")
    if os.path.isfile(log):
        out.append("Last discord and sheet lines in %s:" % log)
        shown = []
        for line in read_lines(log):
            if re.search(r"discord|sheet|host", line, re.I):
                shown.append(scrub_line(line, sheet_key, host_key))
        shown = shown[-6:]
        if shown:
            out.extend(shown)
        else:
            out.append("  (none yet)")
    else:
        out.append("No %s yet. Start the game." % log)

    if recomp:
        out.append("")
        out.append("The D3RPC files in %s:" % recomp)
        version_lines, _version_bad = version_status(recomp)
        out.extend(version_lines)
        lines, missing, mismatched = drop_report(recomp)
        out.extend(lines)
        out.append(build_status(data, recomp))
        if manifest_data() is None:
            out.append("  (PATCHES.json is missing; only file names and marked blocks were checked)")
        elif missing:
            out.append("  Run the D3RPC installer (or install the release again) for %s, then build again." % recomp)
        elif mismatched:
            out.append("  The added files differ from PATCHES.json; install the matching release, then build again.")
        else:
            out.append("  (all added files match PATCHES.json and the marked blocks are present)")

    found = find_discord_socket()
    out.append("")
    if found:
        out.append("Discord: open (it talks at %s)" % found)
    else:
        out.append("Discord: not open. Start the Discord program, then start the game again.")

    low = (on or "").lower()
    if low == "":
        state = "not set in %s" % mods
    elif low in ("0", "-", "off", "false"):
        state = "off (%s)" % on
    else:
        state = "on"

    out.append("")
    if sheet_url and sheet_key and sheet_on:
        out.append("Sheet: on (%s). The log must say \"sheet: posted the sheet (HTTP 200)\"."
                   % sheet_url)
    elif sheet_url and sheet_key:
        out.append("Sheet: off (sheet_enabled is 0 in mods.txt).")
    else:
        out.append("Sheet: off (needs sheet_url and sheet_key in mods.txt).")

    out.append("")
    out.append("RESULT: discord %s." % state)
    if found and state == "on":
        out.append("        The presence should show within 15 seconds of the game starting.")
    sys.stdout.write("\n".join(out) + "\n")
    return 0

def system_name():
    if hasattr(os, "uname"):
        u = os.uname()
        return "%s %s %s" % (u.sysname, u.release, u.machine)
    return "%s %s %s" % (platform.system(), platform.release(), platform.machine())

def probe_socket(path):
    if os.name == "nt":
        return "open"
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(1)
        s.connect(path)
        s.close()
        return "open"
    except OSError:
        return "refused"

def cmd_doctor(args):
    tool = tool_name()
    out = []
    if len(args) > 2:
        sys.stdout.write("\n".join([
            "usage: %s [path to the game's data folder] [path to the NSD3Recomp folder]" % tool,
            "RESULT: too many paths.",
        ]) + "\n")
        return 2

    data = args[0] if len(args) > 0 else ""
    recomp = args[1] if len(args) > 1 else ""

    if data:
        if not os.path.isdir(data):
            sys.stdout.write("\n".join([
                "Not a data folder: %s" % data,
                "RESULT: wrong data folder path. Give the folder that holds saves/ or a finished setup build.",
            ]) + "\n")
            return 2
        if not d3_data.is_data_folder(data):
            sys.stdout.write("\n".join([
                "Not a data folder: %s (no saves/ folder or setup build in it)" % data,
                "RESULT: wrong data folder path. Give the folder that holds saves/ or a finished setup build.",
            ]) + "\n")
            return 2
        data = os.path.abspath(data)
    else:
        path, code = find_data([], show_also=True, emit=False)
        if code != 0 or not path:
            sys.stdout.write("RESULT: no data folder found. Give its path: %s /path/to/data [path to NSD3Recomp folder]\n"
                             % tool)
            return 2
        data = path

    if recomp:
        if not os.path.isdir(recomp):
            sys.stdout.write("\n".join([
                "Not an NSD3Recomp folder: %s" % recomp,
                "RESULT: wrong NSD3Recomp folder path.",
            ]) + "\n")
            return 2
        recomp = os.path.abspath(recomp)

    mods = d3_data.mods_file(data)
    log = os.path.join(data, "logs", "d3.log")
    missing = 0
    on = ""
    sheet_url = ""
    sheet_key = ""
    sheet_enabled = ""
    host_key = ""

    out.append("D3RPC doctor report")
    out.append("System: %s" % system_name())
    out.append("Data folder: %s" % data)
    version_bad = False
    if recomp:
        out.append("NSD3Recomp folder: %s" % recomp)
        version_lines, version_bad = version_status(recomp)
        out.extend(version_lines)
    else:
        out.append("NSD3Recomp folder: (not given; pass it as the second path to list the drop files)")
    out.append("")

    if recomp:
        out.append("D3RPC drop files:")
        lines, missing, mismatched = drop_report(recomp)
        out.extend(lines)
        out.append(build_status(data, recomp))
        if manifest_data() is None:
            out.append("  (PATCHES.json is missing; only file names and marked blocks were checked)")
        elif missing:
            out.append("  Run the D3RPC installer (or install the release again) for %s, then build again." % recomp)
        elif mismatched:
            out.append("  The added files differ from PATCHES.json; install the matching release, then build again.")
        else:
            out.append("  (all added files match PATCHES.json and the marked blocks are present)")
    else:
        out.append("D3RPC drop files: (not checked; give the NSD3Recomp folder as the second path)")
    out.append("")

    if os.path.isfile(mods):
        on = read_mods_value(mods, "discord")
        app = read_mods_value(mods, "discord_app")
        image = read_mods_value(mods, "discord_image")
        acts = read_mods_value(mods, "discord_act_images")
        private = read_mods_value(mods, "discord_private")
        hide_menus = read_mods_value(mods, "discord_hide_menus")
        language = read_mods_value(mods, "discord_language")
        sheet_url = read_mods_value(mods, "sheet_url")
        sheet_key = read_mods_value(mods, "sheet_key")
        sheet_enabled = read_mods_value(mods, "sheet_enabled")
        host_url = read_mods_value(mods, "host_url")
        host_key = read_mods_value(mods, "host_key")
        host_invites = read_mods_value(mods, "host_invites")
        host_passcode = read_mods_value(mods, "host_passcode")
        out.append("Settings in %s:" % mods)
        out.append("  discord            %s" % (on if on else "(not set)"))
        out.append("  discord_app        %s" % (app if app else "(not set)"))
        out.append("  discord_image      %s" % (image if image else "(not set)"))
        out.append("  discord_act_images %s" % (acts if acts else "(not set)"))
        out.append("  discord_private    %s" % (private if private else "(not set)"))
        out.append("  discord_hide_menus %s" % (hide_menus if hide_menus else "(not set)"))
        out.append("  discord_language   %s" % (language if language else "(not set)"))
        out.append("  sheet_url          %s" % (sheet_url if sheet_url else "(not set)"))
        if sheet_key:
            out.append("  sheet_key          (set, hidden)")
        else:
            out.append("  sheet_key          (not set)")
        out.append("  sheet_enabled      %s" % (sheet_enabled if sheet_enabled else "(not set: on)"))
        out.append("  host_url           %s" % (host_url if host_url else "(not set)"))
        if host_key:
            out.append("  host_key           (set, hidden)")
        else:
            out.append("  host_key           (not set)")
        out.append("  host_invites       %s" % (host_invites if host_invites else "(not set)"))
        out.append("  host_passcode      %s" % (host_passcode if host_passcode else "(not set: off)"))
        for name in ("discord_button1", "discord_button2"):
            value = read_mods_value(mods, name)
            out.append("  %s          %s" % (name, "(set)" if value else "(not set)"))
    else:
        out.append("Settings: no %s yet. Start the game once with D3RPC, or run the D3RPC installer first: it makes the file." % mods)
    out.append("")

    log_lines = read_lines(log) if os.path.isfile(log) else []

    if os.path.isfile(log):
        out.append("Last log lines from %s:" % log)
        for label, pattern in (("discord", "discord:"), ("sheet", "sheet:")):
            matches = [line for line in log_lines if pattern in line.lower()]
            shown = [scrub_line(line, sheet_key, host_key) for line in matches[-5:]]
            if shown:
                out.append("  %s:" % label)
                for line in shown:
                    out.append("    " + line)
            else:
                out.append("  %s: (none yet)" % label)
    else:
        out.append("Log: no %s yet. Start the game once." % log)
    out.append("")

    log_state = ""
    if os.path.isfile(log):
        for line in log_lines:
            s = line.replace("\r", "")
            if re.fullmatch(r"discord: connected[ \t]*", s):
                log_state = "discord: connected"
            elif s.startswith("discord: cannot connect: "):
                log_state = s
            elif re.match(r"^discord: Discord isn.t running", s):
                log_state = "discord: cannot connect: no Discord socket found (old build)"
            elif re.match(r"^discord: Discord did not answer the handshake", s):
                log_state = "discord: cannot connect: the Discord socket gave no answer (old build)"
            elif re.match(r"^discord: discord_app ", s):
                log_state = s

    out.append("Discord log check:")
    log_kind = ""
    log_fix = ""
    if not os.path.isfile(log):
        out.append("  State: no log yet. Start the game once.")
        log_kind = "no log yet"
    elif not log_state:
        out.append("  State: no Discord line in the log (the game never got to Discord).")
        low = (on or "").lower()
        if low in ("0", "-", "off", "false"):
            log_kind = "discord off"
            log_fix = ("Discord presence is off in mods.txt (discord = %s). "
                       "Set discord = 1, then start the game again." % on)
        elif low == "":
            log_kind = "discord not set"
            log_fix = ("discord is not set in mods.txt. Add discord = 1, then start the game again.")
        else:
            log_kind = "no Discord line"
            log_fix = ("The log has no Discord line, so the game never got to Discord. "
                       "Check discord_app in mods.txt, load a hero, and look for a new discord: line.")
    else:
        if log_state == "discord: connected":
            out.append("  State: connected (the log says discord: connected).")
            log_kind = "connected"
        elif "refused the connection" in log_state:
            out.append("  State: Discord refused the connection (stale socket file).")
            log_kind = "Discord refused connection"
            log_fix = ("The Discord socket refused the connection. Quit Discord fully "
                       "(tray icon -> Quit) and open it again. The game reconnects by itself "
                       "within 15 seconds.")
        elif "taken or busy" in log_state:
            out.append("  State: the Discord socket is taken or busy.")
            log_kind = "Discord socket taken"
            log_fix = ("Another program may hold the Discord socket, or it did not answer "
                       "as Discord. Restart Discord (quit from the tray, then open it again). "
                       "The game reconnects by itself within 15 seconds.")
        elif "gave no answer" in log_state:
            out.append("  State: the Discord socket gave no answer.")
            log_kind = "Discord socket empty"
            log_fix = ("The Discord socket gave no answer. Restart Discord (quit from the "
                       "tray, then open it again). The game reconnects by itself within 15 seconds.")
        elif "closed the handshake" in log_state:
            out.append("  State: Discord closed the handshake.")
            log_kind = "Discord refused handshake"
            log_fix = ("Discord refused the game's connection. Check discord_app in mods.txt "
                       "(the application id), then restart Discord. The game reconnects by "
                       "itself within 15 seconds.")
        elif "no Discord socket found" in log_state:
            out.append("  State: no Discord socket found.")
            log_kind = "no Discord socket"
            log_fix = ("Discord is closed or has no socket. Open Discord and sign in; "
                       "the game reconnects by itself within 15 seconds.")
        elif "discord_app" in log_state:
            out.append("  State: discord_app is not a valid application id.")
            log_kind = "discord_app bad"
            log_fix = "Set discord_app in mods.txt to the Discord application id (a number)."
        else:
            out.append("  State: unknown Discord line in the log.")
            log_kind = "unknown"
    if log_fix:
        out.append("  Fix: %s" % log_fix)
    out.append("")

    discord_sock = find_discord_socket()
    sock_state = "none"
    if discord_sock:
        sock_state = probe_socket(discord_sock)
    if sock_state == "open":
        out.append("Discord: open (socket %s)" % discord_sock)
    elif sock_state == "refused":
        out.append("Discord: socket file present, but it refuses connections (%s)" % discord_sock)
    else:
        out.append("Discord: not open (no IPC socket found)")

    low = (on or "").lower()
    if low == "":
        state = "not set in mods.txt"
    elif low in ("0", "-", "off", "false"):
        state = "off (discord = %s)" % on
    else:
        state = "on"
    if sheet_url and sheet_key and setting_flag(sheet_enabled, True):
        sheet_state = "on"
    else:
        sheet_state = "off"

    out.append("")
    code = 0 if os.path.isfile(mods) else 1
    result = "RESULT: discord %s" % state
    if sock_state == "open":
        result += "; Discord open"
    elif sock_state == "refused":
        result += "; Discord socket refused"
    else:
        result += "; Discord not open"
    result += "; sheet %s" % sheet_state
    if log_kind:
        result += "; log: %s" % log_kind
    if recomp:
        if missing == 0 and mismatched == 0:
            result += "; drop files complete"
        elif missing:
            result += "; drop files incomplete"
        else:
            result += "; drop files differ"
        if version_bad:
            result += "; version mismatch"
    if not os.path.isfile(mods):
        result += "; no mods.txt yet"
    out.append(result + ".")
    sys.stdout.write("\n".join(out) + "\n")
    return code

def split_mods_text(text):
    parts = text.split("\n")
    if parts and parts[-1] == "":
        parts.pop()
    return parts

def key_of_line(line):
    key = line.lstrip(" \t")
    if key == "" or key[0] in "#;[":
        return None
    parts = re.split(r"[ \t=]+", key)
    return parts[0] if parts else None

def write_mods(mods, records):
    folder = os.path.dirname(mods) or "."
    tmp = ""
    try:
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(mods) + ".tmp.", dir=folder)
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            for line in records:
                f.write(line + "\n")
        try:
            shutil.copymode(mods, tmp)
        except OSError:
            try:
                os.chmod(tmp, 0o644)
            except OSError:
                pass
        os.replace(tmp, mods)
        tmp = ""
        return True
    except OSError:
        if not tmp:
            sys.stderr.write("cannot make a temporary file beside %s\n" % mods)
        return False
    finally:
        if tmp:
            try:
                os.unlink(tmp)
            except OSError:
                pass

def settings_set(mods, name, value):
    try:
        with open(mods, "r", encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
    except OSError:
        return False
    done = False
    records = []
    for line in split_mods_text(text):
        key = key_of_line(line)
        if key == name:
            if not done:
                records.append("%s = %s" % (name, value))
                done = True
            continue
        records.append(line)
    if not done:
        records.append("%s = %s" % (name, value))
    if write_mods(mods, records):
        if name.strip().lower() in SECRET_SETTINGS:
            sys.stdout.write("%s = (set, hidden)\n" % name)
        else:
            sys.stdout.write("%s = %s\n" % (name, value))
        return True
    return False

def settings_unset(mods, name):
    try:
        with open(mods, "r", encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
    except OSError:
        return False
    records = []
    for line in split_mods_text(text):
        if key_of_line(line) == name:
            continue
        records.append(line)
    if write_mods(mods, records):
        sys.stdout.write("%s taken out\n" % name)
        return True
    return False

SECRET_SETTINGS = ("sheet_key", "host_key")

def settings_list(mods):
    try:
        with open(mods, "r", encoding="utf-8", errors="replace", newline="") as f:
            text = f.read()
    except OSError:
        return False
    for line in split_mods_text(text):
        if line.strip(" \t\r") == "":
            continue
        if line.startswith("#") or line.startswith(";"):
            continue
        key = key_of_line(line)
        if key and key.lower() in SECRET_SETTINGS:
            value = read_mods_value(mods, key)
            sys.stdout.write("%s = %s\n" % (key, "(set, hidden)" if value else ""))
        else:
            sys.stdout.write(line + "\n")
    return True

def setting_flag(value, default=False):
    low = (value or "").strip().lower()
    if low == "":
        return default
    return low not in ("0", "-", "off", "false")

def setting_state(value, default):
    if (value or "").strip() == "":
        return "on (default)" if default else "off (default)"
    return "on" if setting_flag(value) else "off"

ONOFF_SETTING_KEYS = ("discord", "discord_act_images", "discord_private",
                     "discord_hide_menus", "sheet_enabled", "host_invites", "host_passcode")
LANGUAGE_CODES = ("en", "de", "fr", "es", "it", "pl", "ru", "ko", "zh", "zh-TW")
DIFF_NAME_KEYS = tuple(["normal", "hard", "expert", "master"] +
                       ["torment%d" % i for i in range(1, 17)])
D3RPC_SETTING_KEYS = ONOFF_SETTING_KEYS + (
    "discord_app", "discord_image", "discord_language", "discord_button1", "discord_button2",
    "sheet_url", "sheet_key", "host_url", "host_key",
)

def trim_ascii(text):
    return (text or "").strip(" \t\r\n")

def language_known(value):
    low = (value or "").lower()
    if not low:
        return True
    if low.startswith("zh"):
        return True
    return any(low.startswith(code) for code in ("en", "de", "fr", "es", "it", "pl", "ru", "ko"))

def button_problem(value):
    text = value or ""
    if "|" not in text:
        return 'must be "Label | https://url"'
    label_raw, url_raw = text.split("|", 1)
    label = trim_ascii(label_raw)
    url = trim_ascii(url_raw)
    if not label or not url:
        return 'must be "Label | https://url"'
    label_bytes = label.encode("utf-8")
    url_bytes = url.encode("utf-8")
    if not 1 <= len(label_bytes) <= 32:
        return "label must be 1 to 32 bytes"
    if any(c < 0x20 or c == 0x7f for c in label_bytes):
        return "label must not have control characters"
    if not url.startswith("https://") or len(url_bytes) <= len("https://") or len(url_bytes) > 512:
        return "URL must start with https:// and be 9 to 512 bytes"
    if any(c <= 0x20 or c == 0x7f or c in (0x22, 0x5c) for c in url_bytes):
        return "URL must not have spaces, control characters, quotes or backslashes"
    return ""

def url_problem(url, sheet=False):
    if not url or any(ch.isspace() or ord(ch) < 32 for ch in url):
        return "is empty or contains spaces"
    if "?" in url or "#" in url:
        return "must not have a query or # part"
    if url.startswith("https://"):
        rest = url[len("https://"):]
    elif url.startswith("http://"):
        rest = url[len("http://"):]
    else:
        return "must start with https://"
    if not rest or rest.startswith("/"):
        return "has no host name"
    hostpart = rest.split("/", 1)[0]
    if "@" in hostpart:
        return "must not have a user name"
    if hostpart.startswith("["):
        end = hostpart.find("]")
        if end < 0:
            return "has a wrong host name"
        hostname = hostpart[:end + 1].lower()
        tail = hostpart[end + 1:]
        port = tail[1:] if tail.startswith(":") else ""
        if tail and not tail.startswith(":"):
            return "has a wrong host name"
    else:
        hostname, _, port = hostpart.partition(":")
        hostname = hostname.lower()
    if url.startswith("http://") and hostname not in ("localhost", "127.0.0.1", "[::1]"):
        return "must use https:// (http:// only for localhost or 127.0.0.1)"
    if port and (not port.isdigit() or not 1 <= int(port) <= 65535):
        return "has a wrong port"
    if sheet:
        path = "/" + rest.split("/", 1)[1] if "/" in rest else "/"
        if not path.endswith("/sheet"):
            return "must end with /sheet"
    return ""

def settings_check(mods):
    try:
        with open(mods, "r", encoding="utf-8", errors="replace", newline=None) as f:
            lines = f.read().splitlines()
    except OSError as error:
        sys.stdout.write("Cannot read %s: %s\nsettings check: 0 warning(s), 1 error(s)\n"
                         % (mods, error))
        return 1
    issues = []
    counts = {"warning": 0, "error": 0}

    def say(level, line_number, message):
        counts[level] += 1
        issues.append("line %d: %s: %s" % (line_number, level, message))

    values = {}
    first_line = {}
    present = set()
    for line_number, raw in enumerate(lines, 1):
        stripped = raw.strip(" \t")
        if not stripped or stripped[0] in "#;[":
            continue
        if stripped.startswith("="):
            say("warning", line_number, "malformed line: no setting name")
            continue
        m = re.match(r"^([A-Za-z0-9_.-]+)(?:[ \t=]+(.*))?$", stripped)
        if not m:
            say("warning", line_number, "malformed line")
            continue
        key = m.group(1)
        value = (m.group(2) or "").strip(" \t")
        if key.startswith("diff_name_"):
            if key in first_line:
                say("warning", line_number, 'duplicate key "%s" (first on line %d; the last line wins)'
                    % (key, first_line[key]))
            else:
                first_line[key] = line_number
            suffix = key[len("diff_name_"):]
            if suffix not in DIFF_NAME_KEYS:
                say("warning", line_number,
                    '"%s" is not a known picture key (use normal, hard, expert, master or torment1..torment16)'
                    % key)
            if not value:
                say("warning", line_number, '"%s" is empty' % key)
            elif len(value.encode("utf-8")) > 63:
                say("warning", line_number, '"%s" is longer than 63 bytes and will be cut' % key)
            continue
        if key not in D3RPC_SETTING_KEYS:
            if key.startswith(("discord_", "sheet_", "host_")) or key in ("sheet", "host"):
                say("warning", line_number, 'unknown D3RPC key "%s"' % key)
            continue
        present.add(key)
        if key in first_line:
            say("warning", line_number, 'duplicate key "%s" (first on line %d; the last line wins)'
                % (key, first_line[key]))
        else:
            first_line[key] = line_number
        values[key] = value

    for key in ONOFF_SETTING_KEYS:
        if key in values and values[key]:
            low = values[key].lower()
            if low not in ("-1", "0", "1", "-", "off", "false", "on", "true", "yes"):
                say("warning", first_line[key], '"%s" is not a known on/off value; the game treats it as on'
                    % key)

    app = values.get("discord_app", "")
    if "discord_app" in values and app and not app.isdigit():
        say("error", first_line["discord_app"], "discord_app must be a number")

    if "discord_image" in values and (not values["discord_image"] or re.search(r"\s", values["discord_image"])):
        say("warning", first_line["discord_image"], "discord_image is empty or has spaces")

    language = values.get("discord_language", "")
    if language and not language_known(language):
        say("warning", first_line["discord_language"],
            "unknown language code (use en, de, fr, es, it, pl, ru, ko, zh or zh-TW)")

    for key in ("discord_button1", "discord_button2"):
        if key not in values:
            continue
        why = button_problem(values[key])
        if why:
            say("warning", first_line[key], "%s %s" % (key, why))

    def check_pair(url_key, key_key, sheet):
        url = values.get(url_key, "") if url_key in present else ""
        secret = values.get(key_key, "") if key_key in present else ""
        if url and not secret:
            say("error", first_line[url_key], "%s is set without %s" % (url_key, key_key))
        if secret and not url:
            say("error", first_line[key_key], "%s is set without %s" % (key_key, url_key))
        if url:
            why = url_problem(url, sheet=sheet)
            if why:
                say("error", first_line[url_key], "%s %s" % (url_key, why))
        return bool(url and secret)

    sheet_ok = check_pair("sheet_url", "sheet_key", True)
    host_ok = check_pair("host_url", "host_key", False)
    if sheet_ok and host_ok and values.get("sheet_key") == values.get("host_key"):
        say("error", first_line["host_key"], "host_key and sheet_key must be different")
    if "sheet_enabled" in values and not sheet_ok:
        say("warning", first_line["sheet_enabled"],
            "sheet_enabled is set but sheet_url and sheet_key are not both set")
    for key in ("host_invites", "host_passcode"):
        if key in values and not host_ok:
            say("warning", first_line[key],
                "%s is set but host_url and host_key are not both set" % key)

    sys.stdout.write("mods.txt: %s\n" % mods)
    if issues:
        sys.stdout.write("\n".join(issues) + "\n")
        sys.stdout.write("settings check: %d warning(s), %d error(s)\n"
                         % (counts["warning"], counts["error"]))
    else:
        sys.stdout.write("settings check: ok\n")
    return 1 if counts["error"] else 0

def settings_menu(mods):
    while True:
        on = read_mods_value(mods, "discord")
        if (on or "").strip() == "":
            state = "on (the build's value)"
        elif setting_flag(on):
            state = "on"
        else:
            state = "off"
        sys.stdout.write("\n")
        sys.stdout.write("mods.txt: %s\n" % mods)
        sys.stdout.write("  1  Discord presence  %s\n" % state)
        sys.stdout.write("  2  the large picture  %s\n" % read_mods_value(mods, "discord_image"))
        sys.stdout.write("  3  act pictures       %s\n" % read_mods_value(mods, "discord_act_images"))
        sys.stdout.write("  4  name language      %s\n" % read_mods_value(mods, "discord_language"))
        sys.stdout.write("  5  the application    %s\n" % read_mods_value(mods, "discord_app"))
        sys.stdout.write("  6  private presence   %s\n"
                         % setting_state(read_mods_value(mods, "discord_private"), False))
        sys.stdout.write("  7  hide in menus      %s\n"
                         % setting_state(read_mods_value(mods, "discord_hide_menus"), False))
        sys.stdout.write("  8  board sheet        %s\n"
                         % setting_state(read_mods_value(mods, "sheet_enabled"), True))
        sys.stdout.write("  9  server invites     %s\n"
                         % setting_state(read_mods_value(mods, "host_invites"), True))
        sys.stdout.write("  10 send passcode      %s\n"
                         % setting_state(read_mods_value(mods, "host_passcode"), False))
        sys.stdout.write("  11 show every setting\n")
        sys.stdout.write("  0  done\n")
        sys.stdout.write("Choose a number: ")
        sys.stdout.flush()
        choice = sys.stdin.readline()
        if choice == "":
            break
        choice = choice.rstrip("\r\n")
        if choice == "1":
            if state == "off":
                settings_set(mods, "discord", "1")
                sys.stdout.write("discord is on\n")
            else:
                settings_set(mods, "discord", "0")
                sys.stdout.write("discord is off\n")
        elif choice == "2":
            settings_set(mods, "discord_image",
                         ask("Picture name", read_mods_value(mods, "discord_image")))
        elif choice == "3":
            if setting_flag(read_mods_value(mods, "discord_act_images")):
                settings_set(mods, "discord_act_images", "0")
            else:
                settings_set(mods, "discord_act_images", "1")
        elif choice == "4":
            settings_set(mods, "discord_language",
                         ask("Language code (en, de, fr, es, it, pl, ru, ko, zh, zh-TW), or empty for English",
                             read_mods_value(mods, "discord_language")))
        elif choice == "5":
            settings_set(mods, "discord_app",
                         ask("Application id (a number)", read_mods_value(mods, "discord_app")))
        elif choice in ("6", "7", "8", "9", "10"):
            name, default, label = {
                "6": ("discord_private", False, "private presence"),
                "7": ("discord_hide_menus", False, "hide in menus"),
                "8": ("sheet_enabled", True, "board sheet"),
                "9": ("host_invites", True, "server invites"),
                "10": ("host_passcode", False, "send passcode"),
            }[choice]
            now = setting_flag(read_mods_value(mods, name), default)
            settings_set(mods, name, "0" if now else "1")
            sys.stdout.write("%s is %s\n" % (label, "off" if now else "on"))
        elif choice == "11":
            sys.stdout.write("\n")
            settings_list(mods)
        elif choice in ("0", ""):
            break
        else:
            sys.stdout.write("Not a number on the list.\n")

def ask(question, current):
    sys.stdout.write("%s [%s]: " % (question, current))
    sys.stdout.flush()
    answer = sys.stdin.readline()
    if answer == "":
        return current
    answer = answer.rstrip("\r\n")
    return answer if answer else current

def cmd_settings(args):
    tool = tool_name()
    args = list(args)
    data = ""
    if args and os.path.isdir(args[0]):
        data = args[0]
        args.pop(0)
    if not data:
        path, code = find_data([], show_also=True, emit=False)
        if code != 0 or not path:
            sys.stdout.write("No data folder. Give its path: %s /path/to/data list\n" % tool)
            return 2
        data = path
    mods = d3_data.mods_file(data)
    command = args[0] if args else "menu"
    if not os.path.isfile(mods):
        if command == "check":
            sys.stdout.write("No %s. The game uses its build defaults.\nsettings check: ok\n" % mods)
            return 0
        sys.stdout.write("No %s. Start the game with D3RPC once; it makes the file. Run the D3RPC installer first if it is not set up.\n" % mods)
        return 1

    usage = ("usage: %s [data folder] check | list | get <name> | set <name>=<value> | unset <name>"
             % tool)
    if command == "check":
        return settings_check(mods)
    if command == "list":
        settings_list(mods)
        return 0
    if command == "get":
        if len(args) < 2:
            sys.stdout.write(usage + "\n")
            return 2
        value = read_mods_value(mods, args[1])
        if args[1].lower() in SECRET_SETTINGS and value:
            value = "(set, hidden)"
        sys.stdout.write(value + "\n")
        return 0
    if command == "set":
        if len(args) < 2:
            sys.stdout.write(usage + "\n")
            return 2
        arg = args[1]
        if "=" in arg:
            name, value = arg.split("=", 1)
        else:
            name = value = arg
        return 0 if settings_set(mods, name, value) else 1
    if command == "unset":
        if len(args) < 2:
            sys.stdout.write(usage + "\n")
            return 2
        return 0 if settings_unset(mods, args[1]) else 1
    if command in ("menu", ""):
        settings_menu(mods)
        return 0
    sys.stdout.write(usage + "\n")
    return 2

def main():
    if len(sys.argv) < 2:
        sys.stdout.write("usage: d3rpc.py find-data|check|doctor|settings ...\n")
        return 2
    command = sys.argv[1]
    args = sys.argv[2:]
    if command == "find-data":
        _path, code = find_data(args)
        return code
    if command == "check":
        return cmd_check(args)
    if command == "doctor":
        return cmd_doctor(args)
    if command == "settings":
        return cmd_settings(args)
    sys.stdout.write("usage: d3rpc.py find-data|check|doctor|settings ...\n")
    return 2

if __name__ == "__main__":
    sys.exit(main())
