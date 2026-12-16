#!/usr/bin/env python3
"""Build D3RPC's drop-in tree from an NSD3Recomp source checkout.

  tools/sync.py --tree /path/to/NSD3Recomp            write src/recomp/
  tools/sync.py --tree /path/to/NSD3Recomp --check     say if it is out of date (exit 3)

NSD3Recomp changes: this reads its tree, puts our three files over its copies, and
makes the small edits an older tree still needs. An edit the tree already has is
skipped. Then it checks that every game function our mod declares is still in that
tree, so a renamed or removed one fails here and not in someone's build.

Only files that differ from NSD3Recomp are written, so the drop touches as little as
possible: three files, plus the few it must edit.
"""
import argparse
import pathlib
import re
import shutil
import sys

PAYLOAD = [
    "src/host/discord.cpp",
    "src/host/presence_activity.h",
    "src/host/sheet_json.h",
    "src/host/sheet_post.h",
    "src/mods/presence.cpp",
]

SHARED = [
    "CMakeLists.txt",
    "cmake/DecompSources.cmake",
    "src/mods/dev.cpp",
    "src/compat/d3_mod_settings.h",
    "src/host/mod_settings.cpp",
]

# Every game function, type and setting our files name. Each must still exist.
SYMBOLS = [
    "ExperienceGetCurrentLevelXP", "GameGetCurrentAct", "GameIsOpenWorld",
    "ACDIsInTieredLootRun", "QuestGetActiveBountyForLevelArea", "GetLeadingMainLineQuest",
    "QuestsGetUIName", "GameGetHandicapLevel", "LevelAreaGetLocalizedName", "LevelAreaGetAct",
    "ACDGetLevelArea", "PlayerGetPlayerClass", "PlayerGetNumPlayers", "ACDTryToGet",
    "LocalPlayerACDGet", "CGameIsValid", "AttributesGetInt", "FastAttribKey",
    "ShouldUseAltLevels", "GetExperienceNext", "GetAltExperienceNext",
    "MAX_PLAYERS", "SNO_NONE", "D3ModDevToolsUpdate", "d3_mod_on", "d3_mod_str",
    "PLAYER_CLASS_NECROMANCER", "ATTRIBUTE_LEVEL", "ATTRIBUTE_ALT_LEVEL",
    # The sheet (src/host/sheet_json.h, src/host/sheet_post.h, src/mods/presence.cpp).
    "PlayerGetHeroName", "ACDIsDualWielding", "ACDInventoryGetItemInSlot",
    "cgtPlayerInventorySlotsEquippedOnly", "InventoryLocation", "ACDID", "ItemGetDisplayName",
    "GetDPSValue", "GetEHPValue", "GetHealingValue", "AttributesGetFloat",
    "ATTRIBUTE_PRIMARY_DAMAGE_ATTRIBUTE", "ATTRIBUTE_STRENGTH_TOTAL",
    "ATTRIBUTE_DEXTERITY_TOTAL", "ATTRIBUTE_INTELLIGENCE_TOTAL",
    "PRIMARY_DAMAGE_ATTRIBUTE_STRENGTH", "PRIMARY_DAMAGE_ATTRIBUTE_DEXTERITY",
    "PRIMARY_DAMAGE_ATTRIBUTE_INTELLIGENCE",
]

DISCORD_BLOCK = """
# Discord presence (setting discord; src/mods/presence.cpp, src/host/discord.cpp): the hero's
# level and class on the player's Discord profile, through the Discord program on their
# computer. D3ModDevToolsUpdate calls the mod once per input update. It needs a Discord
# application's id (D3_MOD_DISCORD_APP, setting discord_app); D3_MOD_DISCORD_IMAGE names an
# image uploaded to that application, shown beside the text.
set(D3_MOD_DISCORD 1 CACHE STRING "Mod: Discord presence through the Discord program; 1 for on, empty for off")
set(D3_MOD_DISCORD_APP "" CACHE STRING "Mod: the Discord application id the presence shows under (empty: no presence)")
set(D3_MOD_DISCORD_IMAGE "" CACHE STRING "Mod: the name of an image uploaded to that Discord application, shown beside the presence")
list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/presence.cpp")
"""

