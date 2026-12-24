#!/usr/bin/env python3
"""Build PATCHES.json for a D3RPC drop from its added files and blocks/ folders."""
import argparse
import hashlib
import pathlib
import json

import network_manifest

BASE_ANCHORS = [
    {
        "id": "menu-rows-end",
        "path": "src/recomp/src/mods/mod_rows.h",
        "target": "}  // namespace D3ModRows",
        "placement": "before",
        "context_before": [
            '    return strncmp(tRow.szName, "filter_", 7) != 0 || strcmp(tRow.szName, "filter_retro") == 0 || (nDrawn & 1);',
            "}",
            "",
        ],
        "context_after": [],
    },
    {
        "id": "options-page-entry",
        "path": "src/recomp/src/mods/options_page.inc",
        "target": '    D3_MOD_PAGE("Mods: Loot Filter", kD3ModLootRows, -1, -1),  // PAGE_LOOT: issue 404, src/mods/salvage.cpp',
        "placement": "after",
        "context_before": ['    D3_MOD_PAGE("Mods: Scripts", kD3ModScriptsRows, -1, -1),  // issue 73, src/mods/scripts.cpp'],
        "context_after": [],
    },
    {
        "id": "options-page-id",
        "path": "src/recomp/src/mods/options_page.inc",
        "target": "const int32 cnModPages = (int32)(sizeof(sgarModPages) / sizeof(sgarModPages[0]));",
        "placement": "after",
        "context_before": ["#undef D3_MOD_PAGE"],
        "context_after": [""],
    },
    {
        "id": "options-page-restart",
        "path": "src/recomp/src/mods/options_page.inc",
        "target": ["void sAddRestart(SelectionArray & tList, int32 nPage)", "{"],
        "placement": "after",
        "context_before": [""],
        "context_after": [
            "    if ((nPage == PAGE_HUD || nPage == PAGE_BUFF_COUNTDOWN || nPage == PAGE_STATUS || nPage == PAGE_ITEM_LABELS || nPage == PAGE_ITEM_FILTER || nPage == PAGE_MAP_OVERLAY ||"
        ],
    },
    {
        "id": "options-page-tooltip",
        "path": "src/recomp/src/mods/options_page.inc",
        "target": "    if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)",
        "placement": "before",
        "context_before": ["        return sText;", "    }"],
        "context_after": [],
    },
    {
        "id": "presence-cmake-end",
        "path": "src/recomp/cmake/DecompSources.cmake",
        "target": 'list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/presence.cpp")',
        "placement": "after",
        "context_before": [],
        "context_after": [],
    },
    {
        "id": "presence-start",
        "path": "src/recomp/src/mods/presence.cpp",
        "target": "// Discord presence (setting discord; src/host/discord.cpp talks to Discord): what the player is",
        "placement": "before",
        "context_before": [],
        "context_after": [
            "// doing, as their Discord profile shows it. In a game: the hero's level and class, Paragon",
            "// level, and how many players are in the game. Otherwise: in the menus.",
        ],
    },
    {
        "id": "presence-end",
        "path": "src/recomp/src/mods/presence.cpp",
        "target": [
            "    const int nPlayers = PlayerGetNumPlayers();",
            "    d3_presence(szDetails, nPlayers > 1 ? \"In a party\" : \"Playing solo\", nPlayers > 1 ? nPlayers : 0, MAX_PLAYERS);",
            "}",
        ],
        "placement": "after",
        "context_before": [],
        "context_after": [],
    },
    {
        "id": "discord-start",
        "path": "src/recomp/src/host/discord.cpp",
        "target": "// Discord presence: what the player is doing, on their Discord profile (setting discord, on by",
        "placement": "before",
        "context_before": [],
        "context_after": ["// default; src/mods/presence.cpp works out the text). Only with Discord's desktop program"],
    },
    {
        "id": "discord-end",
        "path": "src/recomp/src/host/discord.cpp",
        "target": ["#endif", "}"],
        "placement": "after",
        "context_before": ["        g_wake.notify_all();", "    }"],
        "context_after": [],
    },
    {
        "id": "mod-settings-start",
        "path": "src/recomp/src/host/mod_settings.cpp",
        "target": "// The mods' settings (src/compat/d3_mod_settings.h): <save>/mods.txt over the build's values.",
        "placement": "before",
        "context_before": [],
        "context_after": ["//"],
    },
    {
        "id": "mod-settings-end",
        "path": "src/recomp/src/host/mod_settings.cpp",
        "target": [
            'extern "C" int d3_mods_reverted(void)',
            "{",
            "    return g_reverted.load();",
            "}",
        ],
        "placement": "after",
        "context_before": ["}", ""],
        "context_after": [],
    },
    {
        "id": "options-page-version",
        "path": "src/recomp/src/mods/options_page.inc",
        "target": ["void sAddRows(SelectionArray & tList, int32 nPage)", "{"],
        "placement": "after",
        "context_before": ["// A page's rows, after what the list already has. Rows this renderer can't do are left out."],
        "context_after": ["    for (int32 i = 0; i < sgarModPages[nPage].nRows; i++)"],
    },
    {
        "id": "recomp-version-cmake",
        "path": "src/recomp/CMakeLists.txt",
        "target": '    target_compile_definitions(d3 PRIVATE D3_RECOMP_VERSION="${D3_RECOMP_VERSION}")',
        "placement": "after",
        "context_before": [],
        "context_after": [],
    },
]

