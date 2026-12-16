#!/usr/bin/env python3
import argparse
import asyncio
import hashlib
import hmac
import json
import math
import os
import re
import sys
import tempfile
import time

import aiohttp
from aiohttp import web

STARTED = time.monotonic()

def _build_stamp():
    with open(os.path.abspath(__file__), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()[:12]

BUILD = _build_stamp()

API = "https://discord.com/api/v10"
GATEWAY = "wss://gateway.discord.gg/?v=10&encoding=json"
DEFAULT_APP = "962491557716566056"
INTENTS = (1 << 0) | (1 << 1) | (1 << 8)
MAX_CHARS = 1900
SHEET_LIFE = 300
SHEET_MAX = 16384
SHEET_SLOTS = 13
SHEET_PLAYERS = 2000
RANKS_MAX = 2000
RANKS_SEEN_STEP = 300
RANKS_FILE = "board_state.json"

KNOWN_LARGE = {"game", "act1", "act2", "act3", "act4", "act5"}
KNOWN_SMALL = "diff_"
PLAYER_COLOR = 0x2C3E50
CLASS_COLORS = {
    "Barbarian": 0xB03A2E, "Crusader": 0xD4AF37, "Demon Hunter": 0x7D3C98,
    "Monk": 0xE67E22, "Witch Doctor": 0x27AE60, "Wizard": 0x2980B9,
    "Necromancer": 0x16A085,
}
CLASS_KEYS = {
    "Barbarian": "barbarian", "Crusader": "crusader", "Demon Hunter": "demon_hunter",
    "Monk": "monk", "Witch Doctor": "witch_doctor", "Wizard": "wizard",
    "Necromancer": "necromancer",
}
CLASSES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "classes")