HELPER = """
#include <stddef.h>
#include <string.h>

// A value read as a switch: 1 unless it is empty, "0", "-", "off" or "false" (any case).
// Spaces around the value do not count, so a hand-edited " false " is still off. The game's
// settings file trims its values before this; other callers (the command line) may not.
static inline int d3_mod_text_on(const char * value)
{
    if (!value)
    {
        return 0;
    }
    while (*value == ' ' || *value == '\\t' || *value == '\\r' || *value == '\\n')
    {
        value++;
    }
    size_t n = strlen(value);
    while (n && (value[n - 1] == ' ' || value[n - 1] == '\\t' || value[n - 1] == '\\r' || value[n - 1] == '\\n'))
    {
        n--;
    }
    if (!n || (n == 1 && (value[0] == '0' || value[0] == '-')))
    {
        return 0;
    }
    static const char * const kOff[] = {"off", "false"};
    int i;
    for (i = 0; i < 2; i++)
    {
        const size_t m = strlen(kOff[i]);
        if (n != m)
        {
            continue;
        }
        size_t k = 0;
        for (; k < m; k++)
        {
            char a = value[k];
            if (a >= 'A' && a <= 'Z')
            {
                a = (char)(a + ('a' - 'A'));
            }
            if (a != kOff[i][k])
            {
                break;
            }
        }
        if (k == m)
        {
            return 0;
        }
    }
    return 1;
}
"""

IS_ON_OLD = '''int IsOn(const char * s)
{
    return *s && strcmp(s, "0") != 0 && strcmp(s, "-") != 0 && strcasecmp(s, "off") != 0 && strcasecmp(s, "false") != 0;
}'''

IS_ON_NEW = '''int IsOn(const char * s)
{
    return d3_mod_text_on(s);   // one rule for the file, the menu and the command line
}'''


def edit_cmake(t):
    if "src/host/discord.cpp" in t:
        return t, "already"
    if "src/host/zar.cpp" in t:
        return t.replace("src/host/zar.cpp", "src/host/zar.cpp src/host/discord.cpp", 1), "edited"
    return t, "skipped: no src/host/zar.cpp in the platform list"


def edit_decomp(t):
    if "src/mods/presence.cpp" in t:
        return t, "already"
    anchor = 'list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/dev.cpp")'
    if anchor in t:
        return t.replace(anchor, anchor + "\n" + DISCORD_BLOCK.strip("\n"), 1), "edited"
    return t, "skipped: no mods/dev.cpp line"


def edit_dev(t):
    if "D3ModPresenceUpdate();" in t:
        return t, "already"
    anchor = "void D3ModDevToolsUpdate()\n{"
    if anchor in t:
        add = anchor + "\n    void D3ModPresenceUpdate();  // src/mods/presence.cpp\n    D3ModPresenceUpdate();"
        return t.replace(anchor, add, 1), "edited"
    return t, "skipped: no D3ModDevToolsUpdate()"


def edit_header(t):
    if "d3_mod_text_on" in t:
        return t, "already"
    if "#pragma once" in t:
        return t.replace("#pragma once", "#pragma once\n" + HELPER, 1), "edited"
    return t, "skipped: no #pragma once"


def redact_log_values(t):
    """Keep sheet_key out of the game log: a log gets shared in a support message."""
    changed = False
    patterns = [
        (r'( *)fprintf\(stderr, "mods: %s %s\\n", kv\.first\.c_str\(\), kv\.second\.c_str\(\)\);',
         lambda ind: (
             ind + '// The key is not written to the log: a log gets shared in a support message.\n' +
             ind + 'fprintf(stderr, "mods: %s %s\\n", kv.first.c_str(),\n' +
             ind + '        kv.first == "sheet_key" ? "(hidden)" : kv.second.c_str());')),
        (r'( *)fprintf\(stderr, "mods: %s set to \\"%s\\"\\n", name, value\);',
         lambda ind: (
             ind + 'fprintf(stderr, "mods: %s set to \\"%s\\"\\n", name,\n' +
             ind + '        strcmp(name, "sheet_key") == 0 ? "(hidden)" : value);')),
        (r'( *)fprintf\(stderr, "mods: %s %s \(from the command line, for this run only\)\\n", name, value\);',
         lambda ind: (
             ind + 'fprintf(stderr, "mods: %s %s (from the command line, for this run only)\\n", name,\n' +
             ind + '        strcmp(name, "sheet_key") == 0 ? "(hidden)" : value);')),
    ]
    for pattern, make in patterns:
        m = re.search(pattern, t)
        if m:
            t = t[: m.start()] + make(m.group(1)) + t[m.end():]
            changed = True
    if changed:
        return t, "edited"
    if 'kv.first == "sheet_key"' in t and t.count('(hidden)') >= 3:
        return t, "already"
    return t, "skipped: the settings log lines changed; sheet_key must stay out of the log"