BASE_BLOCKS = [
    ("host-session-cmake", "src/recomp/cmake/DecompSources.cmake", "presence-cmake-end"),
    ("menu-rows-include", "src/recomp/src/mods/mod_rows.h", "menu-rows-end"),
    ("page-entry", "src/recomp/src/mods/options_page.inc", "options-page-entry"),
    ("page-id", "src/recomp/src/mods/options_page.inc", "options-page-id"),
    ("restart-skip", "src/recomp/src/mods/options_page.inc", "options-page-restart"),
    ("tooltip", "src/recomp/src/mods/options_page.inc", "options-page-tooltip"),
    ("presence-disable", "src/recomp/src/mods/presence.cpp", "presence-start"),
    ("presence-d3rpc", "src/recomp/src/mods/presence.cpp", "presence-end"),
    ("discord-disable", "src/recomp/src/host/discord.cpp", "discord-start"),
    ("discord-d3rpc", "src/recomp/src/host/discord.cpp", "discord-end"),
    ("mod-settings-disable", "src/recomp/src/host/mod_settings.cpp", "mod-settings-start"),
    ("mod-settings-d3rpc", "src/recomp/src/host/mod_settings.cpp", "mod-settings-end"),
    ("d3rpc-version-row", "src/recomp/src/mods/options_page.inc", "options-page-version"),
    ("d3rpc-recomp-version-cmake", "src/recomp/CMakeLists.txt", "recomp-version-cmake"),
]

ANCHORS = BASE_ANCHORS + network_manifest.ANCHORS
BLOCKS = BASE_BLOCKS + network_manifest.BLOCKS

SETTINGS = [
    {"key": "discord", "value": "1", "file": "saves/mods.txt"},
    {"key": "discord_app", "value": "962491557716566056", "file": "saves/mods.txt"},
    {"key": "discord_image", "value": "game", "file": "saves/mods.txt"},
    {"key": "discord_act_images", "value": "0", "file": "saves/mods.txt"},
]


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def source_path(prefix, rel):
    prefix = prefix.strip("/")
    if prefix in ("", "."):
        return rel
    return prefix + "/" + rel


def relative_prefix(root, drop_root, name):
    root = pathlib.Path(root).resolve()
    drop_root = pathlib.Path(drop_root).resolve()
    try:
        rel = root.relative_to(drop_root).as_posix()
    except ValueError:
        raise SystemExit(f"{name} folder {root} must be under the manifest folder {drop_root}")
    return "" if rel == "." else rel


def manifest(files_root, blocks_root, release, source_prefix="files", blocks_prefix="blocks"):
    files_root = pathlib.Path(files_root)
    blocks_root = pathlib.Path(blocks_root)
    adds = []
    for path in sorted(p for p in files_root.rglob("*") if p.is_file()):
        rel = path.relative_to(files_root).as_posix()
        data = path.read_bytes()
        if b"\0" not in data:
            data = data.replace(b"\r\n", b"\n")
        adds.append({
            "path": "src/recomp/" + rel,
            "source": source_path(source_prefix, rel),
            "sha256": sha256(data),
        })
    blocks = []
    for bid, target, anchor in BLOCKS:
        source_rel = source_path(blocks_prefix, "%s.txt" % bid)
        source = blocks_root / ("%s.txt" % bid)
        if not source.is_file():
            raise SystemExit("missing block source: %s" % source)
        raw = source.read_bytes()
        if b"\0" in raw:
            raise SystemExit("block source must be text: %s" % source)
        data = raw.replace(b"\r\n", b"\n")
        marker_begin = None
        marker_end = None
        for line in data.decode("utf-8").splitlines():
            if line.endswith("D3RPC-BEGIN:" + bid):
                marker_begin = line
            elif line.endswith("D3RPC-END:" + bid):
                marker_end = line
        if not marker_begin or not marker_end:
            raise SystemExit("block source has no markers for %s: %s" % (bid, source))
        blocks.append({
            "id": bid,
            "path": target,
            "begin": marker_begin,
            "end": marker_end,
            "source": source_rel,
            "sha256": sha256(data),
            "anchor": anchor,
        })
    return {
        "format": 1,
        "release": release,
        "parts": {
            "add-only": [item["path"] for item in adds],
            "glue": [item["id"] for item in blocks],
        },
        "add": adds,
        "block": blocks,
        "anchor": ANCHORS,
        "setting": SETTINGS,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--files", required=True)
    ap.add_argument("--blocks", required=True)
    ap.add_argument("--release", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--source-prefix", default=None,
                    help="folder under --out's folder for added files (default: relative path to --files)")
    ap.add_argument("--blocks-prefix", default=None,
                    help="folder under --out's folder for blocks (default: relative path to --blocks)")
    args = ap.parse_args()
    drop_root = pathlib.Path(args.out).resolve().parent
    files_prefix = args.source_prefix
    if files_prefix is None:
        files_prefix = relative_prefix(args.files, drop_root, "--files")
    blocks_prefix = args.blocks_prefix
    if blocks_prefix is None:
        blocks_prefix = relative_prefix(args.blocks, drop_root, "--blocks")
    data = manifest(args.files, args.blocks, args.release.strip(), files_prefix, blocks_prefix)
    pathlib.Path(args.out).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