def _class_art_rev(classes_dir=CLASSES_DIR):
    names = sorted(name for name in os.listdir(classes_dir) if name.endswith(".png"))
    digest = hashlib.sha256()
    for name in names:
        digest.update(name.encode("utf-8") + b"\0")
        with open(os.path.join(classes_dir, name), "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                digest.update(chunk)
    return digest.hexdigest()[:8]

CLASS_ART_REV = _class_art_rev()

PRIVATE_O = {"type": 5, "name": "private", "description": "Show the answer only to you",
             "required": False}
PUBLIC_O = {"type": 5, "name": "public", "description": "Show the answer to everyone here",
            "required": False}
MEMBER_O = {"type": 6, "name": "member", "description": "The member to look at", "required": True}
CLASS_O = {"type": 3, "name": "class", "description": "Only this class", "required": False,
           "choices": [{"name": c, "value": c} for c in
                       ("Barbarian", "Crusader", "Demon Hunter", "Monk", "Witch Doctor", "Wizard",
                        "Necromancer", "Barb", "Crus", "DH", "WD", "Wiz", "Necro")]}
MODE_O = {"type": 3, "name": "mode", "description": "Only hardcore or softcore", "required": False,
          "choices": [{"name": m, "value": m} for m in ("hardcore", "softcore")]}
RANKS_O = {"type": 3, "name": "mode", "description": "Hardcore or softcore ranks", "required": False,
           "choices": [{"name": m, "value": m} for m in ("softcore", "hardcore")]}
PARAGON_O = {"type": 4, "name": "paragon", "description": "At or above this Paragon", "required": False,
             "min_value": 0, "max_value": 20000}
RIFT_O = {"type": 5, "name": "rift", "description": "Only members in a Greater Rift",
          "required": False}
SORT_O = {"type": 3, "name": "sort", "description": "How to sort", "required": False,
          "choices": [{"name": s, "value": s} for s in ("paragon", "level", "name")]}
HELP_O = {"type": 3, "name": "command", "description": "One command for a full page",
          "required": False, "choices": []}

ENV = {
    "DISCORD_TOKEN": "token",
    "BOARD_APP": "app",
    "BOARD_KEEPALIVE": "keepalive",
    "BOARD_RECONNECT": "reconnect",
    "PORT": "sheet_port",
    "BOARD_SHEET_KEY": "sheet_key",
    "BOARD_PUBLIC_URL": "public_url",
    "BOARD_STATE_FILE": "state_file",
}

def number(cfg, name, default, low):
    raw = setting(cfg, name, str(default))
    try:
        value = float(raw)
    except (TypeError, ValueError):
        print("board: %s = %r is not a number; using %g" % (name, raw, default), flush=True)
        return float(default)
    if not math.isfinite(value):
        print("board: %s = %r is not a finite number; using %g" % (name, raw, default), flush=True)
        return float(default)
    if value < low:
        print("board: %s = %g is too small; using %g" % (name, value, low), flush=True)
        return float(low)
    return value

def duration(seconds):
    seconds = int(seconds)
    if seconds >= 86400:
        return "%dd %dh" % (seconds // 86400, seconds % 86400 // 3600)
    if seconds >= 3600:
        return "%dh %dm" % (seconds // 3600, seconds % 3600 // 60)
    if seconds >= 60:
        return "%dm %ds" % (seconds // 60, seconds % 60)
    return "%ds" % seconds

def setting(cfg, name, default):
    value = (cfg.get(name) or "").strip()
    return value or default

def as_dict(value):
    return value if isinstance(value, dict) else {}

def as_list(value):
    return value if isinstance(value, list) else []

def read_config(path):
    cfg = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    line = line.split("#", 1)[0].strip()
                    if "=" in line:
                        name, value = line.split("=", 1)
                        cfg[name.strip()] = value.strip()
        except (OSError, UnicodeError) as error:
            print("board: cannot read %s (%s); using environment settings only" % (path, error),
                  flush=True)
    for env, name in ENV.items():
        value = os.environ.get(env, "").strip()
        if value:
            cfg[name] = value
    return cfg

def card_of(presence, app=DEFAULT_APP):
    activities = as_list(as_dict(presence).get("activities"))
    for activity in activities:
        if not isinstance(activity, dict):
            continue
        if app and str(activity.get("application_id") or "") == app:
            return activity
    for activity in activities:
        if not isinstance(activity, dict):
            continue
        if activity.get("application_id"):
            continue
        assets = as_dict(activity.get("assets"))
        large = str(assets.get("large_image") or "")
        small = str(assets.get("small_image") or "")
        if not (large in KNOWN_LARGE or large.isdigit() or small.startswith(KNOWN_SMALL)):
            continue
        if activity.get("details") or activity.get("state"):
            return activity
    return None

CLASS_NAMES = {
    "barb": "Barbarian", "barbarian": "Barbarian",
    "crus": "Crusader", "crusader": "Crusader",
    "dh": "Demon Hunter", "demon hunter": "Demon Hunter", "demonhunter": "Demon Hunter",
    "monk": "Monk",
    "wd": "Witch Doctor", "witch doctor": "Witch Doctor", "witchdoctor": "Witch Doctor",
    "wiz": "Wizard", "wizard": "Wizard",
    "necro": "Necromancer", "necromancer": "Necromancer",
}

def class_name(text):
    return CLASS_NAMES.get(" ".join((text or "").split()).lower(), "")

def number_after(text, word):
    low = (text or "").lower()
    at = low.find(word)
    if at < 0:
        return 0
    digits = ""
    for char in text[at + len(word):]:
        if char.isdigit():
            digits += char
        elif digits:
            break
        elif char in " -":
            continue
        else:
            break
    return int(digits) if digits else 0

def _card_text(card, key):
    value = as_dict(card).get(key)
    return value.strip() if isinstance(value, str) else ""

def facts_of(card):
    facts = {"class": "", "level": 0, "paragon": 0, "hardcore": False, "rift": 0}
    state = _card_text(card, "state")
    parts = [p.strip() for p in state.replace("·", "|").split("|")]
    for part in parts:
        found = class_name(part)
        if found:
            facts["class"] = found
            continue
        low = part.lower()
        if low.startswith("lvl"):
            facts["level"] = number_after(part, "lvl")
        elif "paragon" in low:
            facts["paragon"] = number_after(part, "paragon")
        elif low in ("hc", "hardcore"):
            facts["hardcore"] = True
    if not facts["class"]:
        for word in state.split():
            found = class_name(word)
            if found:
                facts["class"] = found
                break
    facts["rift"] = number_after(_card_text(card, "details"), "rift")
    return facts

def option(options, name, default=None):
    for held in options or []:
        if held.get("name") == name:
            return held.get("value")
    return default

def row_of(name, card):
    parts = [_card_text(card, "details"), _card_text(card, "state")]
    parts = [part for part in parts if part]
    return "**%s** — %s" % (name, " · ".join(parts)) if parts else "**%s**" % name

def cards_of(players, app=DEFAULT_APP):
    rows = []
    for _, (name, presence) in sorted(players.items(), key=lambda kv: kv[1][0].lower()):
        card = card_of(presence, app)
        if card is not None:
            rows.append((name, card))
    return rows

def board_text(players, app=DEFAULT_APP):
    rows = [row_of(name, card) for name, card in cards_of(players, app)]
    return panel(MARK["board"], "Diablo III — who is playing", rows,
                 note="%d playing" % len(rows))

def online_text(by_server, app=DEFAULT_APP):
    rows = []
    seen = set()
    for players in by_server.values():
        for user_id, (name, presence) in players.items():
            if user_id in seen:
                continue
            card = card_of(presence, app)
            if card is None:
                continue
            seen.add(user_id)
            rows.append(row_of(name, card))
    rows.sort(key=lambda text: text.lower())
    return panel(MARK["online"], "Diablo III — all servers", rows,
                 note="%d playing" % len(rows))

HELP = {
    "board": ("who is playing Diablo III in this server", [PRIVATE_O],
              "**/board** — one line for each member who plays Diablo III here: the area or the "
              "rift, the class and the level.\nDiscord shows this answer in "
              "the channel. Add `private: true` to keep it to yourself."),
    "online": ("who is playing in every server. Server names are never shown", [PRIVATE_O],
               "**/online** — the same lines, from every server the bot is in, with a member "
               "counted once. No server name is shown: a server may be private.\nAdd "
               "`private: true` to keep it to yourself."),
    "presence": ("what the bot sees for each member, for a missing card", [],
                 "**/presence** — what Discord sends the bot for each member here: the status, "
                 "the card it found with its two lines, or every activity it kept when there is "
                 "no card. It also shows whether a sheet is present, with its age and item "
                 "count. Always only to you. Use it when a card or sheet does not show."),
    "who": ("one member's card", [MEMBER_O, PUBLIC_O],
            "**/who member: @name** — one member's line only. It is quiet by default; add "
            "`public: true` to show it to the channel."),
    "player": ("one member's player information", [MEMBER_O, PUBLIC_O],
               "**/player member: @name** — that member's player information: where they are, "
               "hero, difficulty, mission, group, stats and gear when the mod sends them. "
               "Quiet by default."),
    "me": ("your own card, only to you", [],
           "**/me** — your own line, as other members see it. Always only to you. If it says "
           "you are not playing, Discord is not sharing your card here: see the note in /help."),
    "top": ("current players, filtered and sorted",
            [SORT_O, CLASS_O, MODE_O, PARAGON_O, RIFT_O, PUBLIC_O],
            "**/top** — the players here as a numbered list. Add any filter you want: `class` "
            "(full name or short), `mode` (hardcore or softcore), `paragon` (a minimum), "
            "`rift: true` (in a Greater Rift now), and `sort` (paragon by default, level or "
            "name). Quiet by default."),
    "ranks": ("saved hardcore and softcore ranks across servers", [RANKS_O, PUBLIC_O],
              "**/ranks mode: softcore** — the saved Paragon ranks from every server the bot "
              "is in. Pick `softcore` (the default) or `hardcore`. The bot keeps the name, "
              "class, level and Paragon of each card it has seen, so offline players stay. "
              "Quiet by default."),
    "ping": ("the bot's build, up time and Discord's answer time", [PUBLIC_O],
             "**/ping** — the bot's build stamp, the time it has been up and the time Discord "
             "takes to answer one small request. Quiet by default."),
    "invite": ("the link that adds the bot to another server", [],
               "**/invite** — the link that adds the bot to another server, with the right "
               "permissions. Only to you."),
    "help": ("this list, or one page for one command", [HELP_O, PRIVATE_O],
             "**/help** — this list. Pick a command in `command:` for its full page."),
}

MARK = {"board": "🎲", "online": "🌐", "presence": "🔍", "who": "👤", "player": "📋",
        "me": "🪪", "top": "🏆", "ranks": "🏅", "ping": "📡", "invite": "🔗", "help": "🧾"}
PAGE = "📖"

NAMES = list(HELP)
HELP_O["choices"] = [{"name": n, "value": n} for n in NAMES]
MENU = {name: HELP[name][0][0].upper() + HELP[name][0][1:] for name in NAMES}
COMMANDS = [{"name": name, "description": MENU[name], "type": 1, "options": HELP[name][1]}
            for name in NAMES]

def card_rows(players, app, keep=None):
    rows = []
    for name, card in cards_of(players, app):
        facts = facts_of(card)
        if keep is None or keep(facts):
            rows.append((name, card, facts))
    return rows

def panel(mark, title, rows, empty="nobody is playing right now.", note=""):
    head = "%s **%s**" % (mark, title)
    if not rows:
        return "%s\n\n%s %s" % (head, mark, empty)
    body = cut(["%s %s" % (mark, row) for row in rows])
    return "%s\n\n%s%s" % (head, body, "\n\n_%s_" % note if note else "")

def ranked(mark, rows, title, empty="nobody is playing right now."):
    return panel(mark, title, ["%d. %s" % (at + 1, row_of(name, card))
                               for at, (name, card, _) in enumerate(rows)], empty)

def top_text(players, sort="paragon", app=DEFAULT_APP, wanted_class="", hardcore=None,
             minimum=0, rift_only=False):
    wanted = class_name(wanted_class) or clean_text(wanted_class, 40)

    def keep(facts):
        if wanted and facts["class"] != wanted:
            return False
        if hardcore is not None and facts["hardcore"] != hardcore:
            return False
        if minimum and facts["paragon"] < minimum:
            return False
        if rift_only and facts["rift"] <= 0:
            return False
        return True

    rows = card_rows(players, app, keep)
    if sort == "level":
        rows.sort(key=lambda row: (-row[2]["level"], -row[2]["paragon"], row[0].lower()))
    elif sort != "name":
        rows.sort(key=lambda row: (-row[2]["paragon"], row[0].lower()))
    parts = []
    if rift_only:
        parts.append("Greater Rifts now")
    if wanted:
        parts.append(wanted)
    if hardcore is not None:
        parts.append("hardcore" if hardcore else "softcore")
    if minimum:
        parts.append("Paragon %d and above" % minimum)
    order = {"level": "by level", "name": "by name"}.get(sort, "by Paragon")
    if parts:
        title = "Diablo III — %s (%s)" % (" · ".join(parts), order)
    else:
        title = "Diablo III — %s" % (order if sort in ("level", "name") else "by Paragon")
    return ranked(MARK["top"], rows, title)

def member_card(players, members, guild_id, user_id, app=DEFAULT_APP):
    held = (players.get(guild_id) or {}).get(user_id)
    if held is not None:
        return held[0], card_of(held[1], app), True
    names = members.get(guild_id) or {}
    if user_id in names:
        return names[user_id], None, True
    return names.get(user_id) or "?", None, False

def who_text(players, members, guild_id, user_id, app=DEFAULT_APP, mark=MARK["who"]):
    name, card, here = member_card(players, members, guild_id, user_id, app)
    if card is not None:
        return "%s %s" % (mark, row_of(name, card))
    if here:
        return "%s **%s** — is here, but not playing Diablo III now." % (mark, name)
    if name == "?":
        return "%s That member — is not in this server." % mark
    return "%s **%s** — is not in this server." % (mark, name)

def clean_text(value, most=40):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:most]

def clean_opt_number(value, most=1 << 40):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not math.isfinite(value):
        return None
    try:
        number = int(value)
    except (ValueError, OverflowError):
        return None
    return number if 0 <= number <= most else None

def clean_number(value, most=1 << 40):
    return clean_opt_number(value, most) or 0

def short_number(value):
    if value >= 1000000000:
        return "%.2fB" % (value / 1e9)
    if value >= 1000000:
        return "%.2fM" % (value / 1e6)
    if value >= 10000:
        return "%.1fk" % (value / 1e3)
    if value >= 1000:
        return "%.2fk" % (value / 1e3)
    return str(value)

def clean_decimal(value, most=1000000000.0):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        value = float(value)
    except (OverflowError, ValueError):
        return None
    if not math.isfinite(value) or value < 0 or value > most:
        return None
    return round(value, 2)

def sheet_of(body):
    if not isinstance(body, dict):
        return None
    version = body.get("v")
    if isinstance(version, bool) or not isinstance(version, int) or version < 1:
        return None
    v2 = version >= 2
    user = str(body.get("user") or "")
    if not user.isdigit() or len(user) > 20:
        return None
    raw_items = body.get("items")
    if raw_items is None:
        raw_items = []
    if not isinstance(raw_items, list):
        return None
    items = []
    for held in raw_items[:SHEET_SLOTS]:
        if not isinstance(held, dict):
            continue
        name = clean_text(held.get("name"), 48)
        if not name:
            continue
        item = {"slot": clean_text(held.get("slot"), 12), "name": name}
        if v2:
            quality = clean_opt_number(held.get("quality"), 11)
            if quality:
                item["quality"] = quality
            if held.get("ancient") is True:
                item["ancient"] = True
            if held.get("primal") is True:
                item["primal"] = True
        items.append(item)
    sheet = {"user": user, "hero": clean_text(body.get("hero"), 30),
             "damage": clean_number(body.get("damage")),
             "toughness": clean_number(body.get("toughness")),
             "healing": clean_number(body.get("healing")),
             "mainstat": clean_number(body.get("mainstat")), "items": items}
    if not v2:
        return sheet
    sheet["v"] = 2
    cls = clean_text(body.get("class"), 24)
    if cls:
        sheet["class"] = class_name(cls) or cls
    for key, most in (("level", 100), ("paragon", 20000)):
        value = clean_opt_number(body.get(key), most)
        if value:
            sheet[key] = value
    if body.get("hardcore") is True:
        sheet["hardcore"] = True
    for key, most in (("season", 1000), ("played_seconds", 1 << 40)):
        value = clean_opt_number(body.get(key), most)
        if value:
            sheet[key] = value
    deaths = clean_opt_number(body.get("deaths"), 1 << 30)
    if deaths is not None:
        sheet["deaths"] = deaths
    currency_in = body.get("currency")
    if isinstance(currency_in, dict):
        currency = {}
        for key in ("gold", "blood_shards"):
            value = clean_opt_number(currency_in.get(key), 1 << 50)
            if value is not None:
                currency[key] = value
        if currency:
            sheet["currency"] = currency
    session_in = body.get("session")
    if isinstance(session_in, dict):
        session = {}
        for key in ("monsters", "elites"):
            value = clean_opt_number(session_in.get(key), 1 << 30)
            if value is not None:
                session[key] = value
        value = clean_opt_number(session_in.get("gold"), 1 << 50)
        if value is not None:
            session["gold"] = value
        if session:
            sheet["session"] = session
    stats_in = body.get("stats")
    if isinstance(stats_in, dict):
        stats = {}
        for key in ("attack_speed", "crit_chance", "crit_damage",
                    "cooldown_reduction", "area_damage"):
            value = clean_decimal(stats_in.get(key))
            if value is not None:
                stats[key] = value
        for key in ("life", "armor", "all_resist"):
            value = clean_opt_number(stats_in.get(key), 1 << 50)
            if value is not None:
                stats[key] = value
        if stats:
            sheet["stats"] = stats
    skills_in = body.get("skills")
    if isinstance(skills_in, dict):
        active = []
        raw_active = skills_in.get("active")
        if isinstance(raw_active, list):
            for held in raw_active[:6]:
                if not isinstance(held, dict):
                    continue
                name = clean_text(held.get("name"), 32)
                if not name:
                    continue
                rune = clean_text(held.get("rune"), 24)
                active.append({"name": name, "rune": rune} if rune else {"name": name})
        passive = []
        raw_passive = skills_in.get("passive")
        if isinstance(raw_passive, list):
            for held in raw_passive[:4]:
                name = clean_text(held, 32)
                if name:
                    passive.append(name)
        if active or passive:
            skills = {}
            if active:
                skills["active"] = active
            if passive:
                skills["passive"] = passive
            sheet["skills"] = skills
    return sheet

def keep_sheet(sheets, sheet, now=None):
    now = time.time() if now is None else now
    sheets[sheet["user"]] = (now, sheet)
    for user in [user for user, (at, _) in sheets.items() if now - at > SHEET_LIFE]:
        del sheets[user]
    if len(sheets) > SHEET_PLAYERS:
        for user in sorted(sheets, key=lambda user: sheets[user][0])[:len(sheets) - SHEET_PLAYERS]:
            del sheets[user]

def fresh_sheet(sheets, user_id, now=None):
    held = (sheets or {}).get(str(user_id))
    if held is None:
        return None
    at, sheet = held
    return sheet if (time.time() if now is None else now) - at <= SHEET_LIFE else None

def default_state_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), RANKS_FILE)

def trim_ranks(ranks, limit=RANKS_MAX):
    if len(ranks) <= limit:
        return False
    keep = sorted(ranks.items(), key=lambda kv: (-int(kv[1].get("last_seen") or 0), str(kv[0])))[:limit]
    ranks.clear()
    ranks.update(dict(keep))
    return True

def keep_bad_ranks(path):
    bad = path + ".bad"
    try:
        os.replace(path, bad)
        print("board: kept the unreadable ranks file as %s" % bad, flush=True)
    except OSError:
        pass

def load_ranks(path):
    if not path or not os.path.isfile(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            body = json.load(f)
    except (OSError, ValueError, TypeError) as error:
        print("board: cannot read the ranks file (%s); starting with no saved ranks" % error,
              flush=True)
        keep_bad_ranks(path)
        return {}
    if not isinstance(body, dict) or body.get("version") != 1 or not isinstance(body.get("players"), dict):
        print("board: the ranks file has an unknown shape; starting with no saved ranks", flush=True)
        keep_bad_ranks(path)
        return {}
    ranks = {}
    for entry_id, raw in body["players"].items():
        if not isinstance(entry_id, str) or not isinstance(raw, dict):
            continue
        key = None
        want_hardcore = None
        if ":" in entry_id:
            user_id, _, mode = entry_id.partition(":")
            if not user_id.isdigit() or len(user_id) > 20 or mode not in ("s", "h"):
                continue
            key = entry_id
            want_hardcore = mode == "h"
        else:
            if not entry_id.isdigit() or len(entry_id) > 20:
                continue
        if any(isinstance(raw.get(key_name), float) and not math.isfinite(raw.get(key_name))
               for key_name in ("level", "paragon", "last_seen")):
            continue
        name = clean_text(raw.get("name"), 40)
        cls = class_name(raw.get("class") if isinstance(raw.get("class"), str) else "")
        level = clean_number(raw.get("level"), 100)
        paragon = clean_number(raw.get("paragon"), 1000000)
        hardcore = raw.get("hardcore") is True
        if key is not None and hardcore != want_hardcore:
            continue
        last_seen = raw.get("last_seen")
        if isinstance(last_seen, bool) or not isinstance(last_seen, (int, float)) or last_seen < 0:
            last_seen = 0
        if not name or not (cls or level or paragon or hardcore):
            continue
        if key is None:
            key = "%s:%s" % (entry_id, "h" if hardcore else "s")
        ranks[key] = {"name": name, "class": cls, "level": level, "paragon": paragon,
                      "hardcore": hardcore, "last_seen": int(last_seen)}
    trim_ranks(ranks)
    return ranks

def save_ranks(ranks, path):
    if not path:
        return False
    data = {"version": 1, "players": {key: dict(rec) for key, rec in sorted(ranks.items())}}
    folder = os.path.dirname(os.path.abspath(path))
    try:
        if folder:
            os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".tmp.", dir=folder or ".")
    except OSError as error:
        print("board: cannot save the ranks file (%s)" % error, flush=True)
        return False
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        os.replace(tmp, path)
        return True
    except (OSError, TypeError, ValueError) as error:
        print("board: cannot save the ranks file (%s)" % error, flush=True)
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False

def update_ranks(ranks, user_id, name, card, now=None):
    user_id = str(user_id or "")
    if not user_id.isdigit() or len(user_id) > 20 or card is None:
        return False
    facts = facts_of(card)
    if not (facts["class"] or facts["level"] or facts["paragon"] or facts["hardcore"]):
        return False
    name = clean_text(name, 40)
    if not name:
        return False
    now = time.time() if now is None else float(now)
    rec = {"name": name, "class": facts["class"],
           "level": min(max(int(facts["level"]), 0), 100),
           "paragon": min(max(int(facts["paragon"]), 0), 1000000),
           "hardcore": bool(facts["hardcore"]), "last_seen": int(now)}
    key = "%s:%s" % (user_id, "h" if rec["hardcore"] else "s")
    old = ranks.get(key)
    changed = old is None or any(old.get(key_name) != rec[key_name]
                                 for key_name in ("name", "class", "level", "paragon", "hardcore"))
    if changed:
        ranks[key] = rec
        trim_ranks(ranks)
        return True
    if old.get("last_seen") == rec["last_seen"]:
        return False
    old_seen = int(old.get("last_seen") or 0)
    if old_seen and rec["last_seen"] - old_seen < RANKS_SEEN_STEP:
        return False
    old["last_seen"] = rec["last_seen"]
    return True

def sheet_status(sheets, user_id, now=None):
    held = (sheets or {}).get(str(user_id))
    if held is None:
        return "none"
    at, sheet = held
    age = max(0, int((time.time() if now is None else now) - at))
    items = len(sheet.get("items") or [])
    label = "%d item%s" % (items, "" if items == 1 else "s")
    if age > SHEET_LIFE:
        return "expired · %s · %s old" % (label, duration(age))
    return "%s · %s old" % (label, duration(age))

def ranks_text(ranks, hardcore=False):
    word = "hardcore" if hardcore else "softcore"
    title = "Diablo III — %s ranks" % word.capitalize()
    empty = "no %s players saved yet." % word
    rows = [rec for rec in (ranks or {}).values() if bool(rec.get("hardcore")) == hardcore]
    rows.sort(key=lambda rec: (-int(rec.get("paragon") or 0), -int(rec.get("level") or 0),
                               str(rec.get("name") or "").lower()))
    lines = ["%d. **%s** — %s · LVL %d · Paragon %d" % (
        at, rec.get("name") or "?", rec.get("class") or "?", int(rec.get("level") or 0),
        int(rec.get("paragon") or 0)) for at, rec in enumerate(rows, 1)]
    if not lines:
        return panel(MARK["ranks"], title, [], empty=empty)
    total = len(rows)

    def render(count, note):
        return panel(MARK["ranks"], title, lines[:count], empty=empty, note=note)

    def shown_count(text):
        mark = MARK["ranks"] + " "
        return sum(1 for line in text.splitlines()
                   if line.startswith(mark) and line.split()[1].rstrip(".").isdigit())

    count = total
    while count > 0:
        shown = shown_count(render(count, ""))
        note = ("top %d of %d players" % (shown, total) if shown < total
                else "%d player%s" % (total, "" if total == 1 else "s"))
        text = render(shown, note)
        if len(text) <= MAX_CHARS or shown <= 1:
            return text
        count = shown if shown < count else count - 1
    return render(0, "")

def _trim_decimal(value, places=2):
    text = ("%." + str(places) + "f") % float(value)
    text = text.rstrip("0").rstrip(".")
    return text or "0"

QUALITY_NAMES = {3: "Magic", 4: "Magic", 5: "Magic", 6: "Rare", 7: "Rare",
                 8: "Rare", 9: "Legendary", 10: "Special", 11: "Set"}

def sheet_gear_name(item):
    slot = item.get("slot") or "Item"
    if item.get("primal"):
        mark = "Primal"
    elif item.get("ancient"):
        mark = "Ancient"
    elif item.get("quality"):
        mark = QUALITY_NAMES.get(item["quality"], "")
    else:
        mark = ""
    return "%s · %s" % (slot, mark) if mark else slot

def sheet_hero_state(sheet):
    if not sheet or sheet.get("v") != 2:
        return ""
    parts = []
    if sheet.get("class"):
        parts.append(sheet["class"])
    if sheet.get("level"):
        parts.append("LVL %d" % sheet["level"])
    if sheet.get("paragon"):
        parts.append("Paragon %d" % sheet["paragon"])
    if sheet.get("hardcore"):
        parts.append("HC")
    return " · ".join(parts)

def sheet_stat_lines(sheet):
    stats = (sheet or {}).get("stats") or {}
    offence = []
    for key, label, suffix in (
            ("attack_speed", "Attack speed", ""), ("crit_chance", "Crit chance", "%"),
            ("crit_damage", "Crit damage", "%"),
            ("cooldown_reduction", "Cooldown", "%"),
            ("area_damage", "Area damage", "%")):
        if stats.get(key):
            offence.append("%s %s%s" % (label, _trim_decimal(stats[key]), suffix))
    defence = []
    for key, label in (("life", "Life"), ("armor", "Armor"), ("all_resist", "All resist")):
        if stats.get(key):
            defence.append("%s %s" % (label, short_number(int(stats[key]))))
    return " · ".join(offence), " · ".join(defence)

def sheet_skill_text(sheet):
    skills = (sheet or {}).get("skills") or {}
    lines = []
    active = []
    for entry in skills.get("active") or []:
        name = entry.get("name") or ""
        if not name:
            continue
        active.append("%s (%s)" % (name, entry["rune"]) if entry.get("rune") else name)
    if active:
        lines.append("Active: " + " · ".join(active))
    passive = [name for name in skills.get("passive") or [] if name]
    if passive:
        lines.append("Passive: " + " · ".join(passive))
    return "\n".join(lines)

def sheet_progress_text(sheet, hero_state=""):
    if not sheet or sheet.get("v") != 2:
        return ""
    parts = []
    if sheet.get("played_seconds"):
        parts.append("Played %s" % duration(sheet["played_seconds"]))
    if "deaths" in sheet:
        parts.append("Deaths %d" % sheet["deaths"])
    if sheet.get("season"):
        parts.append("Season %d" % sheet["season"])
    low = (hero_state or "").lower()
    if sheet.get("hardcore") and " hc" not in low and "hardcore" not in low:
        parts.append("Hardcore")
    currency = sheet.get("currency") or {}
    if "gold" in currency:
        parts.append("Gold %s" % short_number(currency["gold"]))
    if "blood_shards" in currency:
        parts.append("Blood shards %s" % short_number(currency["blood_shards"]))
    session = sheet.get("session") or {}
    bits = []
    if "monsters" in session:
        bits.append("%d monsters" % session["monsters"])
    if "elites" in session:
        bits.append("%d elites" % session["elites"])
    if "gold" in session:
        bits.append("%s gold" % short_number(session["gold"]))
    if bits:
        parts.append("Session: " + ", ".join(bits))
    return " · ".join(parts)

def _clip(text, limit):
    text = str(text or "")
    if len(text) <= limit:
        return text
    return text[:max(0, limit - 1)] + "…"

def _clean_field(field):
    name = _clip(field.get("name") or "", 256)
    value = _clip(field.get("value") or "", 1024)
    if not name or not value:
        return None
    return {"name": name, "value": value, "inline": bool(field.get("inline", True))}

def _embed_length(embed):
    total = len(embed.get("title") or "")
    total += len(as_dict(embed.get("author")).get("name") or "")
    total += len(as_dict(embed.get("footer")).get("text") or "")
    for field in embed.get("fields") or []:
        total += len(field.get("name") or "") + len(field.get("value") or "")
    return total

def _player_fields(card, sheet=None, facts=None):
    fields = []
    details = _card_text(card, "details")
    state = _card_text(card, "state")
    if not state and sheet and sheet.get("v") == 2:
        state = sheet_hero_state(sheet)
    if details:
        fields.append(("Where", details))
    if state:
        fields.append(("Hero", state))
    assets = card.get("assets") or {}
    if assets.get("small_text"):
        fields.append(("Difficulty", assets["small_text"]))
    if assets.get("large_text"):
        fields.append(("Mission", assets["large_text"]))
    size = (card.get("party") or {}).get("size") or []
    if len(size) == 2:
        if size[1] == 100:
            facts = facts or facts_of(card)
            word = "Rift" if facts["rift"] else "Level"
            fields.append(("%s progress" % word, "%d%%" % size[0]))
        else:
            fields.append(("Group", "%d of %d players" % (size[0], size[1])))
    for key, label in (("damage", "Damage"), ("toughness", "Toughness"),
                       ("healing", "Healing"), ("mainstat", "Main stat")):
        if sheet and sheet.get(key):
            fields.append((label, short_number(sheet[key])))
    if sheet and sheet.get("v") == 2:
        offence, defence = sheet_stat_lines(sheet)
        if offence:
            fields.append(("Offence", offence))
        if defence:
            fields.append(("Defence", defence))
        skills = sheet_skill_text(sheet)
        if skills:
            fields.append(("Skills", skills))
    for item in (sheet or {}).get("items") or []:
        fields.append((sheet_gear_name(item), item["name"]))
    if sheet and sheet.get("v") == 2:
        progress = sheet_progress_text(sheet, state)
        if progress:
            fields.append(("Progress", progress))
    return fields

def sheet_rows(card, sheet=None):
    rows = []
    for name, value in _player_fields(card, sheet):
        if name == "Skills":
            value = value.replace("\n", " / ")
        rows.append("**%s** — %s" % (name, value))
    return rows

def player_text(players, members, guild_id, user_id, app=DEFAULT_APP, sheet=None):
    mark = MARK["player"]
    name, card, here = member_card(players, members, guild_id, user_id, app)
    if card is None:
        if here:
            return "%s **%s** — is here, but not playing Diablo III now." % (mark, name)
        if name == "?":
            return "%s That member — is not in this server." % mark
        return "%s **%s** — is not in this server." % (mark, name)
    title = "Diablo III — %s" % name
    if sheet and sheet.get("hero"):
        title = "%s (%s)" % (title, sheet["hero"])
    note = ("" if sheet else
            "No gear and no stats yet: the mod has not sent a sheet. "
            "A Discord card has no room for them.")
    rows = sheet_rows(card, sheet)
    if not rows:
        answer = panel(mark, title, [], "the card carries no text yet.")
        return answer + ("\n\n_%s_" % note if note else "")
    return panel(mark, title, rows, note=note)

def player_embed(players, members, guild_id, user_id, app=DEFAULT_APP, sheet=None, base_url=""):
    name, card, here = member_card(players, members, guild_id, user_id, app)
    if card is None:
        return None
    facts = facts_of(card)
    sheet_class = class_name((sheet or {}).get("class") or "") if sheet else ""
    cls = facts["class"] or sheet_class
    title = "Diablo III — %s" % name
    if sheet and sheet.get("hero"):
        title = "%s (%s)" % (title, sheet["hero"])
    fields = [{"name": name, "value": value, "inline": True}
              for name, value in _player_fields(card, sheet, facts)]
    embed = {"author": {"name": "%s /player" % MARK["player"]},
             "title": _clip(title, 256),
             "color": CLASS_COLORS.get(cls, PLAYER_COLOR)}
    if sheet and sheet.get("v") == 2:
        state = _card_text(card, "state") or sheet_hero_state(sheet)
        progress = sheet_progress_text(sheet, state)
        if progress:
            embed["footer"] = {"text": _clip(progress, 2048)}
    elif not sheet:
        note = ("No gear and no stats yet: the mod has not sent a sheet. "
                "A Discord card has no room for them.")
        if not fields:
            note = "The card carries no text yet. " + note
        embed["footer"] = {"text": note}

    def tidy():
        cleaned = [_clean_field(field) for field in fields]
        cleaned = [field for field in cleaned if field is not None]
        if cleaned:
            embed["fields"] = cleaned[:25]
        else:
            embed.pop("fields", None)

    tidy()
    for optional in ("Skills", "Defence", "Offence"):
        if len(embed.get("fields") or []) <= 25 and _embed_length(embed) <= 6000:
            break
        if any(field["name"] == optional for field in embed.get("fields") or []):
            fields = [field for field in fields if field.get("name") != optional]
            tidy()
    while _embed_length(embed) > 6000 and embed.get("fields"):
        longest = max(range(len(embed["fields"])),
                      key=lambda at: len(embed["fields"][at]["value"]))
        value = embed["fields"][longest]["value"]
        if len(value) > 32:
            embed["fields"][longest]["value"] = _clip(value, len(value) // 2)
        else:
            embed["fields"].pop(longest)
    if _embed_length(embed) > 6000 and embed.get("footer"):
        embed.pop("footer", None)
    key = CLASS_KEYS.get(cls)
    if base_url and key:
        embed["thumbnail"] = {"url": base_url.rstrip("/") + "/class/%s.png?v=%s"
                               % (key, CLASS_ART_REV)}
    return embed

def invite_text(application_id):
    if not application_id:
        return ("%s **Add the bot**\n\nThe bot has no application id yet. "
                "Try again in a moment." % MARK["invite"])
    return ("%s **Add the bot to another server**\n\n"
            "https://discord.com/oauth2/authorize?client_id=%s"
            "&scope=bot%%20applications.commands&permissions=3072"
            % (MARK["invite"], application_id))

async def ping_text(ws):
    began = time.monotonic()
    try:
        await asyncio.wait_for(ws.ping(), timeout=2)
        note = "Discord answered in %d ms." % int((time.monotonic() - began) * 1000)
    except (asyncio.TimeoutError, RuntimeError, ConnectionError):
        note = "Discord did not answer in 2 seconds."
    return "%s **D3RPC is up %s**\n\n%s\nBuild `%s`." % (
        MARK["ping"], duration(time.monotonic() - STARTED), note, BUILD)

def help_text():
    lines = ["%s **D3RPC — commands**" % MARK["help"], ""]
    for name in NAMES:
        lines.append("%s **/%s** — %s" % (MARK[name], name, HELP[name][0]))
    return ("\n".join(lines)
            + "\n\nUse `/help` (`/command`) to view more of that command."
            "\n\nThe card comes from the D3RPC mod; the game does not need the bot."
            "\nIf your card shows on your profile but not here, Discord hides it: "
            "Settings → Activity Sharing → \"Share my activity\" on, and "
            "\"Friends & All Servers\" as the default.")

def help_page(name):
    if name in HELP:
        return "%s **D3RPC — /%s**\n\n%s" % (PAGE, name, HELP[name][2])
    return help_text()

def presence_text(players, app=DEFAULT_APP, skip_id=None, sheets=None, now=None):
    mark = MARK["presence"]
    lines = []
    for user_id, (name, presence) in sorted(players.items(), key=lambda kv: kv[1][0].lower()):
        if skip_id and user_id == skip_id:
            continue
        status = presence.get("status") or "?"
        card = card_of(presence, app)
        if card is not None:
            if card.get("details") or card.get("state"):
                lines.append("%s **%s** — %s · ✔ card" % (mark, name, status))
                lines.append("   %r / %r" % (card.get("details"), card.get("state")))
            else:
                lines.append("%s **%s** — %s · ✔ card · no text" % (mark, name, status))
        else:
            activities = presence.get("activities") or []
            if not activities:
                lines.append("%s **%s** — %s · no activity." % (mark, name, status))
            else:
                lines.append("%s **%s** — %s · no card" % (mark, name, status))
                for activity in activities[:3]:
                    assets = activity.get("assets") or {}
                    lines.append("   · app %s · %s" % (
                        activity.get("application_id") or "none", activity.get("name") or "?"))
                    lines.append("     %r / %r · pictures %s / %s" % (
                        activity.get("details"), activity.get("state"),
                        assets.get("large_image"), assets.get("small_image")))
        if sheets is not None:
            lines.append("   sheet: %s" % sheet_status(sheets, user_id, now=now))
    if not lines:
        return "%s **What the bot sees**\n\n%s no member data yet. " \
               "Try again in a moment." % (mark, mark)
    return "%s **What the bot sees**\n\n%s" % (mark, cut(lines))

def cut(lines):
    body = "\n".join(lines)
    if len(body) > MAX_CHARS:
        body = body[:MAX_CHARS].rsplit("\n", 1)[0] + "\n…"
    return body

def command_reply(text, private=False, embed=None):
    data = {}
    if text:
        data["content"] = text
    if embed is not None:
        data["embeds"] = [embed]
    if private:
        data["flags"] = 64
    return {"type": 4, "data": data}

async def register(session, api, token, application_id, guild_id):
    url = "%s/applications/%s/guilds/%s/commands" % (api, application_id, guild_id)
    headers = {"Authorization": "Bot " + token}
    try:
        async with session.put(url, json=COMMANDS, headers=headers) as reply:
            if reply.status in (200, 201):
                print("board: %d commands are ready in server %s"
                      % (len(COMMANDS), guild_id), flush=True)
                return True
            if reply.status == 403:
                print("board: cannot add the commands to server %s: %s %s "
                      "(invite the bot again with the applications.commands scope)"
                      % (guild_id, reply.status, await reply.text()), flush=True)
            else:
                print("board: cannot add the commands to server %s: %s %s"
                      % (guild_id, reply.status, await reply.text()), flush=True)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as error:
        print("board: cannot add the commands to server %s: %s" % (guild_id, error), flush=True)
    return False

async def answer(session, api, interaction, content, private, embed=None):
    if not isinstance(interaction, dict):
        return
    url = "%s/interactions/%s/%s/callback" % (api, interaction.get("id"), interaction.get("token"))
    try:
        async with session.post(url, json=command_reply(content, private, embed)) as reply:
            if reply.status not in (200, 204):
                print("board: the answer failed: %s %s" % (reply.status, await reply.text()),
                      flush=True)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as error:
        print("board: the answer failed: %s" % error, flush=True)

def key_ok(key, sent):
    if not isinstance(key, str) or not key or not isinstance(sent, str):
        return False
    try:
        return hmac.compare_digest(sent.encode("utf-8"), key.encode("utf-8"))
    except UnicodeEncodeError:
        return False

def site_base(proto, host):
    proto = (proto or "https").split(",")[0].strip().lower()
    host = (host or "").split(",")[0].strip()
    if proto not in ("http", "https") or not host or len(host) > 255:
        return ""
    if not re.fullmatch(r"[A-Za-z0-9.\-:\[\]]+", host):
        return ""
    return "%s://%s" % (proto, host.rstrip("/"))

def sheet_app(sheets, key, site=None):
    seen = set()
    here = CLASSES_DIR

    def remember(request):
        if site is not None:
            host = request.headers.get("X-Forwarded-Host") or request.headers.get("Host")
            proto = request.headers.get("X-Forwarded-Proto")
            if not proto:
                local = (host or "").startswith(("127.0.0.1", "localhost", "[::1]"))
                proto = request.scheme if local else "https"
            base = site_base(proto, host)
            if base:
                site["base"] = base

    async def post(request):
        if not key_ok(key, request.headers.get("X-Sheet-Key")):
            return web.json_response({"ok": False, "why": "key"}, status=403)
        remember(request)
        try:
            body = await request.json()
        except (ValueError, aiohttp.ClientError):
            return web.json_response({"ok": False, "why": "json"}, status=400)
        sheet = sheet_of(body)
        if sheet is None:
            return web.json_response({"ok": False, "why": "sheet"}, status=400)
        if sheet["user"] not in seen and len(seen) >= SHEET_PLAYERS:
            seen.clear()
        first = sheet["user"] not in seen
        keep_sheet(sheets, sheet)
        seen.add(sheet["user"])
        if first:
            print("board: the first sheet for %s: %s, %d items"
                  % (sheet["user"], sheet["hero"] or "no hero name", len(sheet["items"])),
                  flush=True)
        return web.json_response({"ok": True})

    async def class_png(request):
        name = request.match_info.get("name", "")
        if name not in CLASS_KEYS.values():
            raise web.HTTPNotFound()
        path = os.path.join(here, name + ".png")
        if not os.path.isfile(path):
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})

    app = web.Application(client_max_size=SHEET_MAX)
    app.router.add_post("/sheet", post)
    app.router.add_get("/class/{name}.png", class_png)
    return app