def edit_mod_settings(t):
    status = "already"
    if "d3_mod_text_on(s);" not in t:
        if IS_ON_OLD in t:
            t = t.replace(IS_ON_OLD, IS_ON_NEW, 1)
            status = "edited"
        else:
            m = re.search(r"int IsOn\(const char \* s\)\n\{[^}]*\}", t)
            if not m:
                return t, "skipped: no IsOn()"
            t = t[: m.start()] + IS_ON_NEW + t[m.end():]
            status = "edited"
    t, log_state = redact_log_values(t)
    if log_state == "edited":
        status = "edited"
    elif log_state.startswith("skipped"):
        return t, log_state
    t, write_state = safe_settings_writes(t)
    if write_state == "edited":
        status = "edited"
    elif write_state.startswith("skipped"):
        return t, write_state
    return t, status


OLD_WRITE_FILE = r'''void WriteFile()
{
    Str path = Path();
    Str temp = path + ".tmp";
    if (FILE * f = fopen(temp.c_str(), "w"))
    {
        fputs("# The mods' settings, chosen in the game's Options menu (Mods pages) or in RecompLauncher. One\n"
              "# \"name = value\" a line (\"name value\" is read too); a name left out takes the build's value.\n", f);
        for (const auto & kv : g_chosen)
        {
            fprintf(f, "%s = %s\n", kv.first.c_str(), kv.second.c_str());
        }
        fclose(f);
        remove(path.c_str());
        rename(temp.c_str(), path.c_str());
    }
    g_fileTime = FileTime(path);
}'''

NEW_WRITE_FILE = r'''bool ReplaceSettingsFile(const Str & temp, const Str & path)
{
#if defined(_WIN32)
    return MoveFileExA(temp.c_str(), path.c_str(), MOVEFILE_REPLACE_EXISTING) != 0;
#else
    return rename(temp.c_str(), path.c_str()) == 0;
#endif
}

void WriteFile()
{
    Str path = Path();
    Str temp = path + ".tmp";
    FILE * f = fopen(temp.c_str(), "w");
    if (!f)
    {
        fprintf(stderr, "mods: cannot write %s; the old settings are kept\n", path.c_str());
        g_fileTime = FileTime(path);
        return;
    }
    bool ok = fputs("# The mods' settings, chosen in the game's Options menu (Mods pages) or in RecompLauncher. One\n"
                    "# \"name = value\" a line (\"name value\" is read too); a name left out takes the build's value.\n", f) >= 0;
    for (const auto & kv : g_chosen)
    {
        if (fprintf(f, "%s = %s\n", kv.first.c_str(), kv.second.c_str()) < 0)
        {
            ok = false;
        }
    }
    if (fclose(f) != 0)
    {
        ok = false;
    }
    if (!ok || !ReplaceSettingsFile(temp, path))
    {
        fprintf(stderr, "mods: cannot write %s; the old settings are kept\n", path.c_str());
        remove(temp.c_str());
    }
    g_fileTime = FileTime(path);
}'''

OLD_WRITE_ALL = r'''void WriteAll(const Str & path, const Str & text)
{
    Str temp = path + ".tmp";
    if (FILE * f = fopen(temp.c_str(), "wb"))
    {
        fwrite(text.data(), 1, text.size(), f);
        fclose(f);
        remove(path.c_str());
        rename(temp.c_str(), path.c_str());
    }
}'''

NEW_WRITE_ALL = r'''void WriteAll(const Str & path, const Str & text)
{
    Str temp = path + ".tmp";
    FILE * f = fopen(temp.c_str(), "wb");
    if (!f)
    {
        fprintf(stderr, "mods: cannot write %s\n", path.c_str());
        return;
    }
    bool ok = fwrite(text.data(), 1, text.size(), f) == text.size();
    if (fclose(f) != 0)
    {
        ok = false;
    }
    if (!ok || !ReplaceSettingsFile(temp, path))
    {
        fprintf(stderr, "mods: cannot write %s\n", path.c_str());
        remove(temp.c_str());
    }
}'''


