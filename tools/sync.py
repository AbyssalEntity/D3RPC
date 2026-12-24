#!/usr/bin/env python3
import argparse
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import make_manifest
import overlay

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
    "GLOBALSNO_STRINGLIST_POWERS", "tConsoleCounters", "tActiveSkills",
    "snoTraits", "uSecondsPlayed", "eRuneType", "snoSkill", "szName",
    "RUNE_TYPE_COUNT",
    "ATTRIBUTE_ATTACKS_PER_SECOND_TOTAL",
    "ATTRIBUTE_POWER_COOLDOWN_REDUCTION_PERCENT_ALL_CAPPED",
    "ATTRIBUTE_SPLASH_DAMAGE_EFFECT_PERCENT", "ATTRIBUTE_HITPOINTS_MAX_TOTAL",
    "ATTRIBUTE_ARMOR_TOTAL", "ATTRIBUTE_RESISTANCE_TOTAL", "MakeAttribKey",
]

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

def redact_log_values(t):
    changed = False
    patterns = [
        (r'( *)fprintf\(stderr, "mods: %s %s\\n", kv\.first\.c_str\(\), kv\.second\.c_str\(\)\);',
         lambda ind: (
             ind + 'fprintf(stderr, "mods: %s %s\\n", kv.first.c_str(),\n' +
             ind + '        (kv.first == "sheet_key" || kv.first == "host_key") ? "(hidden)" : kv.second.c_str());')),
        (r'( *)fprintf\(stderr, "mods: %s set to \\"%s\\"\\n", name, value\);',
         lambda ind: (
             ind + 'fprintf(stderr, "mods: %s set to \\"%s\\"\\n", name,\n' +
             ind + '        (strcmp(name, "sheet_key") == 0 || strcmp(name, "host_key") == 0) ? "(hidden)" : value);')),
        (r'( *)fprintf\(stderr, "mods: %s %s \(from the command line, for this run only\)\\n", name, value\);',
         lambda ind: (
             ind + 'fprintf(stderr, "mods: %s %s (from the command line, for this run only)\\n", name,\n' +
             ind + '        (strcmp(name, "sheet_key") == 0 || strcmp(name, "host_key") == 0) ? "(hidden)" : value);')),
    ]
    for pattern, make in patterns:
        m = re.search(pattern, t)
        if m:
            t = t[: m.start()] + make(m.group(1)) + t[m.end():]
            changed = True
    if changed:
        return t, "edited"
    if 'kv.first == "sheet_key"' in t and 'kv.first == "host_key"' in t and t.count('(hidden)') >= 3:
        return t, "already"
    return t, "skipped: the settings log lines changed; sheet_key and host_key must stay out of the log"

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
    if '#include "d3rpc_settings.h"' not in t:
        marker = '#include "../compat/d3_mod_settings.h"\n'
        if marker not in t:
            return t, "skipped: the compat settings include changed"
        t = t.replace(marker, marker + '#include "d3rpc_settings.h"\n', 1)
        status = "edited"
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
    if "ReplaceSettingsFile" not in t and "d3_replace_file(" not in t:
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

GENERATED_SOURCE = "src/host/d3rpc_mod_settings.inc"
GENERATED_VERSION = "src/mods/d3rpc_version.h"

def version_header_text(version):
    return ('// Generated by tools/sync.py from VERSION. Do not edit.\n'
            '#pragma once\n'
            '#define D3RPC_VERSION "%s"\n' % version)

def added_sources():
    """Add-only files are every file under src/recomp; glue lives in blocks/."""
    root = HERE.parent / "src" / "recomp"
    if not root.is_dir():
        return []
    rels = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root).as_posix()
        if rel not in (GENERATED_SOURCE, GENERATED_VERSION):
            rels.append(rel)
    return rels

ADDED_SOURCES = added_sources()
ADD_ONLY_PATHS = set(ADDED_SOURCES) | {GENERATED_SOURCE, GENERATED_VERSION}
SHARED_ANCHORS = {a["path"][len("src/recomp/"):] for a in make_manifest.ANCHORS
                  if a["path"].startswith("src/recomp/")}
CONFLICT_TOKENS = [
    "d3_presence", "d3_sheet", "d3_sheet_enabled", "d3_discord_user_id", "d3_sheet_host",
    "D3PresenceActivity", "D3Sheet", "D3ModPresenceUpdate", "kD3RpcRows", "PAGE_D3RPC",
    "D3HostServerStart", "D3HostServerEdit", "D3HostServerStatus", "D3HostServerJoin", "D3HostServerInfo",
    "D3_MOD_HOST_SERVER", "d3portmap", "D3RpcVersionText",
]
CONFLICT_HEADERS = sorted({pathlib.PurePosixPath(rel).name for rel in ADD_ONLY_PATHS
                           if rel.endswith((".h", ".hpp"))})

def check_conflicts(tree):
    problems = []
    for rel in sorted(ADD_ONLY_PATHS):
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
        if rel in ADD_ONLY_PATHS or rel in {"src/host/discord.cpp", "src/mods/presence.cpp"}:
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
        rule = {
            "id": anchor["id"],
            "path": rel,
            "target": overlay.line_list(anchor.get("target"), "anchor target"),
            "placement": anchor.get("placement", "after"),
            "context_before": overlay.line_list(anchor.get("context_before"), "anchor context_before"),
            "context_after": overlay.line_list(anchor.get("context_after"), "anchor context_after"),
        }
        try:
            overlay.find_anchor(lines, rule)
        except overlay.Conflict as e:
            problems.append(str(e))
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

    version_text = (here / "VERSION").read_text(encoding="utf-8").strip()
    written = {}
    for rel in ADDED_SOURCES:
        src = here / "src" / "recomp" / rel
        if not src.is_file():
            sys.exit(f"Missing in this repo: src/recomp/{rel}")
        written[rel] = load(src)

    mod_text, state = edit_mod_settings(load(tree / "src/host/mod_settings.cpp"))
    if state.startswith("skipped"):
        print(f"  src/host/mod_settings.cpp          {state}")
        print("\nFAILED: the D3RPC settings overlay could not be made in that tree.")
        return 1
    print(f"  src/host/mod_settings.cpp          {state}")
    written[GENERATED_SOURCE] = mod_text
    written[GENERATED_VERSION] = version_header_text(version_text)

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

    version = version_text
    drop_root = manifest_path.parent
    try:
        source_prefix = out.relative_to(drop_root).as_posix()
        blocks_prefix = blocks.relative_to(drop_root).as_posix()
    except ValueError:
        sys.exit(f"The manifest drop folder {drop_root} must hold {out} and {blocks}")
    manifest = make_manifest.manifest(out, blocks, version,
                                      source_prefix=source_prefix,
                                      blocks_prefix=blocks_prefix)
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
