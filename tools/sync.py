#!/usr/bin/env python3
import argparse
import json
import pathlib
import re
import shutil
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import make_manifest

PAYLOAD = [
    "src/host/discord.cpp",
    "src/host/presence_activity.h",
    "src/host/sheet_json.h",
    "src/host/sheet_post.h",
    "src/mods/presence.cpp",
    "src/mods/d3rpc_options.h",
]

SHARED = [
    "CMakeLists.txt",
    "cmake/DecompSources.cmake",
    "src/mods/dev.cpp",
    "src/compat/d3_mod_settings.h",
    "src/host/mod_settings.cpp",
    "src/mods/mod_rows.h",
    "src/mods/options_page.inc",
]

SYMBOLS = [
    "ExperienceGetCurrentLevelXP", "GameGetCurrentAct", "GameIsOpenWorld",
    "ACDIsInTieredLootRun", "QuestGetActiveBountyForLevelArea", "GetLeadingMainLineQuest",
    "QuestsGetUIName", "GameGetHandicapLevel", "LevelAreaGetLocalizedName", "LevelAreaGetAct",
    "ACDGetLevelArea", "PlayerGetPlayerClass", "PlayerGetNumPlayers", "ACDTryToGet",
    "LocalPlayerACDGet", "CGameIsValid", "AttributesGetInt", "FastAttribKey",
    "ShouldUseAltLevels", "GetExperienceNext", "GetAltExperienceNext",
    "MAX_PLAYERS", "SNO_NONE", "D3ModDevToolsUpdate", "d3_mod_on", "d3_mod_str",
    "PLAYER_CLASS_NECROMANCER", "ATTRIBUTE_LEVEL", "ATTRIBUTE_ALT_LEVEL",
    "PlayerGetHeroName", "ACDIsDualWielding", "ACDInventoryGetItemInSlot",
    "cgtPlayerInventorySlotsEquippedOnly", "InventoryLocation", "ACDID", "ItemGetDisplayName",
    "GetDPSValue", "GetEHPValue", "GetHealingValue", "AttributesGetFloat",
    "ATTRIBUTE_PRIMARY_DAMAGE_ATTRIBUTE", "ATTRIBUTE_STRENGTH_TOTAL",
    "ATTRIBUTE_DEXTERITY_TOTAL", "ATTRIBUTE_INTELLIGENCE_TOTAL",
    "PRIMARY_DAMAGE_ATTRIBUTE_STRENGTH", "PRIMARY_DAMAGE_ATTRIBUTE_DEXTERITY",
    "PRIMARY_DAMAGE_ATTRIBUTE_INTELLIGENCE",
    "GameGetCurrentSeason", "GameIsSeasonal", "PlayerGetPlayedSeconds", "GetCurrencyAmount",
    "CURRENCY_GOLD", "CURRENCY_BLOODSHARDS",
    "ItemGetQualityLevel", "ItemGetAncientRank", "ANCIENT_RANK_PRIMAL_ANCIENT",
    "PowerGetNameLabel", "PowerGetRuneName", "PowerComputeCritChance",
    "PowerComputeCritDamageScalar", "StringListFetch", "GlobalSNOGet",
    "GLOBALSNO_STRINGLIST_POWERS", "PartyGetLocalMembers", "PartyMember",
    "tConsoleCounters", "tActiveSkills", "snoTraits", "uSecondsPlayed",
    "eRuneType", "snoSkill", "bIsLocal", "szName", "RUNE_TYPE_COUNT",
    "ATTRIBUTE_ATTACKS_PER_SECOND_TOTAL",
    "ATTRIBUTE_POWER_COOLDOWN_REDUCTION_PERCENT_ALL_CAPPED",
    "ATTRIBUTE_SPLASH_DAMAGE_EFFECT_PERCENT", "ATTRIBUTE_HITPOINTS_MAX_TOTAL",
    "ATTRIBUTE_ARMOR_TOTAL", "ATTRIBUTE_RESISTANCE_TOTAL", "MakeAttribKey",
]

DISCORD_BLOCK = """
set(D3_MOD_DISCORD 1 CACHE STRING "Mod: Discord presence through the Discord program; 1 for on, empty for off")
set(D3_MOD_DISCORD_APP "" CACHE STRING "Mod: the Discord application id the presence shows under (empty: no presence)")
set(D3_MOD_DISCORD_IMAGE "" CACHE STRING "Mod: the name of an image uploaded to that Discord application, shown beside the presence")
list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/presence.cpp")
"""