async def serve_sheets(cfg, sheets, site=None):
    raw = setting(cfg, "sheet_port", "")
    if not raw:
        return
    try:
        port = int(raw)
        if not 1 <= port <= 65535:
            raise ValueError
    except (TypeError, ValueError):
        print("board: sheet_port = %r is not a port (1..65535); the sheet endpoint is off" % raw,
              flush=True)
        return
    key = setting(cfg, "sheet_key", "")
    if site is not None and not site.get("base"):
        raw = setting(cfg, "public_url", "").rstrip("/")
        if raw:
            proto, _, host = raw.partition("://")
            base = site_base(proto, host)
            if base:
                site["base"] = base
            else:
                print("board: public_url = %r must be http(s)://host; "
                      "class thumbnails use the sheet POST's address" % raw, flush=True)
    host = setting(cfg, "sheet_host", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    runner = web.AppRunner(sheet_app(sheets, key, site))
    try:
        await runner.setup()
        await web.TCPSite(runner, host, port).start()
    except (OSError, ValueError, OverflowError, RuntimeError) as error:
        print("board: the sheet endpoint did not start on %s:%d (%s)" % (host, port, error),
              flush=True)
        return
    print("board: sheet endpoint on %s:%d%s" % (host, port, "" if key else
                                                "; no sheet_key: every POST is refused"), flush=True)

async def run(cfg):
    app = setting(cfg, "app", DEFAULT_APP)
    api = setting(cfg, "api", API)
    members = {}
    players = {}
    sheets = {}
    state_path = setting(cfg, "state_file", default_state_path())
    ranks = load_ranks(state_path)
    if ranks:
        print("board: %d saved rank record(s) loaded" % len(ranks), flush=True)
    site = {"base": ""}
    registered = set()
    status = {"count": -1, "at": 0.0}
    wait = number(cfg, "reconnect", 15, 1)
    application_id = ""
    self_id = ""
    bad_frame_told = False

    every = number(cfg, "keepalive", 600, 1)
    if every < 60:
        print("board: keepalive = %g seconds is below one minute; use that only to test"
              % every, flush=True)
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        asyncio.create_task(keepalive(session, api, cfg["token"], every, app, players))
        asyncio.create_task(serve_sheets(cfg, sheets, site))
        while True:
            beat_task = None
            try:
                async with session.ws_connect(setting(cfg, "gateway", GATEWAY), heartbeat=30) as ws:
                    async for message in ws:
                        if message.type != aiohttp.WSMsgType.TEXT:
                            continue
                        try:
                            frame = json.loads(message.data)
                        except (TypeError, ValueError):
                            if not bad_frame_told:
                                print("board: Discord sent a frame that is not JSON; skipping it",
                                      flush=True)
                                bad_frame_told = True
                            continue
                        if not isinstance(frame, dict):
                            continue
                        op = frame.get("op")
                        if op == 10:
                            hello = frame.get("d")
                            if not isinstance(hello, dict) or not isinstance(
                                    hello.get("heartbeat_interval"), (int, float)):
                                print("board: Discord sent a bad HELLO; reconnecting", flush=True)
                                break
                            beat_task = asyncio.create_task(
                                beat(ws, hello["heartbeat_interval"] / 1000.0))
                            await ws.send_json({
                                "op": 2,
                                "d": {
                                    "token": cfg["token"],
                                    "intents": INTENTS,
                                    "properties": {"os": sys.platform, "browser": "d3rpc-board",
                                                   "device": "d3rpc-board"},
                                },
                            })
                        elif op != 0:
                            continue
                        kind = frame.get("t")
                        data = frame.get("d") or {}
                        if not isinstance(data, dict):
                            data = {}

                        if kind == "READY":
                            application = as_dict(data.get("application"))
                            user = as_dict(data.get("user"))
                            application_id = str(application.get("id") or "")
                            print("board: connected as %s" % user.get("username"), flush=True)
                            status["count"], status["at"] = -1, 0.0
                            self_id = str(user.get("id") or "")
                            guilds = [g for g in as_list(data.get("guilds")) if isinstance(g, dict)]
                            listed = {str(guild.get("id")) for guild in guilds}
                            for gone in [gid for gid in players if gid not in listed]:
                                players.pop(gone, None)
                                members.pop(gone, None)
                                registered.discard(gone)
                                print("board: server %s is gone" % gone, flush=True)
                            for guild in guilds:
                                await ready_guild(session, api, cfg["token"], application_id,
                                                  registered, str(guild.get("id") or ""))
                        elif kind == "GUILD_CREATE":
                            guild_id = str(data.get("id") or "")
                            if not guild_id:
                                continue
                            await ready_guild(session, api, cfg["token"], application_id, registered,
                                              guild_id)
                            listed_members = as_list(data.get("members"))
                            if listed_members:
                                members[guild_id] = {}
                                players[guild_id] = {}
                            else:
                                members.setdefault(guild_id, {})
                                players.setdefault(guild_id, {})
                            for member in listed_members:
                                member = as_dict(member)
                                members[guild_id][as_dict(member.get("user")).get("id")] = \
                                    display_name(member)
                            for presence in as_list(data.get("presences")):
                                see(players, members, guild_id, as_dict(presence), app, ranks,
                                    state_path)
                            await maybe_status(ws, status, players, app)
                        elif kind == "GUILD_MEMBER_ADD":
                            guild_id = str(data.get("guild_id") or "")
                            user = as_dict(data.get("user"))
                            members.setdefault(guild_id, {})[user.get("id")] = display_name(data)
                        elif kind == "GUILD_MEMBER_REMOVE":
                            guild_id = str(data.get("guild_id") or "")
                            user_id = as_dict(data.get("user")).get("id")
                            members.get(guild_id, {}).pop(user_id, None)
                            players.get(guild_id, {}).pop(user_id, None)
                            await maybe_status(ws, status, players, app)
                        elif kind == "GUILD_DELETE":
                            guild_id = str(data.get("id"))
                            if data.get("unavailable"):
                                continue
                            players.pop(guild_id, None)
                            members.pop(guild_id, None)
                            registered.discard(guild_id)
                            print("board: left server %s" % guild_id, flush=True)
                            await maybe_status(ws, status, players, app)
                        elif kind == "GUILD_MEMBER_UPDATE":
                            guild_id = str(data.get("guild_id") or "")
                            user_id = as_dict(data.get("user")).get("id")
                            name = display_name(data)
                            members.setdefault(guild_id, {})[user_id] = name
                            held = players.setdefault(guild_id, {}).get(user_id)
                            if held is not None:
                                players[guild_id][user_id] = (name, held[1])
                        elif kind == "PRESENCE_UPDATE":
                            guild_id = str(data.get("guild_id") or "")
                            players.setdefault(guild_id, {})
                            see(players, members, guild_id, as_dict(data), app, ranks, state_path)
                            await maybe_status(ws, status, players, app)
                        elif kind == "INTERACTION_CREATE":
                            await handle(session, api, data, players, members, app, self_id,
                                         application_id, ws, sheets, site, ranks)
                print("board: the connection closed (code %s); trying again in %g seconds"
                      % (getattr(ws, "close_code", None), wait), flush=True)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as error:
                print("board: the connection failed (%s); trying again in %g seconds"
                      % (error, wait), flush=True)
            except Exception as error:
                print("board: the connection failed (%s); trying again in %g seconds"
                      % (error, wait), flush=True)
            finally:
                if beat_task is not None:
                    beat_task.cancel()
                    try:
                        await beat_task
                    except asyncio.CancelledError:
                        pass
                    except Exception as error:
                        print("board: the heartbeat ended (%s)" % error, flush=True)
            await asyncio.sleep(wait)

async def handle(session, api, interaction, players, members, app, self_id="",
                 application_id="", ws=None, sheets=None, site=None, ranks=None):
    if not isinstance(interaction, dict):
        return
    try:
        await dispatch(session, api, interaction, players, members, app, self_id,
                       application_id, ws, sheets, site, ranks)
    except Exception as error:
        name = as_dict(interaction.get("data")).get("name")
        print("board: the command /%s failed: %s" % (name, error), flush=True)
        await answer(session, api, interaction,
                     "⚠️ **D3RPC** — that did not work. The log has the reason.", True)

async def dispatch(session, api, interaction, players, members, app, self_id="",
                   application_id="", ws=None, sheets=None, site=None, ranks=None):
    if not isinstance(interaction, dict):
        return
    data = as_dict(interaction.get("data"))
    name = data.get("name")
    guild_id = str(interaction.get("guild_id") or "")
    options = as_list(data.get("options"))
    here = players.get(guild_id) or {}
    quiet = not bool(option(options, "public", False))
    if name == "board":
        text, private = board_text(here, app), bool(option(options, "private", False))
    elif name == "online":
        text, private = online_text(players, app), bool(option(options, "private", False))
    elif name == "presence":
        text, private = presence_text(here, app, self_id, sheets), True
    elif name == "who":
        who = str(option(options, "member", "") or "")
        text, private = who_text(players, members, guild_id, who, app), quiet
    elif name == "player":
        who = str(option(options, "member", "") or "")
        held = fresh_sheet(sheets, who)
        embed = player_embed(players, members, guild_id, who, app, held,
                             (site or {}).get("base", ""))
        if embed is not None:
            await answer(session, api, interaction, "", quiet, embed)
            return
        text, private = player_text(players, members, guild_id, who, app, held), quiet
    elif name == "me":
        who = str(as_dict(as_dict(interaction.get("member")).get("user")).get("id") or "")
        text, private = who_text(players, members, guild_id, who, app, MARK["me"]), True
    elif name == "top":
        mode = option(options, "mode", "") or ""
        text, private = top_text(
            here,
            option(options, "sort", "paragon") or "paragon",
            app,
            str(option(options, "class", "") or ""),
            (mode == "hardcore") if mode in ("hardcore", "softcore") else None,
            max(0, int(option(options, "paragon", 0) or 0)),
            bool(option(options, "rift", False)),
        ), quiet
    elif name == "ranks":
        mode = option(options, "mode", "softcore") or "softcore"
        text, private = ranks_text(ranks or {}, mode == "hardcore"), quiet
    elif name == "ping":
        text, private = await ping_text(ws), quiet
    elif name == "invite":
        text, private = invite_text(application_id), True
    elif name == "help":
        text, private = help_page(option(options, "command", "") or ""), \
            bool(option(options, "private", False))
    else:
        return
    await answer(session, api, interaction, text, private)

def playing_count(players, app=DEFAULT_APP):
    seen = set()
    for guild_players in players.values():
        for user_id, (name, presence) in guild_players.items():
            if user_id not in seen and card_of(presence, app) is not None:
                seen.add(user_id)
    return len(seen)

async def maybe_status(ws, status, players, app=DEFAULT_APP):
    count = playing_count(players, app)
    now = time.time()
    if count == status["count"]:
        return
    if count and now - status["at"] < 10:
        return
    text = "%d playing D3RPC" % count if count else "no one playing D3RPC"
    try:
        await ws.send_json({"op": 3, "d": {"status": "online", "since": None,
                                           "activities": [{"name": text, "type": 3}],
                                           "afk": False}})
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError):
        return
    status["count"], status["at"] = count, now
    print("board: status says %s" % text, flush=True)