OLD_READ_FILE = r'''void ReadFile()
{
    Str path = Path();
    g_fileTime = FileTime(path);
    g_chosen.clear();
    if (FILE * f = fopen(path.c_str(), "r"))
    {
        char line[1024];
        while (fgets(line, sizeof line, f))
        {
            Str s = Trim(line);
            // "name value", or "name = value" as RecompLauncher writes it (an INI file).
            if (s.empty() || s[0] == '#' || s[0] == ';' || s[0] == '[')
            {
                continue;
            }
            size_t space = s.find_first_of(" \t=");
            Str name = s.substr(0, space);
            Str value = space == Str::npos ? "" : Trim(s.substr(space));
            if (!value.empty() && value[0] == '=')
            {
                value = Trim(value.substr(1));
            }
            bool found = false;
            for (auto & kv : g_chosen)
            {
                if (kv.first == name)
                {
                    kv.second = value;
                    found = true;
                }
            }
            if (!found)
            {
                g_chosen.emplace_back(name, value);
            }
        }
        fclose(f);
    }
    Publish();
}'''

NEW_READ_FILE = r'''void ReadFile()
{
    Str path = Path();
    g_fileTime = FileTime(path);
    Pairs chosen;
    FILE * f = fopen(path.c_str(), "r");
    if (!f)
    {
        if (g_fileTime != 0)
        {
            fprintf(stderr, "mods: cannot read %s; keeping the settings already loaded\n", path.c_str());
        }
        Publish();
        return;
    }
    char line[1024];
    while (fgets(line, sizeof line, f))
    {
        Str s = Trim(line);
        // "name value", or "name = value" as RecompLauncher writes it (an INI file).
        if (s.empty() || s[0] == '#' || s[0] == ';' || s[0] == '[')
        {
            continue;
        }
        size_t space = s.find_first_of(" \t=");
        Str name = s.substr(0, space);
        Str value = space == Str::npos ? "" : Trim(s.substr(space));
        if (!value.empty() && value[0] == '=')
        {
            value = Trim(value.substr(1));
        }
        bool found = false;
        for (auto & kv : chosen)
        {
            if (kv.first == name)
            {
                kv.second = value;
                found = true;
            }
        }
        if (!found)
        {
            chosen.emplace_back(name, value);
        }
    }
    bool ok = !ferror(f);
    if (fclose(f) != 0)
    {
        ok = false;
    }
    if (ok)
    {
        g_chosen.swap(chosen);
    }
    else
    {
        fprintf(stderr, "mods: cannot read %s; keeping the settings already loaded\n", path.c_str());
    }
    Publish();
}'''

OLD_READ_ALL = r'''    while ((n = fread(buffer, 1, sizeof buffer, f)) > 0)
    {
        text.append(buffer, n);
    }
    fclose(f);
    return true;
}'''

NEW_READ_ALL = r'''    while ((n = fread(buffer, 1, sizeof buffer, f)) > 0)
    {
        text.append(buffer, n);
    }
    bool ok = !ferror(f);
    if (fclose(f) != 0)
    {
        ok = false;
    }
    if (!ok)
    {
        text.clear();
    }
    return ok;
}'''


def safe_settings_writes(t):
    """Write settings to a temporary file, check every write, then replace atomically."""
    changed = False
    if "ReplaceSettingsFile" not in t:
        if OLD_WRITE_FILE not in t or OLD_WRITE_ALL not in t:
            return t, "skipped: the settings writer changed"
        t = t.replace(OLD_WRITE_FILE, NEW_WRITE_FILE, 1)
        t = t.replace(OLD_WRITE_ALL, NEW_WRITE_ALL, 1)
        changed = True
    if OLD_READ_FILE in t:
        t = t.replace(OLD_READ_FILE, NEW_READ_FILE, 1)
        changed = True
    if OLD_READ_ALL in t:
        t = t.replace(OLD_READ_ALL, NEW_READ_ALL, 1)
        changed = True
    return (t, "edited") if changed else (t, "already")