HELPER = """
#include <stddef.h>
#include <string.h>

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
    return d3_mod_text_on(s);
}'''

CODE_SUFFIXES = {".h", ".hpp", ".cpp", ".c", ".cc", ".inl", ".inc"}

def has_token(text, token):
    return re.search(r"(?<![A-Za-z0-9_])" + re.escape(token) + r"(?![A-Za-z0-9_])", text) is not None

def strip_cpp(text):
    out = []
    i = 0
    n = len(text)
    state = "code"
    while i < n:
        c = text[i]
        if state == "code":
            if c == "/" and i + 1 < n and text[i + 1] == "/":
                state = "line"
                out.append("  ")
                i += 2
                continue
            if c == "/" and i + 1 < n and text[i + 1] == "*":
                state = "block"
                out.append("  ")
                i += 2
                continue
            if c == '"':
                state = "string"
                out.append(" ")
                i += 1
                continue
            if c == "'":
                state = "char"
                out.append(" ")
                i += 1
                continue
            out.append(c)
            i += 1
            continue
        if state == "line":
            if c == "\n":
                state = "code"
                out.append("\n")
            else:
                out.append(" ")
            i += 1
            continue
        if state == "block":
            if c == "*" and i + 1 < n and text[i + 1] == "/":
                state = "code"
                out.append("  ")
                i += 2
                continue
            out.append("\n" if c == "\n" else " ")
            i += 1
            continue
        if state == "string":
            if c == "\\" and i + 1 < n:
                out.append("\n" if text[i + 1] == "\n" else "  ")
                i += 2
                continue
            if c == '"':
                state = "code"
                out.append(" ")
                i += 1
                continue
            out.append("\n" if c == "\n" else " ")
            i += 1
            continue
        if state == "char":
            if c == "\\" and i + 1 < n:
                out.append("\n" if text[i + 1] == "\n" else "  ")
                i += 2
                continue
            if c == "'":
                state = "code"
                out.append(" ")
                i += 1
                continue
            out.append("\n" if c == "\n" else " ")
            i += 1
            continue
    return "".join(out)

def strip_cmake(text):
    out = []
    i = 0
    n = len(text)
    in_quote = False
    while i < n:
        c = text[i]
        if in_quote:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_quote = False
            i += 1
            continue
        if c == '"':
            in_quote = True
            out.append(c)
            i += 1
            continue
        if c == "#":
            while i < n and text[i] != "\n":
                out.append(" ")
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)

def edit_cmake(t):
    code = strip_cmake(t)
    if has_token(code, "src/host/discord.cpp"):
        return t, "already"
    m = re.search(r"(?<![A-Za-z0-9_])src/host/zar\.cpp(?![A-Za-z0-9_])", code)
    if m:
        return t[: m.start()] + "src/host/zar.cpp src/host/discord.cpp" + t[m.end():], "edited"
    return t, "skipped: no src/host/zar.cpp in the platform list"

def edit_decomp(t):
    code = strip_cmake(t)
    if has_token(code, "src/mods/presence.cpp"):
        return t, "already"
    anchor = 'list(APPEND D3_DECOMP_SOURCES "${PROJECT_SOURCE_DIR}/src/mods/dev.cpp")'
    at = code.find(anchor)
    if at >= 0:
        return t[: at + len(anchor)] + "\n" + DISCORD_BLOCK.strip("\n") + t[at + len(anchor):], "edited"
    return t, "skipped: no mods/dev.cpp line"

def edit_dev(t):
    code = strip_cpp(t)
    call = r"(?<![A-Za-z0-9_])D3ModPresenceUpdate\s*\(\s*\)\s*;"
    if re.search(call, code):
        return t, "already"
    m = re.search(r"void\s+D3ModDevToolsUpdate\s*\(\s*\)\s*\{", code)
    if m:
        add = "\n    void D3ModPresenceUpdate();\n    D3ModPresenceUpdate();"
        return t[: m.end()] + add + t[m.end():], "edited"
    return t, "skipped: no D3ModDevToolsUpdate()"

def edit_header(t):
    if "d3_mod_text_on" in t:
        return t, "already"
    if "#pragma once" in t:
        return t.replace("#pragma once", "#pragma once\n" + HELPER, 1), "edited"
    return t, "skipped: no #pragma once"

def redact_log_values(t):
    changed = False
    patterns = [
        (r'( *)fprintf\(stderr, "mods: %s %s\\n", kv\.first\.c_str\(\), kv\.second\.c_str\(\)\);',
         lambda ind: (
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

D3RPC_ROWS_INCLUDE = '#include "d3rpc_options.h"'
D3RPC_PAGE_ENTRY = '    D3_MOD_PAGE("Mods: D3RPC", kD3RpcRows, -1, -1),  // PAGE_D3RPC'
D3RPC_PAGE_ID = 'const int32 PAGE_D3RPC = cnModPages - 1;  // D3RPC: its page is always added last'
D3RPC_RESTART_ANCHOR = "void sAddRestart(SelectionArray & tList, int32 nPage)\n{\n"
D3RPC_RESTART_LINE = "    if (nPage == PAGE_D3RPC) return;  // D3RPC: its rows need no restart\n"
D3RPC_DESC_ANCHOR = "    if ((int32)tSelection.m_eOptionID >= MOD_TAB && (int32)tSelection.m_eOptionID < MOD_TAB + cnModPages)\n"
D3RPC_DESC_BRANCH = '''    if ((int32)tSelection.m_eOptionID == MOD_TAB + PAGE_D3RPC && !d3_mods_reverted())
    {
        return CRefString("Discord presence: what your friends see on your Discord profile.");
    }
'''

def edit_mod_rows(t):
    if re.search(r'(?m)^\s*#\s*include\s*"d3rpc_options\.h"\s*$', t):
        return t, "already"
    marker = "}  // namespace D3ModRows"
    at = t.rfind(marker)
    if at < 0:
        return t, "skipped: no end of namespace D3ModRows"
    add = "// D3RPC: the rows of the in-game Mods > D3RPC page.\n" + D3RPC_ROWS_INCLUDE + "\n\n"
    return t[:at] + add + t[at:], "edited"

def edit_options_page(t):
    status = "already"
    if D3RPC_PAGE_ENTRY not in t:
        if "kD3RpcRows" in t or '"Mods: D3RPC"' in t:
            return t, "skipped: the Mods: D3RPC page names are already used"
        m = re.search(r"(?m)^const ModPage sgarModPages\[\] = \{\n", t)
        if not m:
            return t, "skipped: no sgarModPages array"
        end = t.find("\n};", m.end())
        if end < 0:
            return t, "skipped: no end of the sgarModPages array"
        t = t[:end] + "\n" + D3RPC_PAGE_ENTRY + t[end:]
        status = "edited"
    if D3RPC_PAGE_ID not in t:
        if has_token(strip_cpp(t), "PAGE_D3RPC"):
            return t, "skipped: PAGE_D3RPC is already used"
        anchor = "const int32 cnModPages = (int32)(sizeof(sgarModPages) / sizeof(sgarModPages[0]));"
        if anchor not in t:
            return t, "skipped: no cnModPages line"
        t = t.replace(anchor, anchor + "\n" + D3RPC_PAGE_ID, 1)
        status = "edited"
    if D3RPC_RESTART_LINE not in t:
        if D3RPC_RESTART_ANCHOR not in t:
            return t, "skipped: no sAddRestart()"
        t = t.replace(D3RPC_RESTART_ANCHOR, D3RPC_RESTART_ANCHOR + D3RPC_RESTART_LINE, 1)
        status = "edited"
    if D3RPC_DESC_BRANCH not in t:
        if D3RPC_DESC_ANCHOR not in t:
            return t, "skipped: no Mods page tooltip block"
        t = t.replace(D3RPC_DESC_ANCHOR, D3RPC_DESC_BRANCH + D3RPC_DESC_ANCHOR, 1)
        status = "edited"
    return t, status

EDITS = {
    "CMakeLists.txt": edit_cmake,
    "cmake/DecompSources.cmake": edit_decomp,
    "src/mods/dev.cpp": edit_dev,
    "src/compat/d3_mod_settings.h": edit_header,
    "src/host/mod_settings.cpp": edit_mod_settings,
    "src/mods/mod_rows.h": edit_mod_rows,
    "src/mods/options_page.inc": edit_options_page,
}

def load(path):
    return path.read_text(encoding="utf-8", errors="surrogateescape")

def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", errors="surrogateescape")

def check_symbols(tree, decomp=None):
    text = []
    game_headers = False
    for p in (tree / "src").rglob("*"):
        if p.is_file() and p.suffix in CODE_SUFFIXES:
            try:
                text.append(strip_cpp(load(p)))
            except OSError:
                pass
            if any(part == "X" for part in p.parts) or "decomp" in p.parts:
                game_headers = True
    blob = "\n".join(text)
    missing = [s for s in SYMBOLS if not has_token(blob, s)]
    if decomp is not None:
        decomp_path = pathlib.Path(decomp)
        if not (decomp_path / "src" / "X").is_dir():
            print("FAILED: the decomp source has no src/X: " + str(decomp_path))
            return None
        remaining = set(missing)
        for p in (decomp_path / "src" / "X").rglob("*"):
            if not remaining:
                break
            if not p.is_file() or p.suffix not in CODE_SUFFIXES:
                continue
            try:
                raw = load(p)
            except OSError:
                continue
            if not any(s in raw for s in remaining):
                continue
            code = strip_cpp(raw)
            remaining = {s for s in remaining if not has_token(code, s)}
        missing = [s for s in SYMBOLS if s in remaining]
        return missing
    if missing and not game_headers:
        print("  " + str(len(missing)) + " name(s) come from the game's own headers, which this tree")
        print("  does not hold (the setup makes them from the game files), so they are not checked:")
        print("  " + ", ".join(missing))
        return []
    return missing

OVERWRITTEN = set()
SHARED_ANCHORS = {"src/host/discord.cpp", "src/mods/presence.cpp", "src/host/mod_settings.cpp",
                  "src/compat/d3_mod_settings.h", "src/mods/mod_rows.h", "src/mods/options_page.inc"}
ADDED_HEADERS = {"src/host/presence_activity.h", "src/host/sheet_json.h", "src/host/sheet_post.h",
                 "src/mods/d3rpc_options.h", "src/host/d3rpc_discord.inc",
                 "src/host/d3rpc_mod_settings.inc", "src/mods/d3rpc_presence.inc"}
CONFLICT_TOKENS = [
    "d3_presence", "d3_sheet", "d3_sheet_enabled", "d3_discord_user_id", "d3_sheet_host",
    "D3PresenceActivity", "D3Sheet", "D3ModPresenceUpdate", "kD3RpcRows", "PAGE_D3RPC",
]
CONFLICT_HEADERS = ["presence_activity.h", "sheet_json.h", "sheet_post.h", "d3rpc_options.h"]

def check_conflicts(tree):
    problems = []
    for rel in sorted(ADDED_HEADERS):
        if (tree / rel).is_file():
            problems.append(rel + ": upstream now has this file; our drop would overwrite it")
    for rel in sorted(SHARED_ANCHORS):
        if (tree / rel).is_file():
            print(f"  {rel:<34} shared; D3RPC adds only marked blocks")
    src = tree / "src"
    if not src.is_dir():
        return problems
    for p in sorted(src.rglob("*")):
        if not p.is_file() or p.suffix not in CODE_SUFFIXES:
            continue
        rel = str(p.relative_to(tree))
        if rel in OVERWRITTEN or rel in ADDED_HEADERS or rel in {"src/host/discord.cpp", "src/mods/presence.cpp"}:
            continue
        try:
            raw = load(p)
        except OSError:
            continue
        if '"Mods: D3RPC"' in raw:
            problems.append(rel + ": already has the Mods: D3RPC page")
            continue
        for line in raw.splitlines():
            m = re.match(r'\s*#\s*include\s*[<"]([^>"]+)[>"]', line)
            if m and any(m.group(1).endswith(h) for h in CONFLICT_HEADERS):
                problems.append(rel + ": includes " + m.group(1) + " (D3RPC header collision)")
        if not any(tok in raw for tok in CONFLICT_TOKENS):
            continue
        code = strip_cpp(raw)
        allowed = {"D3ModPresenceUpdate"} if rel == "src/mods/dev.cpp" else set()
        for tok in CONFLICT_TOKENS:
            if tok in allowed:
                continue
            if has_token(code, tok):
                problems.append(rel + ": references " + tok + " (incompatible with D3RPC's Discord/sheet code)")
    return problems

OUTPUT_FROM_MODS = {
    "src/host/d3rpc_discord.inc": "src/host/discord.cpp",
    "src/host/presence_activity.h": "src/host/presence_activity.h",
    "src/host/sheet_json.h": "src/host/sheet_json.h",
    "src/host/sheet_post.h": "src/host/sheet_post.h",
    "src/mods/d3rpc_options.h": "src/mods/d3rpc_options.h",
    "src/mods/d3rpc_presence.inc": "src/mods/presence.cpp",
}


def check_anchors(tree):
    """Check every anchor in the overlay manifest against the upstream tree."""
    problems = []
    for anchor in make_manifest.ANCHORS:
        rel = anchor["path"]
        rel = rel[len("src/recomp/"):] if rel.startswith("src/recomp/") else rel
        path = tree / rel
        if not path.is_file():
            problems.append(f"{anchor['id']}: {rel} is missing upstream")
            continue
        lines = load(path).replace("\r\n", "\n").splitlines()
        target = anchor["target"] if isinstance(anchor["target"], list) else [anchor["target"]]
        before = anchor.get("context_before", [])
        after = anchor.get("context_after", [])
        hits = []
        n = len(target)
        for i in range(0, len(lines) - n + 1):
            if lines[i:i + n] != target:
                continue
            if before and (i < len(before) or lines[i - len(before):i] != before):
                continue
            if after and lines[i + n:i + n + len(after)] != after:
                continue
            hits.append(i)
        if len(hits) != 1:
            problems.append(f"{anchor['id']}: anchor in {rel} matched {len(hits)} places (need exactly 1)")
    return problems


def main():
    here = pathlib.Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description="Build the add-only D3RPC overlay sources from NSD3Recomp.")
    ap.add_argument("--tree", required=True, help="NSD3Recomp source checkout (holds CMakeLists.txt)")
    ap.add_argument("--decomp", help="game decomp source checkout (holds src/X) for symbol checks")
    ap.add_argument("--out", default=None, help="where to write the added source files (default: src/recomp)")
    ap.add_argument("--blocks", default=str(here / "blocks"), help="folder holding the marked block texts")
    ap.add_argument("--manifest", default=None, help="where to write PATCHES.json")
    ap.add_argument("--check", action="store_true", help="write nothing; exit 3 if out of date")
    args = ap.parse_args()

    tree = pathlib.Path(args.tree).resolve()
    out_given = args.out is not None
    out = pathlib.Path(args.out).resolve() if out_given else (here / "src" / "recomp")
    blocks = pathlib.Path(args.blocks).resolve()
    manifest_path = (pathlib.Path(args.manifest).resolve() if args.manifest
                     else (out.parent / "PATCHES.json" if out_given else here / "PATCHES.json"))

    for marker in ("CMakeLists.txt", "src/host/mod_settings.cpp", "src/mods/dev.cpp"):
        if not (tree / marker).is_file():
            sys.exit(f"Not an NSD3Recomp source tree (no {marker}): {tree}")

    written = {}
    for out_rel, mods_rel in OUTPUT_FROM_MODS.items():
        src = here / "mods" / mods_rel
        if not src.is_file():
            sys.exit(f"Missing in this repo: mods/{mods_rel}")
        written[out_rel] = load(src)

    mod_text, state = edit_mod_settings(load(tree / "src/host/mod_settings.cpp"))
    if state.startswith("skipped"):
        print(f"  src/host/mod_settings.cpp          {state}")
        print("\nFAILED: the D3RPC settings overlay could not be made in that tree.")
        return 1
    print(f"  src/host/mod_settings.cpp          {state}")
    written["src/host/d3rpc_mod_settings.inc"] = mod_text

    anchor_problems = check_anchors(tree)
    if anchor_problems:
        print("\nFAILED: upstream moved the lines the marked blocks hang on:")
        for item in anchor_problems:
            print("  " + item)
        print("Update blocks/ and tools/make_manifest.py first.")
        return 1

    conflicts = check_conflicts(tree)
    if conflicts:
        print("\nFAILED: upstream now conflicts with the D3RPC overlay:")
        for item in conflicts:
            print("  " + item)
        print("Upstream changed code our add-only overlay depends on. Fix the overlay first.")
        return 1

    missing = check_symbols(tree, args.decomp)
    if missing is None:
        return 1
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

    stale = []
    if out.is_dir():
        for path in sorted(out.rglob("*")):
            if path.is_file():
                rel = str(path.relative_to(out))
                if rel not in written:
                    stale.append(rel)
                    print(f"  remove {rel} (no longer part of the overlay)")
                    if not args.check:
                        path.unlink()

    version = (here / "VERSION").read_text(encoding="utf-8").strip()
    manifest = make_manifest.manifest(out, blocks, version)
    manifest_text = json.dumps(manifest, indent=2) + "\n"
    have = load(manifest_path) if manifest_path.is_file() else None
    if have != manifest_text:
        changed.append(str(manifest_path.relative_to(here)) if manifest_path.is_relative_to(here) else manifest_path.name)
        if not args.check:
            save(manifest_path, manifest_text)

    if args.check:
        if changed or stale:
            print("\nOut of date: " + ", ".join(changed or stale))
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