async def ready_guild(session, api, token, application_id, registered, guild_id):
    if not guild_id or guild_id in registered or not application_id:
        return
    if await register(session, api, token, application_id, guild_id):
        registered.add(guild_id)

def display_name(record):
    record = as_dict(record)
    user = as_dict(record.get("user"))
    for value in (record.get("nick"), user.get("global_name"), user.get("username")):
        if isinstance(value, str) and value.strip():
            return value
    return "?"

def kept_card(activity):
    if not isinstance(activity, dict):
        return {}
    kept = {}
    for key in ("application_id", "name", "details", "state"):
        value = activity.get(key)
        if isinstance(value, str) and value:
            kept[key] = value
    size = as_list(as_dict(activity.get("party")).get("size"))
    if len(size) == 2 and all(isinstance(part, int) for part in size):
        kept["party"] = {"size": [size[0], size[1]]}
    assets = as_dict(activity.get("assets"))
    parts = {key: assets[key] for key in ("large_image", "small_image", "large_text", "small_text")
             if isinstance(assets.get(key), str) and assets[key]}
    if parts:
        kept["assets"] = parts
    return kept

def see(players, members, guild_id, presence, app=DEFAULT_APP, ranks=None, state_path=""):
    presence = as_dict(presence)
    user = as_dict(presence.get("user"))
    user_id = user.get("id")
    if not isinstance(user_id, str) or not user_id:
        return
    name = (members.get(guild_id) or {}).get(user_id) or display_name({"user": user})
    kept = {"status": presence.get("status") or "",
            "activities": [kept_card(a) for a in as_list(presence.get("activities"))]}
    held = players.setdefault(guild_id, {})
    first = user_id not in held
    held[user_id] = (name, kept)
    if ranks is not None:
        card = card_of(kept, app)
        if card is not None and update_ranks(ranks, user_id, name, card):
            if state_path:
                save_ranks(ranks, state_path)
    if first and kept["activities"]:
        count = len(kept["activities"])
        print("board: first presence for %s in server %s: %s · %d activit%s · %s"
              % (name, guild_id, kept["status"], count, "y" if count == 1 else "ies",
                 "card found" if card_of(kept, app) is not None else "no card"), flush=True)