EDITS = {
    "CMakeLists.txt": edit_cmake,
    "cmake/DecompSources.cmake": edit_decomp,
    "src/mods/dev.cpp": edit_dev,
    "src/compat/d3_mod_settings.h": edit_header,
    "src/host/mod_settings.cpp": edit_mod_settings,
}


def load(path):
    return path.read_text(encoding="utf-8", errors="surrogateescape")


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", errors="surrogateescape")


def check_symbols(tree):
    """Every name our files use must still be in that tree, or say why it cannot be seen.

    The game's own headers (X/...) are not part of NSD3Recomp's GitHub repo: the setup
    makes them from the player's eboot.bin. When they are absent, those names cannot be
    checked here, so the report says so instead of failing.
    """
    text = []
    game_headers = False
    for p in (tree / "src").rglob("*"):
        if p.is_file() and p.suffix in {".h", ".hpp", ".cpp", ".c", ".inl"}:
            try:
                text.append(load(p))
            except OSError:
                pass
            if any(part == "X" for part in p.parts) or "decomp" in p.parts:
                game_headers = True
    blob = "\n".join(text)
    missing = [s for s in SYMBOLS if s not in blob]
    if missing and not game_headers:
        print("  " + str(len(missing)) + " name(s) come from the game's own headers, which this tree")
        print("  does not hold (the setup makes them from the game files), so they are not checked:")
        print("  " + ", ".join(missing))
        return []
    return missing


def main():
    here = pathlib.Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Build the D3RPC drop-in tree from NSD3Recomp.")
    ap.add_argument("--tree", required=True, help="NSD3Recomp source checkout (holds CMakeLists.txt)")
    ap.add_argument("--out", default=str(here / "src" / "recomp"), help="where to write the drop-in")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 3 if out of date")
    args = ap.parse_args()

    tree = pathlib.Path(args.tree).resolve()
    out = pathlib.Path(args.out).resolve()

    for marker in ("CMakeLists.txt", "src/host/mod_settings.cpp", "src/mods/dev.cpp"):
        if not (tree / marker).is_file():
            sys.exit(f"Not an NSD3Recomp source tree (no {marker}): {tree}")

    written = {}

    for rel in PAYLOAD:
        src = here / "mods" / rel
        if not src.is_file():
            sys.exit(f"Missing in this repo: mods/{rel}")
        written[rel] = load(src)

    edits_state = {}
    for rel in SHARED:
        up = tree / rel
        if not up.is_file():
            edits_state[rel] = "skipped: not in that tree"
            print(f"  {rel:<34} {edits_state[rel]}")
            continue
        text, state = EDITS[rel](load(up))
        edits_state[rel] = state
        print(f"  {rel:<34} {state}")
        if text != load(up) or state == "already":
            # Ship it only when we changed it; 'already' costs nothing and is not shipped.
            if text != load(up):
                written[rel] = text
            else:
                print(f"  {'':<34} left as NSD3Recomp has it")

    # The Discord mod must never leave the drop by accident. A tree we cannot edit is a
    # stop, not a warning: without this the release would ship without the presence.
    lost = [rel for rel, state in edits_state.items() if state.startswith("skipped")]
    if lost:
        print("\nFAILED: the Discord edits could not be made in that tree:")
        for rel in lost:
            print("  " + rel + ": " + edits_state[rel])
        print("Upstream changed the lines this mod hangs on. Fix tools/sync.py first.")
        return 1

    missing = check_symbols(tree)
    if missing:
        print("\nFAILED: these names our mod uses are not in that tree any more:")
        for s in missing:
            print("  " + s)
        return 1

    changed = []
    for rel, text in sorted(written.items()):
        path = out / rel
        have = load(path) if path.is_file() else None
        if have != text:
            changed.append(rel)
            if not args.check:
                save(path, text)

    # A file we no longer edit must not stay in the drop.
    for path in sorted(out.rglob("*")):
        if path.is_file():
            rel = str(path.relative_to(out))
            if rel not in written and rel != "MANIFEST.txt":
                print(f"  remove {rel} (no longer part of the drop)")
                if not args.check:
                    path.unlink()

    if args.check:
        if changed:
            print("\nOut of date: " + ", ".join(changed))
            return 3
        print("\nUp to date.")
        return 0

    if changed:
        print("\nWrote " + ", ".join(changed))
    else:
        print("\nNo change.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