async def keepalive(session, api, token, every, app, players):
    while True:
        await asyncio.sleep(every)
        try:
            print("board: keepalive, up %s, %d playing in %d server(s)"
                  % (duration(time.monotonic() - STARTED), playing_count(players, app),
                     len(players)), flush=True)
            url = "%s/users/@me" % api
            async with session.get(url, headers={"Authorization": "Bot " + token}) as reply:
                if reply.status != 200:
                    print("board: keepalive: Discord answered %s for the token" % reply.status,
                          flush=True)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as error:
            print("board: keepalive failed (%s); the next one is in %g seconds" % (error, every),
                  flush=True)

async def beat(ws, every):
    while True:
        await asyncio.sleep(every)
        if ws.closed:
            return
        try:
            await ws.send_json({"op": 1, "d": None})
        except (aiohttp.ClientError, OSError, RuntimeError):
            return
        except Exception as error:
            print("board: the heartbeat stopped (%s)" % error, flush=True)
            return

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "bot.txt"))
    args = parser.parse_args()
    print("board: build %s" % BUILD, flush=True)
    cfg = read_config(args.config)
    if not cfg.get("token"):
        print("board: set the token in %s, or set DISCORD_TOKEN (README.txt says how)" % args.config)
        return 2
    try:
        asyncio.run(run(cfg))
    except KeyboardInterrupt:
        pass
    return 0

if __name__ == "__main__":
    sys.exit(main())
