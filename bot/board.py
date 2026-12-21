#!/usr/bin/env python3
import argparse
import asyncio
import base64
import datetime
import hashlib
import hmac
import ipaddress
import json
import math
import os
import re
import secrets
import signal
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
FATAL_GATEWAY_CLOSES = {
    4004: "Discord rejected the bot token (close code 4004); check the token in bot.txt or DISCORD_TOKEN.",
    4010: "Discord rejected the gateway shard (close code 4010); check the gateway shard settings.",
    4011: "Discord requires sharding for this bot (close code 4011).",
    4012: "Discord rejected the gateway API version (close code 4012); update board.py.",
    4013: "Discord rejected the gateway intents (close code 4013); check the intents in board.py.",
    4014: "Discord refused the gateway intents (close code 4014); remove the disallowed intents.",
}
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
SHEET_RATE = 60
SHEET_USER_RATE = 30
SHEET_WINDOW = 60
SHEET_CLOCK_SKEW = 300
SHEET_SIGNATURE_HEADER = "X-Sheet-Signature"
SHEET_TIME_HEADER = "X-Sheet-Time"
HOST_KEY_HEADER = "X-Host-Key"
HOST_TIME_HEADER = "X-Host-Time"
HOST_SIGNATURE_HEADER = "X-Host-Signature"
HOST_SESSION = 120
HOST_SESSION_MIN = 90
HOST_CODE_LIFE = 300
GUEST_CODE_LIFE = 120
GUEST_CODES_PER_OWNER = 8
GUEST_CODES_MAX = 500
HOST_JOIN_RATE = 30
HOST_JOIN_USER_RATE = 10
HOST_CLEANUP_EVERY = 30
HOST_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
PRIVACY_MAX = 2000
SESSIONS_MAX = 2000
SESSIONS_LIVE_MAX = SHEET_PLAYERS
LFG_LIFE = 1800
LFG_MAX_PER_GUILD = 50
HELP_PREFIX = "d3rpc:help:"
HELP_MENU_ID = HELP_PREFIX + "menu"
HELP_BACK_ID = HELP_PREFIX + "list"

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
COMPACT_O = {"type": 5, "name": "compact", "description": "One short line per player",
             "required": False}
MEMBER_O = {"type": 6, "name": "member", "description": "The member to look at", "required": True}
OTHER_O = {"type": 6, "name": "other", "description": "The second member to compare", "required": True}
PRIVACY_O = {"type": 3, "name": "action", "description": "Hide, show, or check your data",
             "required": False,
             "choices": [{"name": n, "value": n} for n in ("hide", "show", "status")]}
PRIVACY_SCOPE_O = {"type": 3, "name": "scope", "description": "All data or sheet data only",
                   "required": False,
                   "choices": [{"name": n, "value": n} for n in ("all", "sheet")]}
FORGET_O = {"type": 5, "name": "confirm", "description": "Confirm the delete",
            "required": False}
RANKS_SORT_O = {"type": 3, "name": "sort", "description": "How to sort saved ranks",
                "required": False,
                "choices": [{"name": s, "value": s} for s in ("paragon", "rift")]}
SEASON_O = {"type": 4, "name": "season", "description": "Only this season (0 for all)",
            "required": False, "min_value": 0, "max_value": 1000}
SESSION_MEMBER_O = {"type": 6, "name": "member", "description": "The member to look at",
                     "required": False}
LFG_ACTION_O = {"type": 3, "name": "action", "description": "List, open, or close a request",
                "required": False,
                "choices": [{"name": n, "value": n} for n in ("list", "open", "close")]}
LFG_TIER_O = {"type": 4, "name": "tier", "description": "Greater Rift target",
              "required": False, "min_value": 1, "max_value": 150}
LFG_NOTE_O = {"type": 3, "name": "note", "description": "Short note (80 characters at most)",
              "required": False, "max_length": 80}
HOST_SHARE_O = {"type": 3, "name": "share", "description": "Show your join code to /lfg here",
                "required": False,
                "choices": [{"name": n, "value": n} for n in ("on", "off")]}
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
          "choices": [{"name": s, "value": s} for s in
                      ("paragon", "level", "name", "damage", "toughness", "playtime", "rift")]}
HELP_O = {"type": 3, "name": "command", "description": "One command for a full page",
          "required": False, "choices": []}
HOST_O = {"type": 3, "name": "action", "description": "Show your server session",
          "required": False, "choices": [{"name": "status", "value": "status"}]}
CODE_O = {"type": 3, "name": "code", "description": "The host's join code", "required": True}

ENV = {
    "DISCORD_TOKEN": "token",
    "BOARD_APP": "app",
    "BOARD_KEEPALIVE": "keepalive",
    "BOARD_RECONNECT": "reconnect",
    "PORT": "sheet_port",
    "BOARD_SHEET_KEY": "sheet_key",
    "BOARD_SHEET_KEYS": "sheet_keys",
    "BOARD_SHEET_RATE": "sheet_rate",
    "BOARD_SHEET_USER_RATE": "sheet_user_rate",
    "BOARD_PUBLIC_URL": "public_url",
    "BOARD_TRUST_PROXY": "trusted_proxy",
    "BOARD_STATE_FILE": "state_file",
    "BOARD_HOST_KEY": "host_key",
    "BOARD_HOST_SESSION": "host_session",
    "BOARD_HOST_INVITES": "host_invites",
    "BOARD_HOST_PASSCODE": "host_passcode",
    "BOARD_DATA_KEY": "data_key",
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

def ascii_id(value, most=20):
    if isinstance(value, bool) or value is None:
        return ""
    text = str(value).strip()
    if not re.fullmatch(r"[0-9]{1,%d}" % most, text):
        return ""
    return text

def json_loads(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError, UnicodeError, RecursionError):
        return None

def json_body(raw):
    try:
        text = raw.decode("utf-8")
    except (AttributeError, UnicodeError):
        return None
    return json_loads(text)

def _as_bytes(value):
    if isinstance(value, bytes):
        return value
    text = str(value or "")
    try:
        return text.encode("utf-8")
    except UnicodeError:
        return text.encode("utf-8", "replace")

def derive_key(secret, label):
    secret = _as_bytes(secret)
    label = _as_bytes(label)
    if not secret:
        return b""
    prk = hmac.new(b"d3rpc-hkdf-salt-v1", secret, hashlib.sha256).digest()
    out = b""
    last = b""
    counter = 1
    while len(out) < 32:
        last = hmac.new(prk, last + label + bytes([counter]), hashlib.sha256).digest()
        out += last
        counter += 1
    return out[:32]

def _rotl32(value, count):
    return ((value << count) & 0xFFFFFFFF) | (value >> (32 - count))

def _chacha20_block(key, counter, nonce):
    state = [0x61707865, 0x3320646E, 0x79622D32, 0x6B206574]
    state += [int.from_bytes(key[i:i + 4], "little") for i in range(0, 32, 4)]
    state += [counter & 0xFFFFFFFF]
    state += [int.from_bytes(nonce[i:i + 4], "little") for i in range(0, 12, 4)]
    work = list(state)

    def quarter(a, b, c, d):
        work[a] = (work[a] + work[b]) & 0xFFFFFFFF
        work[d] = _rotl32(work[d] ^ work[a], 16)
        work[c] = (work[c] + work[d]) & 0xFFFFFFFF
        work[b] = _rotl32(work[b] ^ work[c], 12)
        work[a] = (work[a] + work[b]) & 0xFFFFFFFF
        work[d] = _rotl32(work[d] ^ work[a], 8)
        work[c] = (work[c] + work[d]) & 0xFFFFFFFF
        work[b] = _rotl32(work[b] ^ work[c], 7)

    for _ in range(10):
        quarter(0, 4, 8, 12)
        quarter(1, 5, 9, 13)
        quarter(2, 6, 10, 14)
        quarter(3, 7, 11, 15)
        quarter(0, 5, 10, 15)
        quarter(1, 6, 11, 12)
        quarter(2, 7, 8, 13)
        quarter(3, 4, 9, 14)
    return b"".join(((work[i] + state[i]) & 0xFFFFFFFF).to_bytes(4, "little")
                    for i in range(16))

def _chacha20_xor(key, nonce, data, counter=1):
    out = bytearray(len(data))
    offset = 0
    while offset < len(data):
        block = _chacha20_block(key, counter, nonce)
        chunk = data[offset:offset + 64]
        for at, byte in enumerate(chunk):
            out[offset + at] = byte ^ block[at]
        offset += 64
        counter += 1
    return bytes(out)

def _poly1305_mac(key, data):
    r = int.from_bytes(key[:16], "little") & 0x0FFFFFFC0FFFFFFC0FFFFFFC0FFFFFFF
    s = int.from_bytes(key[16:32], "little")
    prime = (1 << 130) - 5
    acc = 0
    for offset in range(0, len(data), 16):
        block = data[offset:offset + 16]
        acc = ((acc + int.from_bytes(block + b"\x01", "little")) * r) % prime
    acc = (acc + s) & ((1 << 128) - 1)
    return acc.to_bytes(16, "little")

def _pad16(data):
    return data + b"\x00" * ((16 - len(data) % 16) % 16)

def _aead_seal(key, nonce, plaintext, aad):
    poly = _chacha20_block(key, 0, nonce)[:32]
    cipher = _chacha20_xor(key, nonce, plaintext, 1)
    mac_data = (_pad16(aad) + _pad16(cipher) + len(aad).to_bytes(8, "little") +
                len(cipher).to_bytes(8, "little"))
    return cipher + _poly1305_mac(poly, mac_data)

def _aead_open(key, nonce, sealed, aad):
    if len(sealed) < 16:
        return None
    cipher, tag = sealed[:-16], sealed[-16:]
    poly = _chacha20_block(key, 0, nonce)[:32]
    mac_data = (_pad16(aad) + _pad16(cipher) + len(aad).to_bytes(8, "little") +
                len(cipher).to_bytes(8, "little"))
    if not hmac.compare_digest(tag, _poly1305_mac(poly, mac_data)):
        return None
    return _chacha20_xor(key, nonce, cipher, 1)

def seal_text(text, secret, label):
    key = derive_key(secret, label)
    if not key:
        return ""
    nonce = secrets.token_bytes(12)
    sealed = _aead_seal(key, nonce, _as_bytes(text), _as_bytes(label))
    return base64.b64encode(nonce + sealed).decode("ascii")

def open_text(token, secret, label):
    key = derive_key(secret, label)
    if not key or not isinstance(token, str):
        return None
    try:
        raw = base64.b64decode(token.encode("ascii"), validate=True)
    except (ValueError, UnicodeEncodeError):
        return None
    if len(raw) < 28:
        return None
    plain = _aead_open(key, raw[:12], raw[12:], _as_bytes(label))
    if plain is None:
        return None
    try:
        return plain.decode("utf-8")
    except UnicodeDecodeError:
        return None

def owner_tag(user_id):
    user = ascii_id(user_id)
    if not user:
        return ""
    return hashlib.sha256(b"d3rpc-owner-v1:" + user.encode("ascii")).hexdigest()

def owner_of(body):
    body = as_dict(body)
    owner = body.get("owner")
    if isinstance(owner, str):
        owner = owner.strip().lower()
        if re.fullmatch(r"[0-9a-f]{64}", owner):
            return owner
    return owner_tag(body.get("user"))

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
    for held in as_list(options):
        if isinstance(held, dict) and held.get("name") == name:
            return held.get("value")
    return default

def row_of(name, card):
    parts = [_card_text(card, "details"), _card_text(card, "state")]
    parts = [part for part in parts if part]
    return "**%s** — %s" % (name, " · ".join(parts)) if parts else "**%s**" % name

def cards_of(players, app=DEFAULT_APP, hidden=None):
    hidden = hidden or set()
    rows = []
    for user_id, (name, presence) in sorted(players.items(), key=lambda kv: kv[1][0].lower()):
        if str(user_id) in hidden:
            continue
        card = card_of(presence, app)
        if card is not None:
            rows.append((name, card))
    return rows

def board_text(players, app=DEFAULT_APP, hidden=None, compact=False):
    if compact:
        rows = []
        for name, card in cards_of(players, app, hidden):
            facts = facts_of(card)
            line = _card_text(card, "details") or _card_text(card, "state")
            if facts["class"] and facts["level"]:
                line = "%s · %s" % (line, facts["class"]) if line else facts["class"]
            rows.append("%s — %s" % (name, line) if line else "**%s**" % name)
        return panel(MARK["board"], "Diablo III — who is playing", rows,
                     note="%d playing" % len(rows))
    rows = [row_of(name, card) for name, card in cards_of(players, app, hidden)]
    return panel(MARK["board"], "Diablo III — who is playing", rows,
                 note="%d playing" % len(rows), count_cut=True)

def online_text(by_server, app=DEFAULT_APP, hidden=None):
    hidden = hidden or set()
    rows = []
    seen = set()
    for players in by_server.values():
        for user_id, (name, presence) in players.items():
            if user_id in seen or str(user_id) in hidden:
                continue
            card = card_of(presence, app)
            if card is None:
                continue
            seen.add(user_id)
            rows.append(row_of(name, card))
    rows.sort(key=lambda text: text.lower())
    return panel(MARK["online"], "Diablo III — all servers", rows,
                 note="%d playing" % len(rows), count_cut=True)

HELP = {
    "board": ("who is playing Diablo III in this server", [PRIVATE_O, COMPACT_O],
              "**/board** — one line for each member who plays Diablo III here: the area or the "
              "rift, the class and the level.\nDiscord shows this answer in "
              "the channel. Add `private: true` to keep it to yourself, or `compact: true` "
              "for one short line per player."),
    "online": ("who is playing in every server. Server names are never shown", [PRIVATE_O],
               "**/online** — the same lines, from every server the bot is in, with a member "
               "counted once. No server name is shown: a server may be private.\nAdd "
               "`private: true` to keep it to yourself."),
    "presence": ("your card and sheet status, or one member's", [SESSION_MEMBER_O],
                 "**/presence [member: @name]** — what Discord sends the bot for you: the status, "
                 "the card it found with its two lines, or every activity it kept when there is "
                 "no card. It also shows whether a sheet is present, with its age and item "
                 "count. Add `member` for another member's card and sheet summary only. Always "
                 "only to you. Use it when a card or sheet does not show."),
    "diagnose": ("check your card, sheet and bot status, only to you", [],
                 "**/diagnose** — check your own D3RPC state: the bot build and uptime, whether "
                 "your Discord card was seen, whether a fresh sheet arrived, your privacy state, "
                 "and which bot endpoints are configured. It never shows keys, tokens or another "
                 "member's data. Always only to you."),
    "who": ("one member's card", [MEMBER_O, PUBLIC_O],
            "**/who member: @name** — one member's line only. It is quiet by default; add "
            "`public: true` to show it to the channel."),
    "player": ("one member's player information", [MEMBER_O, PUBLIC_O],
               "**/player member: @name** — that member's player information: where they are, "
               "hero, difficulty, mission, group, stats and gear when the mod sends them. "
               "Quiet by default."),
    "session": ("a member's current session and weekly totals", [SESSION_MEMBER_O, PUBLIC_O],
                "**/session member: @name** — the current session from the newest sheet: hero, "
                "monsters, elites, gold picked up, currency, hero play time, and the time the bot "
                "has watched. It also shows a short weekly total from Monday 00:00 UTC. Party "
                "names are never kept. Quiet by default."),
    "gear": ("one member's gear list", [MEMBER_O, PUBLIC_O],
             "**/gear member: @name** — the full gear list from the newest sheet, with "
             "Ancient, Primal and quality marks. Quiet by default."),
    "skills": ("one member's skills and passives", [MEMBER_O, PUBLIC_O],
               "**/skills member: @name** — the active skills with runes and the passives "
               "from the newest sheet. Quiet by default."),
    "compare": ("compare two members", [MEMBER_O, OTHER_O, PUBLIC_O],
                "**/compare member: @a other: @b** — compare two members by card, Paragon, "
                "damage, toughness and stats when sheets are fresh. Quiet by default."),
    "privacy": ("hide or show your data in bot answers", [PRIVACY_O, PRIVACY_SCOPE_O],
                "**/privacy action: hide** — hide your card, sheet, session totals and saved "
                "ranks from bot answers. Add `scope: sheet` to hide only sheet data while your "
                "card stays visible. Use `action: show` to return, or `action: status` to check. "
                "Always only to you."),
    "forget-me": ("delete your sheet, session totals and saved ranks", [FORGET_O],
                  "**/forget-me** — without `confirm: true`, only says what would be deleted. "
                  "With `confirm: true`, deletes your fresh sheet, session totals and saved "
                  "ranks, and hides you from bot answers. Always only to you."),
    "me": ("your own card, only to you", [],
           "**/me** — your own line, as other members see it. Always only to you. If it says "
           "you are not playing, Discord is not sharing your card here: see the note in /help."),
    "top": ("current players, filtered and sorted",
            [SORT_O, CLASS_O, MODE_O, PARAGON_O, RIFT_O, PUBLIC_O],
            "**/top** — the players here as a numbered list. Add any filter you want: `class` "
            "(full name or short), `mode` (hardcore or softcore), `paragon` (a minimum), "
            "`rift: true` (in a Greater Rift now), and `sort` (paragon, level, name, damage, "
            "toughness, playtime or rift). Quiet by default."),
    "ranks": ("saved hardcore and softcore ranks across servers",
              [RANKS_O, CLASS_O, RANKS_SORT_O, SEASON_O, PUBLIC_O],
              "**/ranks mode: softcore** — the saved ranks from every server the bot is in. "
              "Pick `softcore` (the default) or `hardcore`, add `class` to filter, `season` to "
              "pick one season, and `sort` (`paragon` or `rift`). The bot keeps the name, class, "
              "level, Paragon, season and best and last Greater Rift tier it has seen, so offline "
              "players stay. Quiet by default."),
    "lfg": ("look for a group or show shared servers here",
            [LFG_ACTION_O, CLASS_O, MODE_O, LFG_TIER_O, LFG_NOTE_O, PRIVATE_O],
            "**/lfg action: open** — open a looking-for-group request in this server for 30 "
            "minutes. Add `class`, `mode`, `tier` and a short `note` to match players. "
            "`action: list` (the default) shows open requests and hosts who shared a join code "
            "with `/host share: on`. `action: close` removes your request. This answer is "
            "visible in the channel by default; add `private: true` to keep it to yourself. "
            "The bot never posts on its own."),
    "ping": ("the bot's build, up time and Discord's answer time", [PUBLIC_O],
             "**/ping** — the bot's build stamp, the time it has been up and the time Discord "
             "takes to answer one small request. Quiet by default."),
    "invite": ("the link that adds the bot to another server", [],
               "**/invite** — the link that adds the bot to another server, with the right "
               "permissions. Only to you."),
    "host": ("show your online server session", [HOST_O, HOST_SHARE_O],
             "**/host** — show whether your online server session is live, with its name, "
             "address, fingerprint and join code. Add `share: on` to show only its name and "
             "join code to `/lfg` in this server, or `share: off` to stop. Always only to you."),
    "join": ("join a host's online server with a join code", [CODE_O],
             "**/join code: K7M2Q9** — use the host's join code to get a one-time game code. "
             "The reply is only to you and has no passcode. The game menu to enter it is not "
             "in NSD3Recomp v0.4.74 yet."),
    "help": ("this list, or one page for one command", [HELP_O, PRIVATE_O],
             "**/help** — this list with a menu of every command page. Pick a command in "
             "`command:` for its full page. The list is only to you; add `private: true` "
             "to keep a command page to yourself."),
}

MARK = {"board": "🎲", "online": "🌐", "presence": "🔍", "diagnose": "🩺", "who": "👤",
        "player": "📋", "session": "⏱️", "gear": "🛡️", "skills": "✨", "compare": "⚖️",
        "privacy": "🔒", "forget-me": "🧹", "me": "🪪", "top": "🏆", "ranks": "🏅",
        "lfg": "🤝", "ping": "📡", "invite": "🔗", "host": "🖥️", "join": "🎟️",
        "help": "🧾"}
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

def panel(mark, title, rows, empty="nobody is playing right now.", note="", count_cut=False):
    head = "%s **%s**" % (mark, title)
    if not rows:
        return "%s\n\n%s %s" % (head, mark, empty)
    body = cut(["%s %s" % (mark, row) for row in rows])
    if count_cut and body.endswith("\n…"):
        shown = sum(1 for line in body.splitlines() if line and line != "…")
        extra = "showing %d of %d" % (shown, len(rows))
        note = extra + (" · " + note if note else "")
    return "%s\n\n%s%s" % (head, body, "\n\n_%s_" % note if note else "")

def ranked(mark, rows, title, empty="nobody is playing right now."):
    return panel(mark, title, ["%d. %s" % (at + 1, row_of(name, card))
                               for at, (name, card, _) in enumerate(rows)], empty,
                 count_cut=True)

def top_text(players, sort="paragon", app=DEFAULT_APP, wanted_class="", hardcore=None,
             minimum=0, rift_only=False, hidden=None, sheets=None, sheet_hidden=None):
    wanted = class_name(wanted_class) or clean_text(wanted_class, 40)
    hidden = hidden or set()

    def keep(user_id, facts):
        if str(user_id) in hidden:
            return False
        if wanted and facts["class"] != wanted:
            return False
        if hardcore is not None and facts["hardcore"] != hardcore:
            return False
        if minimum and facts["paragon"] < minimum:
            return False
        if rift_only and facts["rift"] <= 0:
            return False
        return True

    rows = []
    for user_id, (name, presence) in players.items():
        card = card_of(presence, app)
        if card is None:
            continue
        facts = facts_of(card)
        if keep(user_id, facts):
            rows.append((name, card, facts, str(user_id)))

    sheet_hidden = sheet_hidden or set()

    def sheet_number(user_id, key):
        if str(user_id) in sheet_hidden:
            return 0
        sheet = fresh_sheet(sheets, user_id) if sheets is not None else None
        return (sheet or {}).get(key) or 0

    if sort == "level":
        rows.sort(key=lambda row: (-row[2]["level"], -row[2]["paragon"], row[0].lower()))
    elif sort == "name":
        rows.sort(key=lambda row: row[0].lower())
    elif sort in ("damage", "toughness"):
        rows.sort(key=lambda row: (-sheet_number(row[3], sort), row[0].lower()))
    elif sort == "playtime":
        rows.sort(key=lambda row: (-sheet_number(row[3], "played_seconds"), row[0].lower()))
    elif sort == "rift":
        rows.sort(key=lambda row: (-row[2]["rift"], row[0].lower()))
    else:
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
    order = {"level": "by level", "name": "by name", "damage": "by damage",
             "toughness": "by toughness", "playtime": "by play time",
             "rift": "by Greater Rift"}.get(sort, "by Paragon")
    if parts:
        title = "Diablo III — %s (%s)" % (" · ".join(parts), order)
    else:
        title = "Diablo III — %s" % order
    return ranked(MARK["top"], [(n, c, f) for n, c, f, _ in rows], title)

def member_card(players, members, guild_id, user_id, app=DEFAULT_APP):
    held = (players.get(guild_id) or {}).get(user_id)
    if held is not None:
        return held[0], card_of(held[1], app), True
    names = members.get(guild_id) or {}
    if user_id in names:
        return names[user_id], None, True
    return names.get(user_id) or "?", None, False

def saved_rank_of(ranks, user_id):
    if not isinstance(ranks, dict) or not user_id:
        return None
    best = None
    for key, rec in ranks.items():
        if not isinstance(rec, dict) or str(key).split(":", 1)[0] != str(user_id):
            continue
        if best is None or int(rec.get("last_seen") or 0) >= int(best.get("last_seen") or 0):
            best = rec
    return best

def saved_rank_rows(rec, now=None):
    now = time.time() if now is None else float(now)
    rows = []
    if rec.get("class"):
        rows.append("**Class** — %s" % rec["class"])
    if rec.get("level"):
        rows.append("**Level** — %d" % int(rec["level"]))
    if rec.get("paragon"):
        rows.append("**Paragon** — %d" % int(rec["paragon"]))
    if rec.get("hardcore"):
        rows.append("**Mode** — Hardcore")
    if rec.get("season"):
        rows.append("**Season** — %d" % int(rec["season"]))
    if rec.get("rift_best"):
        rows.append("**Best Greater Rift** — %d" % int(rec["rift_best"]))
    if rec.get("rift_last"):
        rows.append("**Last Greater Rift** — %d" % int(rec["rift_last"]))
    seen = int(rec.get("last_seen") or 0)
    if seen > 0:
        rows.append("**Last seen** — %s ago" % duration(max(0, int(now) - seen)))
    return rows

def saved_rank_line(name, rec, now=None):
    now = time.time() if now is None else float(now)
    bits = []
    if rec.get("class"):
        bits.append(str(rec["class"]))
    if rec.get("level"):
        bits.append("LVL %d" % int(rec["level"]))
    if rec.get("paragon"):
        bits.append("Paragon %d" % int(rec["paragon"]))
    if rec.get("hardcore"):
        bits.append("HC")
    if rec.get("season"):
        bits.append("S%d" % int(rec["season"]))
    if rec.get("rift_best"):
        bits.append("GR %d" % int(rec["rift_best"]))
    line = ("**%s** — saved: %s" % (name, " · ".join(bits)) if bits
            else "**%s** — saved card" % name)
    seen = int(rec.get("last_seen") or 0)
    if seen > 0:
        line += " · last seen %s ago" % duration(max(0, int(now) - seen))
    return line

def who_text(players, members, guild_id, user_id, app=DEFAULT_APP, mark=MARK["who"],
             ranks=None, now=None):
    name, card, here = member_card(players, members, guild_id, user_id, app)
    if card is not None:
        return "%s %s" % (mark, row_of(name, card))
    rec = saved_rank_of(ranks, user_id)
    if rec is not None:
        shown = name if name and name != "?" else (rec.get("name") or "?")
        line = "%s %s" % (mark, saved_rank_line(shown, rec, now))
        if not here:
            line += " (not in this server now)"
        return line
    if here:
        return "%s **%s** — is here, but not playing Diablo III now." % (mark, name)
    if name == "?":
        return "%s That member — is not in this server." % mark
    return "%s **%s** — is not in this server." % (mark, name)

def sheet_age_text(sheets, user_id, now=None):
    held = (sheets or {}).get(str(user_id))
    if held is None:
        return ""
    at, _sheet = held
    age = max(0, int((time.time() if now is None else now) - at))
    if age > SHEET_LIFE:
        return ""
    return "Sheet %s old" % duration(age)

def _private_member(mark, name, hidden, user_id):
    if str(user_id) in (hidden or set()):
        shown = name if name and name != "?" else "That member"
        return "%s **%s** — keeps player data private." % (mark, shown)
    return ""

def compare_text(players, members, guild_id, user_a, user_b, app=DEFAULT_APP,
                 sheets=None, hidden=None, sheet_hidden=None, ranks=None, now=None):
    mark = MARK["compare"]
    lines = []
    for user_id in (str(user_a or ""), str(user_b or "")):
        name, card, here = member_card(players, members, guild_id, user_id, app)
        if str(user_id) in (hidden or set()):
            lines.append("**%s** — keeps player data private." % name)
            continue
        if card is None:
            rec = saved_rank_of(ranks, user_id)
            if rec is not None:
                shown = name if name and name != "?" else (rec.get("name") or "?")
                line = saved_rank_line(shown, rec, now)
                if not here:
                    line += " (not in this server now)"
                lines.append(line)
                continue
            if here:
                lines.append("**%s** — is here, but not playing Diablo III now." % name)
            else:
                lines.append("**%s** — is not in this server." % name)
            continue
        line = row_of(name, card)
        sheet = (fresh_sheet(sheets, user_id)
                 if sheets is not None and str(user_id) not in (sheet_hidden or set()) else None)
        if sheet:
            bits = []
            for key, label in (("damage", "Damage"), ("toughness", "Toughness"),
                               ("mainstat", "Main stat")):
                if sheet.get(key):
                    bits.append("%s %s" % (label, short_number(sheet[key])))
            if sheet.get("paragon"):
                bits.append("Paragon %d" % sheet["paragon"])
            if bits:
                line += " · " + " · ".join(bits)
        lines.append(line)
    return panel(mark, "Diablo III — compare", lines)

def gear_text(players, members, guild_id, user_id, app=DEFAULT_APP, sheets=None, hidden=None,
              sheet_hidden=None):
    mark = MARK["gear"]
    name, _card, here = member_card(players, members, guild_id, user_id, app)
    if str(user_id) in (hidden or set()):
        return _private_member(mark, name, hidden, user_id)
    if not here:
        return "%s **%s** — is not in this server." % (mark, name)
    if str(user_id) in (sheet_hidden or set()):
        return "%s **%s** — keeps sheet data private." % (mark, name)
    sheet = fresh_sheet(sheets, user_id) if sheets is not None else None
    if not sheet:
        return panel(mark, "Diablo III — %s — gear" % name, [],
                     empty="no fresh sheet from the mod yet.")
    rows = ["**%s** — %s" % (sheet_gear_name(item), item["name"])
            for item in sheet.get("items") or []]
    item_count = len(rows)
    title = "Diablo III — %s (%s) — gear" % (name, sheet.get("hero")) \
        if sheet.get("hero") else "Diablo III — %s — gear" % name
    return panel(mark, title, rows, empty="the sheet has no items.",
                 note="%d item%s" % (item_count, "" if item_count == 1 else "s"))

def skills_text(players, members, guild_id, user_id, app=DEFAULT_APP, sheets=None, hidden=None,
                sheet_hidden=None):
    mark = MARK["skills"]
    name, _card, here = member_card(players, members, guild_id, user_id, app)
    if str(user_id) in (hidden or set()):
        return _private_member(mark, name, hidden, user_id)
    if not here:
        return "%s **%s** — is not in this server." % (mark, name)
    if str(user_id) in (sheet_hidden or set()):
        return "%s **%s** — keeps sheet data private." % (mark, name)
    sheet = fresh_sheet(sheets, user_id) if sheets is not None else None
    if not sheet:
        return panel(mark, "Diablo III — %s — skills" % name, [],
                     empty="no fresh sheet from the mod yet.")
    skills = sheet.get("skills") or {}
    rows = []
    active = [entry for entry in skills.get("active") or [] if entry.get("name")]
    if active:
        rows.append("**Active** — " + " · ".join(
            "%s (%s)" % (entry["name"], entry["rune"]) if entry.get("rune") else entry["name"]
            for entry in active))
    passive = [entry for entry in skills.get("passive") or [] if entry]
    if passive:
        rows.append("**Passive** — " + " · ".join(passive))
    title = "Diablo III — %s (%s) — skills" % (name, sheet.get("hero")) \
        if sheet.get("hero") else "Diablo III — %s — skills" % name
    return panel(mark, title, rows, empty="the sheet has no skills.")

def clean_text(value, most=40):
    if not isinstance(value, str):
        return ""
    value = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", value)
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
    user = ascii_id(body.get("user"))
    if not user:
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
    for key, most in (("rift_tier", 150), ("rift_progress", 100)):
        value = clean_opt_number(body.get(key), most)
        if value is not None:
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

def trim_records(records, limit):
    if not isinstance(records, dict) or len(records) <= limit:
        return False
    keep = sorted(records.items(), key=lambda kv: (-int((kv[1] or {}).get("last_seen") or 0),
                                                   str(kv[0])))[:limit]
    records.clear()
    records.update(dict(keep))
    return True

def trim_ranks(ranks, limit=RANKS_MAX):
    return trim_records(ranks, limit)

def keep_bad_file(path, label):
    bad = path + ".bad"
    try:
        os.replace(path, bad)
        try:
            os.chmod(bad, 0o600)
        except OSError:
            pass
        print("board: kept the unreadable %s file as %s" % (label, bad), flush=True)
    except OSError:
        pass

RANKS_LABEL = b"d3rpc-ranks-v1"
PRIVACY_LABEL = b"d3rpc-privacy-v1"
SESSIONS_LABEL = b"d3rpc-sessions-v1"
HOST_SESSION_LABEL = b"d3rpc-host-session-v1"

def read_sealed_file(path, data_key, label, what, empty):
    if not path or not os.path.isfile(path):
        return None, False
    try:
        with open(path, encoding="utf-8") as f:
            raw = f.read()
    except (OSError, UnicodeError) as error:
        print("board: cannot read the %s file (%s); starting with %s" % (what, error, empty),
              flush=True)
        keep_bad_file(path, what)
        return None, False
    body = json_loads(raw)
    if body is None:
        print("board: the %s file is not valid JSON; starting with %s" % (what, empty), flush=True)
        keep_bad_file(path, what)
        return None, False
    encrypted = isinstance(body, dict) and body.get("version") == 2 and isinstance(body.get("encrypted"), str)
    if encrypted:
        text = open_text(body["encrypted"], data_key, label)
        if text is None:
            print("board: cannot unlock the %s file (wrong or missing data key); "
                  "starting with %s" % (what, empty), flush=True)
            keep_bad_file(path, what)
            return None, False
        body = json_loads(text)
        if body is None:
            print("board: the %s file has an unknown shape; starting with %s" % (what, empty),
                  flush=True)
            keep_bad_file(path, what)
            return None, False
    return body, encrypted

SAVE_LOG_EVERY = 60.0
_SAVE_LOG_AT = {}

def log_save_failure(key, message, now=None):
    now = time.monotonic() if now is None else float(now)
    last = _SAVE_LOG_AT.get(key)
    if last is not None and now - last < SAVE_LOG_EVERY:
        return False
    if len(_SAVE_LOG_AT) >= 64 and key not in _SAVE_LOG_AT:
        _SAVE_LOG_AT.clear()
    _SAVE_LOG_AT[key] = now
    print(message, flush=True)
    return True

def write_sealed_file(path, data_key, label, what, build):
    if not path:
        return False
    save_key = ("save", what, str(path))
    if not data_key:
        log_save_failure(save_key,
                         "board: cannot save the %s file (no data key); not writing plaintext" % what)
        return False
    try:
        base = build()
        raw = json.dumps(base, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        sealed = seal_text(raw, data_key, label)
        if not sealed:
            raise ValueError("empty sealed data")
        data = {"version": 2, "encrypted": sealed}
    except (TypeError, ValueError, UnicodeError) as error:
        log_save_failure(save_key, "board: cannot encode the %s file (%s)" % (what, error))
        return False
    folder = os.path.dirname(os.path.abspath(path))
    try:
        if folder:
            os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=os.path.basename(path) + ".tmp.", dir=folder or ".")
    except OSError as error:
        log_save_failure(save_key, "board: cannot save the %s file (%s)" % (what, error))
        return False
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
        os.replace(tmp, path)
        return True
    except (OSError, TypeError, ValueError, UnicodeError) as error:
        log_save_failure(save_key, "board: cannot save the %s file (%s)" % (what, error))
        try:
            os.unlink(tmp)
        except OSError:
            pass
        return False

def load_ranks(path, data_key=""):
    body, encrypted = read_sealed_file(path, data_key, RANKS_LABEL, "ranks", "no saved ranks")
    if body is None:
        return {}
    if (not isinstance(body, dict) or body.get("version") not in (1, 2)
            or not isinstance(body.get("players"), dict)):
        print("board: the ranks file has an unknown shape; starting with no saved ranks", flush=True)
        keep_bad_file(path, "ranks")
        return {}
    ranks = {}
    for entry_id, raw in body["players"].items():
        if not isinstance(entry_id, str) or not isinstance(raw, dict):
            continue
        key = None
        want_hardcore = None
        if ":" in entry_id:
            user_id, _, mode = entry_id.partition(":")
            if not ascii_id(user_id) or mode not in ("s", "h"):
                continue
            key = entry_id
            want_hardcore = mode == "h"
        else:
            if not ascii_id(entry_id):
                continue
        if any(isinstance(raw.get(key_name), float) and not math.isfinite(raw.get(key_name))
               for key_name in ("level", "paragon", "last_seen", "season",
                                "rift_best", "rift_last")):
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
        rec = {"name": name, "class": cls, "level": level, "paragon": paragon,
               "hardcore": hardcore, "last_seen": int(last_seen)}
        season = clean_number(raw.get("season"), 1000)
        if season:
            rec["season"] = season
        rift_best = clean_number(raw.get("rift_best"), 150)
        rift_last = clean_number(raw.get("rift_last"), 150)
        if rift_best:
            rec["rift_best"] = max(rift_best, rift_last)
        if rift_last:
            rec["rift_last"] = rift_last
        ranks[key] = rec
    trim_ranks(ranks)
    if (not encrypted or body.get("version") == 1) and data_key:
        save_ranks(ranks, path, data_key)
    return ranks

def save_ranks(ranks, path, data_key=""):
    return write_sealed_file(
        path, data_key, RANKS_LABEL, "ranks",
        lambda: {"version": 2, "players": {key: dict(rec) for key, rec in sorted(ranks.items())}})

def privacy_path(state_path):
    if not state_path:
        return ""
    root, ext = os.path.splitext(state_path)
    return root + ".privacy" + (ext or ".json")

def load_privacy_state(path, data_key=""):
    body, encrypted = read_sealed_file(path, data_key, PRIVACY_LABEL, "privacy", "no hidden members")
    if body is None:
        return set(), set()
    if not isinstance(body, dict) or body.get("version") != 1:
        print("board: the privacy file has an unknown shape; starting with no hidden members", flush=True)
        keep_bad_file(path, "privacy")
        return set(), set()
    hidden = set()
    sheet_hidden = set()
    for entry in as_list(body.get("hidden"))[:PRIVACY_MAX]:
        if isinstance(entry, str) and ascii_id(entry):
            hidden.add(entry)
    for entry in as_list(body.get("sheet_hidden"))[:PRIVACY_MAX]:
        if isinstance(entry, str) and ascii_id(entry):
            sheet_hidden.add(entry)
    if not encrypted and data_key:
        save_privacy(hidden, path, data_key, sheet_hidden)
    return hidden, sheet_hidden

def load_privacy(path, data_key=""):
    hidden, _sheet_hidden = load_privacy_state(path, data_key)
    return hidden

def save_privacy(hidden, path, data_key="", sheet_hidden=None):
    hidden = hidden or set()
    sheet_hidden = sheet_hidden or set()
    if len(hidden) > PRIVACY_MAX or len(sheet_hidden) > PRIVACY_MAX:
        print("board: cannot save the privacy file (over %d members)" % PRIVACY_MAX, flush=True)
        return False
    return write_sealed_file(
        path, data_key, PRIVACY_LABEL, "privacy",
        lambda: {"version": 1, "hidden": sorted(hidden),
                 "sheet_hidden": sorted(sheet_hidden)})

def forget_ranks(ranks, user_id):
    user_id = ascii_id(user_id)
    if not user_id or not isinstance(ranks, dict):
        return False
    remove = [key for key in ranks if str(key).split(":", 1)[0] == user_id]
    for key in remove:
        del ranks[key]
    return bool(remove)

def update_ranks(ranks, user_id, name, card, now=None, sheet=None):
    user_id = ascii_id(user_id)
    if not user_id or card is None:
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
    if isinstance(old, dict):
        if old.get("season"):
            rec["season"] = int(old["season"])
        if old.get("rift_best"):
            rec["rift_best"] = int(old["rift_best"])
        if old.get("rift_last"):
            rec["rift_last"] = int(old["rift_last"])
    if sheet is not None and sheet.get("v") == 2:
        season = clean_opt_number(sheet.get("season"), 1000)
        if season:
            rec["season"] = season
        tier = clean_opt_number(sheet.get("rift_tier"), 150) or 0
        if tier:
            rec["rift_best"] = max(tier, int(rec.get("rift_best") or 0))
            rec["rift_last"] = tier
    rift = min(max(int(facts.get("rift") or 0), 0), 150)
    if rift:
        rec["rift_best"] = max(rift, int(rec.get("rift_best") or 0))
        rec["rift_last"] = rift
    changed = old is None or any(old.get(key_name) != rec.get(key_name)
                                 for key_name in ("name", "class", "level", "paragon", "hardcore",
                                                  "season", "rift_best", "rift_last"))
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

def update_rank_season(ranks, user_id, sheet, name="", now=None):
    user_id = ascii_id(user_id)
    if not user_id or not isinstance(ranks, dict) or not isinstance(sheet, dict):
        return False
    if sheet.get("v") != 2:
        return False
    hardcore = sheet.get("hardcore") is True
    key = "%s:%s" % (user_id, "h" if hardcore else "s")
    rec = ranks.get(key)
    changed = False
    if not isinstance(rec, dict):
        shown = clean_text(name, 40)
        cls = class_name(str(sheet.get("class") or "")) or ""
        level = min(clean_opt_number(sheet.get("level"), 100) or 0, 100)
        paragon = min(clean_opt_number(sheet.get("paragon"), 20000) or 0, 1000000)
        if not shown or not (cls or level or paragon or hardcore):
            return False
        now = time.time() if now is None else float(now)
        rec = {"name": shown, "class": cls, "level": level, "paragon": paragon,
               "hardcore": hardcore, "last_seen": int(now)}
        ranks[key] = rec
        changed = True
    season = clean_opt_number(sheet.get("season"), 1000)
    if season and rec.get("season") != season:
        rec["season"] = season
        changed = True
    tier = clean_opt_number(sheet.get("rift_tier"), 150) or 0
    if tier:
        if tier > int(rec.get("rift_best") or 0):
            rec["rift_best"] = tier
            changed = True
        if int(rec.get("rift_last") or 0) != tier:
            rec["rift_last"] = tier
            changed = True
    return changed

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

def ranks_text(ranks, hardcore=False, hidden=None, wanted_class="", sort="paragon", season=0,
               now=None):
    now = time.time() if now is None else float(now)
    word = "hardcore" if hardcore else "softcore"
    wanted = class_name(wanted_class) or clean_text(wanted_class, 40)
    want_season = clean_opt_number(season, 1000) or 0
    sort = "rift" if sort == "rift" else "paragon"
    title = "Diablo III — %s ranks" % word.capitalize()
    if wanted:
        title += " · %s" % wanted
    if want_season:
        title += " · Season %d" % want_season
    if sort == "rift":
        title += " · by Greater Rift"
    empty = "no %s players saved yet." % word
    if want_season:
        empty = "no season %d %s players saved yet." % (want_season, word)
    hidden = hidden or set()
    rows = [rec for key, rec in (ranks or {}).items()
            if bool(rec.get("hardcore")) == hardcore
            and str(key).split(":", 1)[0] not in hidden
            and (not wanted or rec.get("class") == wanted)
            and (not want_season or int(rec.get("season") or 0) == want_season)]
    if sort == "rift":
        rows.sort(key=lambda rec: (-int(rec.get("rift_best") or 0), -int(rec.get("paragon") or 0),
                                   -int(rec.get("level") or 0),
                                   str(rec.get("name") or "").lower()))
    else:
        rows.sort(key=lambda rec: (-int(rec.get("paragon") or 0), -int(rec.get("level") or 0),
                                   str(rec.get("name") or "").lower()))

    def row_line(at, rec):
        line = "%d. **%s** — %s · LVL %d · Paragon %d" % (
            at, rec.get("name") or "?", rec.get("class") or "?", int(rec.get("level") or 0),
            int(rec.get("paragon") or 0))
        if rec.get("season"):
            line += " · S%d" % int(rec["season"])
        if rec.get("rift_best"):
            line += " · GR %d" % int(rec["rift_best"])
        seen = int(rec.get("last_seen") or 0)
        if seen > 0:
            line += " · last seen %s ago" % duration(max(0, int(now) - seen))
        return line

    lines = [row_line(at, rec) for at, rec in enumerate(rows, 1)]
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

def week_key(now=None):
    when = time.time() if now is None else float(now)
    day = datetime.datetime.fromtimestamp(when, datetime.timezone.utc)
    monday = day - datetime.timedelta(days=day.weekday())
    return monday.strftime("%Y-%m-%d")

def sessions_path(state_path):
    if not state_path:
        return ""
    root, ext = os.path.splitext(state_path)
    return root + ".sessions" + (ext or ".json")

def trim_sessions(sessions, limit=SESSIONS_MAX):
    return trim_records(sessions, limit)

def load_sessions(path, data_key=""):
    body, encrypted = read_sealed_file(path, data_key, SESSIONS_LABEL, "sessions",
                                       "no session totals")
    if body is None:
        return {}
    if (not isinstance(body, dict) or body.get("version") != 1
            or not isinstance(body.get("players"), dict)):
        print("board: the sessions file has an unknown shape; starting with no session totals",
              flush=True)
        keep_bad_file(path, "sessions")
        return {}
    sessions = {}
    for user_id, raw in body["players"].items():
        if not isinstance(user_id, str) or not ascii_id(user_id) or not isinstance(raw, dict):
            continue
        week = raw.get("week")
        if not isinstance(week, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", week):
            week = ""
        if any(isinstance(raw.get(key), float) and not math.isfinite(raw.get(key))
               for key in ("monsters", "elites", "gold", "last_seen")):
            continue
        rec = {"week": week,
               "monsters": clean_number(raw.get("monsters"), 1 << 50),
               "elites": clean_number(raw.get("elites"), 1 << 50),
               "gold": clean_number(raw.get("gold"), 1 << 50),
               "last_seen": clean_number(raw.get("last_seen"), 1 << 40)}
        sessions[user_id] = rec
    trim_sessions(sessions)
    if not encrypted and data_key:
        save_sessions(sessions, path, data_key)
    return sessions

def save_sessions(sessions, path, data_key=""):
    return write_sealed_file(
        path, data_key, SESSIONS_LABEL, "sessions",
        lambda: {"version": 1, "players": {key: dict(rec)
                                           for key, rec in sorted((sessions or {}).items())}})

def forget_sessions(sessions, user_id):
    user_id = ascii_id(user_id)
    if not user_id or not isinstance(sessions, dict):
        return False
    return sessions.pop(user_id, None) is not None

def note_session_sheet(sheet, live, weekly, now=None):
    if not isinstance(sheet, dict) or sheet.get("v") != 2:
        return False
    user = sheet.get("user")
    if not user:
        return False
    now = time.time() if now is None else float(now)
    old = live.get(user) if isinstance(live, dict) else None
    counts_in = sheet.get("session")
    incoming = {}
    if isinstance(counts_in, dict):
        for key in ("monsters", "elites", "gold"):
            if key in counts_in:
                incoming[key] = clean_number(counts_in.get(key), 1 << 50)
    hero = sheet.get("hero") or ""
    old_counts = (old.get("counts") if isinstance(old, dict) else None) or {}
    if not isinstance(old_counts, dict):
        old_counts = {}
    expired = old is None or now - float(old.get("sheet_at") or 0) > SHEET_LIFE
    changed_hero = old is not None and old.get("hero") != hero
    reset = old is not None and any(
        key in incoming and key in old_counts and incoming[key] < int(old_counts[key] or 0)
        for key in incoming)
    keep_old = old is not None and not expired and not changed_hero and not reset
    counts = dict(old_counts) if keep_old else {}
    counts.update(incoming)
    if isinstance(live, dict):
        started = now if not keep_old else old.get("started_at", now)
        live[user] = {"hero": hero, "started_at": float(started), "sheet_at": now,
                      "counts": dict(counts)}
        if len(live) > SESSIONS_LIVE_MAX:
            for drop in sorted(live, key=lambda one: float(live[one].get("sheet_at") or 0))[
                    :len(live) - SESSIONS_LIVE_MAX]:
                live.pop(drop, None)
    changed = False
    if isinstance(weekly, dict) and counts:
        week = week_key(now)
        rec = weekly.get(user)
        if not isinstance(rec, dict) or rec.get("week") != week:
            rec = {"week": week, "monsters": 0, "elites": 0, "gold": 0, "last_seen": int(now)}
            weekly[user] = rec
            changed = True
        prev = old_counts if keep_old else {}
        for key, value in counts.items():
            before = int(prev.get(key) or 0)
            add = value - before if value >= before else value
            if add > 0:
                rec[key] = int(rec.get(key) or 0) + int(add)
                changed = True
        rec["last_seen"] = int(now)
        trim_sessions(weekly)
    return changed

def session_text(players, members, guild_id, user_id, app=DEFAULT_APP, sheet=None,
                 live=None, weekly=None, hidden=None, sheet_hidden=None, now=None):
    mark = MARK["session"]
    name, _card, here = member_card(players, members, guild_id, user_id, app)
    if str(user_id) in (hidden or set()):
        return _private_member(mark, name, hidden, user_id)
    if not here:
        return "%s **%s** — is not in this server." % (mark, name)
    if str(user_id) in (sheet_hidden or set()):
        return "%s **%s** — keeps sheet data private." % (mark, name)
    title = "Diablo III — %s — session" % name
    if sheet and sheet.get("hero"):
        title = "Diablo III — %s (%s) — session" % (name, sheet["hero"])
    if not sheet:
        return panel(mark, title, [], empty="no fresh sheet from the mod yet.")
    now = time.time() if now is None else float(now)
    rows = []
    if sheet.get("v") == 2:
        hero = []
        if sheet.get("class"):
            hero.append(sheet["class"])
        if sheet.get("level"):
            hero.append("LVL %d" % sheet["level"])
        if sheet.get("paragon"):
            hero.append("Paragon %d" % sheet["paragon"])
        if sheet.get("hardcore"):
            hero.append("Hardcore")
        if sheet.get("season"):
            hero.append("Season %d" % sheet["season"])
        if hero:
            rows.append("**Hero** — " + " · ".join(hero))
    if sheet.get("played_seconds"):
        rows.append("**Hero play time** — %s" % duration(sheet["played_seconds"]))
    held_live = (live or {}).get(str(user_id)) if isinstance(live, dict) else None
    if isinstance(held_live, dict) and held_live.get("started_at"):
        seen_for = max(0, int(now - float(held_live.get("started_at") or now)))
        rows.append("**Watched this session** — %s" % duration(seen_for))
    session = sheet.get("session") or {}
    bits = []
    if "monsters" in session:
        bits.append("%d monsters" % int(session["monsters"]))
    if "elites" in session:
        bits.append("%d elites" % int(session["elites"]))
    if "gold" in session:
        bits.append("%s gold" % short_number(int(session["gold"])))
    if bits:
        rows.append("**Session** — " + " · ".join(bits))
    currency = sheet.get("currency") or {}
    bits = []
    if "gold" in currency:
        bits.append("Gold %s" % short_number(int(currency["gold"])))
    if "blood_shards" in currency:
        bits.append("Blood shards %s" % short_number(int(currency["blood_shards"])))
    if bits:
        rows.append("**Currency** — " + " · ".join(bits))
    rec = (weekly or {}).get(str(user_id)) if isinstance(weekly, dict) else None
    if isinstance(rec, dict) and rec.get("week") == week_key(now):
        week_bits = ["%d monsters" % int(rec.get("monsters") or 0),
                     "%d elites" % int(rec.get("elites") or 0),
                     "%s gold" % short_number(int(rec.get("gold") or 0))]
        rows.append("**This week** — " + " · ".join(week_bits))
    return panel(mark, title, rows, empty="no session data in the newest sheet yet.",
                 note="Weekly totals start Monday 00:00 UTC. Party names are never kept.")

def clean_lfg(state, now=None):
    now = time.time() if now is None else float(now)
    if not isinstance(state, dict):
        return
    lfg = state.get("lfg") if isinstance(state.get("lfg"), dict) else {}
    for guild_id in list(lfg):
        reqs = lfg.get(guild_id)
        if not isinstance(reqs, dict):
            lfg.pop(guild_id, None)
            continue
        for user_id in list(reqs):
            rec = reqs[user_id]
            if not isinstance(rec, dict) or float(rec.get("expires") or 0) <= now:
                reqs.pop(user_id, None)
        if not reqs:
            lfg.pop(guild_id, None)
    state["lfg"] = lfg
    shares = state.get("host_shares") if isinstance(state.get("host_shares"), dict) else {}
    sessions = state.get("sessions") if isinstance(state.get("sessions"), dict) else {}
    codes = state.get("host_codes") if isinstance(state.get("host_codes"), dict) else {}
    for session_id in list(shares):
        share = shares[session_id]
        if not isinstance(share, dict):
            shares.pop(session_id, None)
            continue
        code = share.get("code") or ""
        entry = codes.get(code) if code else None
        if (float(share.get("expires") or 0) <= now or session_id not in sessions
                or not isinstance(entry, dict) or entry.get("session") != session_id
                or float(entry.get("expires") or 0) <= now):
            shares.pop(session_id, None)
    state["host_shares"] = shares

def forget_lfg(state, user_id):
    if not isinstance(state, dict) or not user_id:
        return
    lfg = state.get("lfg") if isinstance(state.get("lfg"), dict) else {}
    for reqs in lfg.values():
        if isinstance(reqs, dict):
            reqs.pop(user_id, None)
    state["lfg"] = lfg
    owner = owner_tag(user_id)
    shares = state.get("host_shares") if isinstance(state.get("host_shares"), dict) else {}
    for session_id in [sid for sid, share in shares.items()
                       if isinstance(share, dict) and share.get("owner") == owner]:
        shares.pop(session_id, None)
    state["host_shares"] = shares

def lfg_text(host_state, guild_id, app=DEFAULT_APP, hidden=None, wanted_class="", mode="",
             min_tier=0, now=None, note="", players=None):
    mark = MARK["lfg"]
    now = time.time() if now is None else float(now)
    clean_lfg(host_state, now)
    hidden = hidden or set()
    hidden_owners = {owner_tag(uid) for uid in hidden}
    live_now = set()
    if isinstance(players, dict):
        for guild_players in players.values():
            if not isinstance(guild_players, dict):
                continue
            for uid, (_name, presence) in guild_players.items():
                if str(uid) not in hidden and card_of(presence, app) is not None:
                    live_now.add(str(uid))
    wanted = class_name(wanted_class) or clean_text(wanted_class, 40)
    parts = []
    if wanted:
        parts.append(wanted)
    if mode in ("hardcore", "softcore"):
        parts.append(mode)
    if min_tier:
        parts.append("GR %d+" % min_tier)
    title = "Looking for group" + (" (%s)" % " · ".join(parts) if parts else "")
    rows = []
    host_lines = []
    for session_id, share in sorted((host_state.get("host_shares") or {}).items()):
        if not isinstance(share, dict) or str(share.get("guild_id") or "") != str(guild_id):
            continue
        if share.get("owner") in hidden_owners:
            continue
        host_session = open_host_session(host_state, (host_state.get("sessions") or {}).get(session_id))
        if host_session is None or not host_session.get("invites", True):
            continue
        until = max(0, int(float(share.get("expires") or now) - now))
        host_lines.append("**%s** — Join code `%s` · expires in %s · use `/join code: %s`"
                          % (host_session.get("name") or "?", share.get("code") or "?",
                             duration(until), share.get("code") or "?"))
    if host_lines:
        rows.append("**Shared servers**")
        rows.extend(host_lines)
    req_lines = []
    reqs = ((host_state.get("lfg") or {}).get(str(guild_id)) or {})
    for user_id, rec in reqs.items():
        if not isinstance(rec, dict) or str(user_id) in hidden:
            continue
        if wanted and rec.get("class") != wanted:
            continue
        if mode in ("hardcore", "softcore") and rec.get("mode") != mode:
            continue
        if min_tier and int(rec.get("tier") or 0) < min_tier:
            continue
        bits = []
        if rec.get("class"):
            bits.append(rec["class"])
        if rec.get("mode"):
            bits.append(rec["mode"])
        if rec.get("tier"):
            bits.append("GR %d" % int(rec["tier"]))
        if rec.get("note"):
            bits.append(rec["note"])
        until = max(0, int(float(rec.get("expires") or now) - now))
        line = "**%s**" % (rec.get("name") or "?")
        if bits:
            line += " — " + " · ".join(bits)
        if str(user_id) in live_now:
            line += " · in game now"
        line += " (expires in %s)" % duration(until)
        req_lines.append(line)
    if req_lines:
        rows.append("**Players looking**")
        rows.extend(req_lines)
    return panel(mark, title, rows, empty="no one is looking for a group right now.", note=note)

def help_menu_components():
    options = [{"label": "/" + name, "value": name, "description": HELP[name][0][:100]}
               for name in NAMES]
    return [{"type": 1, "components": [{
        "type": 3, "custom_id": HELP_MENU_ID, "placeholder": "Pick a command",
        "min_values": 1, "max_values": 1, "options": options}]}]

def help_back_components():
    return [{"type": 1, "components": [{
        "type": 2, "style": 2, "label": "Back to list", "custom_id": HELP_BACK_ID}]}]

def diagnose_text(players, members, guild_id, user_id, app=DEFAULT_APP, sheets=None,
                  hidden=None, sheet_hidden=None, ranks=None, service=None, storage_key=""):
    mark = MARK["diagnose"]
    now = time.time()
    hidden = hidden or set()
    sheet_hidden = sheet_hidden or set()
    service = service if isinstance(service, dict) else {}
    name, card, here = member_card(players, members, guild_id, user_id, app)
    lines = ["%s **D3RPC diagnosis**" % mark, "",
             "Build: `%s` · up %s" % (BUILD, duration(time.monotonic() - STARTED))]
    if user_id in hidden:
        lines.append("Privacy: hidden from all bot answers.")
    elif user_id in sheet_hidden:
        lines.append("Privacy: card visible; sheet data hidden.")
    else:
        lines.append("Privacy: card and sheet visible.")
    if user_id in hidden:
        lines.append("Card: hidden by /privacy.")
    elif card is not None:
        details = _card_text(card, "details")
        state = _card_text(card, "state")
        lines.append("Card: seen — %s / %s" % (details or "?", state or "?"))
    elif here:
        lines.append("Card: not seen (member is here).")
    else:
        lines.append("Card: not seen in this server yet.")
    last_rank = 0
    if isinstance(ranks, dict):
        for key, rec in ranks.items():
            if str(key).split(":", 1)[0] == str(user_id) and isinstance(rec, dict):
                last_rank = max(last_rank, int(rec.get("last_seen") or 0))
    if last_rank:
        lines.append("Last saved card update: %s ago." % duration(max(0, int(now - last_rank))))
    sheet_state = ""
    if user_id in hidden:
        lines.append("Sheet: hidden by /privacy.")
    elif user_id in sheet_hidden:
        lines.append("Sheet: hidden by /privacy scope: sheet.")
    else:
        held = (sheets or {}).get(str(user_id))
        if held is None:
            lines.append("Sheet: none received yet.")
            sheet_state = "none"
        else:
            at, sheet = held
            age = max(0, int(now - at))
            fresh = age <= SHEET_LIFE
            version = sheet.get("v") or 1
            items = len(sheet.get("items") or [])
            lines.append("Sheet: %s · v%s · %d item%s · %s old." % (
                "fresh" if fresh else "expired", version, items,
                "" if items == 1 else "s", duration(age)))
            sheet_state = "fresh" if fresh else "expired"
    lines += ["", "Services:",
              "• Sheet endpoint: %s" % ("on" if service.get("sheet") else "off"),
              "• Host routes: %s" % ("on" if service.get("host") else "off"),
              "• Saved data encryption: %s" % (
                  "on" if service.get("encrypted", bool(storage_key)) else "off")]
    tips = []
    if user_id in hidden:
        tips.append("Run `/privacy action: show` to be visible again.")
    if user_id in sheet_hidden:
        tips.append("Run `/privacy action: show scope: sheet` to send sheet data again.")
    if card is None and user_id not in hidden:
        tips.append("If you are in the game: check Discord is running, Discord presence is on, "
                    "Private presence is off, and Hide in menus is off.")
    if user_id not in hidden and user_id not in sheet_hidden and sheet_state != "fresh":
        if not service.get("sheet"):
            tips.append("The bot has no sheet endpoint configured; check sheet_port and sheet_key.")
        tips.append("If the mod should send a sheet: check sheet_url, sheet_key and sheet_enabled "
                    "in mods.txt.")
    if not tips:
        tips.append("No action needed.")
    lines += ["", "Next steps: "] + ["• " + tip for tip in tips]
    lines += ["", "For the game log, run tools/doctor.sh (Windows: tools\\doctor.cmd)."]
    return cut(lines)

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
    if sheet.get("rift_tier"):
        line = "Greater Rift %d" % sheet["rift_tier"]
        if "rift_progress" in sheet:
            line += " (%d%%)" % sheet["rift_progress"]
        parts.append(line)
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

def player_text(players, members, guild_id, user_id, app=DEFAULT_APP, sheet=None, sheet_age="",
                sheet_private=False, ranks=None, now=None):
    mark = MARK["player"]
    name, card, here = member_card(players, members, guild_id, user_id, app)
    if card is None:
        rec = saved_rank_of(ranks, user_id)
        if rec is not None:
            shown = name if name and name != "?" else (rec.get("name") or "?")
            rows = saved_rank_rows(rec, now)
            if not here:
                rows.append("**Server** — not in this server now")
            note = ("Their sheet data is private." if sheet_private else
                    "No live Discord card. Saved rank record only; no fresh sheet.")
            return panel(mark, "Diablo III — %s" % shown, rows, note=note)
        if here:
            return "%s **%s** — is here, but not playing Diablo III now." % (mark, name)
        if name == "?":
            return "%s That member — is not in this server." % mark
        return "%s **%s** — is not in this server." % (mark, name)
    title = "Diablo III — %s" % name
    if sheet and sheet.get("hero"):
        title = "%s (%s)" % (title, sheet["hero"])
    note = ("Their sheet data is private." if sheet_private else
            ("" if sheet else
             "No gear and no stats yet: the mod has not sent a sheet. "
             "A Discord card has no room for them."))
    rows = sheet_rows(card, sheet)
    if not rows:
        answer = panel(mark, title, [], "the card carries no text yet.")
        answer += "\n\n_%s_" % note if note else ""
        if sheet_age:
            answer += "\n\n_%s_" % sheet_age
        return answer
    answer = panel(mark, title, rows, note=note)
    if sheet_age:
        answer += "\n\n_%s_" % sheet_age
    return answer

def player_embed(players, members, guild_id, user_id, app=DEFAULT_APP, sheet=None, base_url="",
                 sheet_age="", sheet_private=False):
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
        if sheet_private:
            note = "Their sheet data is private."
        else:
            note = ("No gear and no stats yet: the mod has not sent a sheet. "
                    "A Discord card has no room for them.")
            if not fields:
                note = "The card carries no text yet. " + note
        embed["footer"] = {"text": note}
    if sheet_age:
        footer = as_dict(embed.get("footer")).get("text") or ""
        text = (footer + " · " + sheet_age) if footer else sheet_age
        embed["footer"] = {"text": _clip(text, 2048)}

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

def presence_text(players, app=DEFAULT_APP, skip_id=None, sheets=None, now=None, hidden=None,
                  sheet_hidden=None, detail=True):
    mark = MARK["presence"]
    hidden = hidden or set()
    lines = []
    for user_id, (name, presence) in sorted(players.items(), key=lambda kv: kv[1][0].lower()):
        if (skip_id and user_id == skip_id) or str(user_id) in hidden:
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
            elif not detail:
                count = len(activities)
                lines.append("%s **%s** — %s · no card · %d other activit%s" % (
                    mark, name, status, count, "y" if count == 1 else "ies"))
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
            if str(user_id) in (sheet_hidden or set()):
                lines.append("   sheet: private")
            else:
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
    data = {"allowed_mentions": {"parse": []}}
    if text:
        data["content"] = text
    if embed is not None:
        data["embeds"] = [embed]
    if private:
        data["flags"] = 64
    return {"type": 4, "data": data}

def component_reply(text, components=None, update=False, private=False):
    data = {"allowed_mentions": {"parse": []}, "content": text or ""}
    if components is not None:
        data["components"] = components
    if update:
        return {"type": 7, "data": data}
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

async def answer(session, api, interaction, content, private, embed=None, components=None,
                 update=False):
    if not isinstance(interaction, dict):
        return
    url = "%s/interactions/%s/%s/callback" % (api, interaction.get("id"), interaction.get("token"))
    if update:
        payload = component_reply(content, components, update=True)
    else:
        payload = command_reply(content, private, embed)
        if components is not None:
            payload["data"]["components"] = components
    try:
        async with session.post(url, json=payload) as reply:
            if reply.status not in (200, 204):
                print("board: the answer failed: %s %s" % (reply.status, await reply.text()),
                      flush=True)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as error:
        print("board: the answer failed: %s" % error, flush=True)

async def acknowledge(session, api, interaction):
    if not isinstance(interaction, dict):
        return
    url = "%s/interactions/%s/%s/callback" % (api, interaction.get("id"), interaction.get("token"))
    try:
        async with session.post(url, json={"type": 6}) as reply:
            if reply.status not in (200, 204):
                print("board: the component answer failed: %s %s" % (reply.status, await reply.text()),
                      flush=True)
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as error:
        print("board: the component answer failed: %s" % error, flush=True)

def key_ok(key, sent):
    if isinstance(key, str):
        keys = [key] if key else []
    elif isinstance(key, (list, tuple)):
        keys = [one for one in key if isinstance(one, str) and one]
    else:
        return False
    if not keys or not isinstance(sent, str):
        return False
    try:
        sent_bytes = sent.encode("utf-8")
    except UnicodeEncodeError:
        return False
    ok = False
    for one in keys:
        try:
            ok = hmac.compare_digest(sent_bytes, one.encode("utf-8")) or ok
        except UnicodeEncodeError:
            continue
    return ok

def config_keys(cfg):
    keys = []
    for name in ("sheet_key", "sheet_keys"):
        raw = setting(cfg, name, "")
        for part in raw.replace("\n", ",").split(","):
            part = part.strip()
            if part and part not in keys:
                keys.append(part)
    return keys

def board_data_key(cfg):
    explicit = setting(cfg, "data_key", "")
    if explicit:
        return explicit
    return setting(cfg, "token", "")

def state_key_warning(cfg):
    if setting(cfg, "data_key", ""):
        return ""
    if not setting(cfg, "token", ""):
        return ""
    return ("board: saved files use the Discord token as their key; a token reset makes "
            "them unreadable. Set BOARD_DATA_KEY (data_key in bot.txt) before the first "
            "save; a later key change resets saved files.")

def sign_sheet(key, timestamp, body):
    if isinstance(body, str):
        body = body.encode("utf-8")
    message = str(int(timestamp)).encode("ascii") + b"\n" + body
    return hmac.new(key.encode("utf-8"), message, hashlib.sha256).hexdigest()

def signature_ok(keys, headers, raw, now=None):
    signature = headers.get(SHEET_SIGNATURE_HEADER) if headers else None
    stamp = headers.get(SHEET_TIME_HEADER) if headers else None
    if not signature and not stamp:
        return True
    if not signature or not stamp:
        return False
    try:
        when = int(stamp)
    except (TypeError, ValueError):
        return False
    current = time.time() if now is None else float(now)
    if abs(current - when) > SHEET_CLOCK_SKEW:
        return False
    if isinstance(keys, str):
        keys = [keys] if keys else []
    signature = str(signature).strip().lower()
    if not keys or not raw:
        return False
    for key in keys:
        if not isinstance(key, str) or not key:
            continue
        try:
            expected = sign_sheet(key, when, raw)
        except UnicodeEncodeError:
            continue
        if hmac.compare_digest(signature, expected):
            return True
    return False

def sign_host(key, timestamp, body):
    return sign_sheet(key, timestamp, body)

def host_signature_ok(key, headers, raw, now=None):
    signature = headers.get(HOST_SIGNATURE_HEADER) if headers else None
    stamp = headers.get(HOST_TIME_HEADER) if headers else None
    if not signature or not stamp or not key:
        return False
    try:
        when = int(stamp)
    except (TypeError, ValueError):
        return False
    current = time.time() if now is None else float(now)
    if abs(current - when) > SHEET_CLOCK_SKEW:
        return False
    if isinstance(raw, str):
        raw = raw.encode("utf-8")
    if not raw:
        return False
    try:
        expected = sign_host(key, when, raw)
    except UnicodeEncodeError:
        return False
    return hmac.compare_digest(str(signature).strip().lower(), expected)

def host_auth_ok(key, headers, raw, now=None):
    if not headers or headers.get("X-Sheet-Key"):
        return False
    if not key_ok(key, headers.get(HOST_KEY_HEADER)):
        return False
    return host_signature_ok(key, headers, raw, now)

def new_host_state(session_timeout=HOST_SESSION, invites=True, host_key="", passcode=False):
    return {"sessions": {}, "host_codes": {}, "guest_codes": {}, "expired_codes": {},
            "session_timeout": int(session_timeout), "invites": bool(invites),
            "allow_passcode": bool(passcode), "host_key": host_key or "",
            "lfg": {}, "host_shares": {}}

def host_code(length=6):
    return "".join(secrets.choice(HOST_ALPHABET) for _ in range(length))

def new_host_code(taken, length=6):
    for _ in range(64):
        code = host_code(length)
        if code not in taken:
            return code
    return host_code(length + 2)

def seal_host_session(state, data):
    raw = json.dumps(data, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return seal_text(raw, state.get("host_key") or "", HOST_SESSION_LABEL)

def open_host_session(state, entry):
    if not isinstance(entry, dict):
        return None
    if isinstance(entry.get("sealed"), str):
        text = open_text(entry["sealed"], state.get("host_key") or "", HOST_SESSION_LABEL)
        if text is None:
            return None
        data = json_loads(text)
        if not isinstance(data, dict):
            return None
        data["started"] = entry.get("started", data.get("started", 0))
        data["last"] = entry.get("last", data.get("last", 0))
        return data
    return dict(entry)

def put_host_session(state, session_id, data):
    now = time.time()
    data = dict(data)
    data.setdefault("started", now)
    data.setdefault("last", now)
    state["sessions"][session_id] = {
        "sealed": seal_host_session(state, data),
        "started": data["started"], "last": data["last"],
    }
    return data

def delete_host_session(state, session_id, why):
    session = state["sessions"].pop(session_id, None)
    if isinstance(state.get("host_shares"), dict):
        state["host_shares"].pop(session_id, None)
    if session is None:
        return None
    for code in [c for c, e in state["host_codes"].items() if e.get("session") == session_id]:
        state["host_codes"].pop(code, None)
        if why in ("expired", "stopped", "replaced"):
            state.setdefault("expired_codes", {})[code] = time.time() + HOST_CODE_LIFE
    for code in [c for c, e in state["guest_codes"].items() if e.get("session") == session_id]:
        state["guest_codes"].pop(code, None)
        if why in ("expired", "stopped", "replaced"):
            state.setdefault("expired_codes", {})[code] = time.time() + HOST_CODE_LIFE
    print("board: host session %s %s" % (session_id, why), flush=True)
    return session

def host_cleanup(state, now=None):
    now = time.time() if now is None else float(now)
    timeout = state.get("session_timeout", HOST_SESSION)
    expired = state.setdefault("expired_codes", {})
    for session_id, session in list(state["sessions"].items()):
        if now - float(session.get("last", 0)) > timeout:
            delete_host_session(state, session_id, "expired")
    for code, entry in list(state["host_codes"].items()):
        if float(entry.get("expires", 0)) <= now:
            state["host_codes"].pop(code, None)
            expired[code] = now + HOST_CODE_LIFE
    for code, entry in list(state["guest_codes"].items()):
        if float(entry.get("expires", 0)) <= now:
            state["guest_codes"].pop(code, None)
            expired[code] = now + HOST_CODE_LIFE
    for code, until in list(expired.items()):
        if float(until) <= now:
            expired.pop(code, None)
    clean_lfg(state, now)

def allow_rate(hits, name, limit, window=SHEET_WINDOW, now=None):
    now = time.time() if now is None else float(now)
    limit = max(1, int(limit))
    kept = [stamp for stamp in hits.get(name, []) if now - stamp < window]
    if len(kept) >= limit:
        hits[name] = kept
        return False
    kept.append(now)
    hits[name] = kept
    if len(hits) > SHEET_PLAYERS * 2:
        for key in list(hits):
            hits[key] = [stamp for stamp in hits[key] if now - stamp < window]
            if not hits[key]:
                del hits[key]
    return True

def last_header_value(raw):
    parts = [part.strip() for part in str(raw or "").split(",") if part.strip()]
    return parts[-1] if parts else ""

def site_base(proto, host):
    proto = last_header_value(proto).lower() or "https"
    host = last_header_value(host)
    if proto not in ("http", "https") or not host or len(host) > 255:
        return ""
    if not re.fullmatch(r"[A-Za-z0-9.\-:\[\]]+", host):
        return ""
    if proto == "http" and not host_is_local(host):
        return ""
    return "%s://%s" % (proto, host.rstrip("/"))

def set_public_url(site, raw):
    if site is None or site.get("base"):
        return True
    raw = (raw or "").strip().rstrip("/")
    if not raw:
        return True
    proto, _, host = raw.partition("://")
    base = site_base(proto, host)
    if not base:
        return False
    site["base"] = base
    site["fixed"] = True
    return True

def host_is_local(host):
    host = last_header_value(host).lower()
    if not host:
        return False
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]
    elif host.count(":") == 1:
        host = host.split(":", 1)[0]
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False

_TRUSTED_PROXY_CACHE = {}

def trusted_proxy_networks(value):
    raw = str(value or "").strip().lower()
    if raw in _TRUSTED_PROXY_CACHE:
        return _TRUSTED_PROXY_CACHE[raw]
    networks = []
    if raw and raw not in ("0", "-", "off", "false", "no"):
        loopback = (ipaddress.ip_network("127.0.0.0/8"), ipaddress.ip_network("::1/128"))
        for part in raw.replace("\n", ",").split(","):
            part = part.strip()
            if not part:
                continue
            if part in ("1", "on", "true", "yes", "loopback"):
                for network in loopback:
                    if network not in networks:
                        networks.append(network)
                continue
            try:
                network = ipaddress.ip_network(part, strict=False)
            except ValueError:
                continue
            if network not in networks:
                networks.append(network)
    result = tuple(networks)
    if len(_TRUSTED_PROXY_CACHE) < 32:
        _TRUSTED_PROXY_CACHE[raw] = result
    return result

def proxy_peer_trusted(remote, trusted_proxy=""):
    networks = trusted_proxy_networks(trusted_proxy)
    if not networks:
        return False
    try:
        peer = ipaddress.ip_address(str(remote or "").strip())
    except ValueError:
        return False
    return any(peer in network for network in networks)

def client_ip(request, trusted_proxy=""):
    remote = getattr(request, "remote", None) or "local"
    networks = trusted_proxy_networks(trusted_proxy)
    if not networks:
        return remote
    try:
        peer = ipaddress.ip_address(str(remote).strip())
    except ValueError:
        return remote
    if not any(peer in network for network in networks):
        return remote
    headers = getattr(request, "headers", None) or {}
    forwarded = str(headers.get("X-Forwarded-For") or "")
    trusted_left = None
    for part in reversed(forwarded.split(",")):
        part = part.strip()
        if not part:
            continue
        try:
            address = ipaddress.ip_address(part)
        except ValueError:
            continue
        if not any(address in network for network in networks):
            return str(address)
        trusted_left = str(address)
    real = str(headers.get("X-Real-IP") or "").strip()
    if real:
        try:
            return str(ipaddress.ip_address(real))
        except ValueError:
            pass
    return trusted_left or remote

def sheet_app(sheets, key="", site=None, keys=None, rate=SHEET_RATE, user_rate=SHEET_USER_RATE,
              hidden=None, host_state=None, host_join_rate=HOST_JOIN_RATE,
              host_join_user_rate=HOST_JOIN_USER_RATE, sheet_hidden=None,
              sessions_live=None, sessions_week=None, sessions_save=None, on_sheet=None,
              trusted_proxy=""):
    if keys is None:
        keys = [key] if isinstance(key, str) and key else []
    keys = [one for one in keys if isinstance(one, str) and one]
    hidden = hidden if isinstance(hidden, set) else set(hidden or ())
    sheet_hidden = sheet_hidden if isinstance(sheet_hidden, set) else set(sheet_hidden or ())
    host_state = host_state if isinstance(host_state, dict) else new_host_state()
    if "sessions" not in host_state:
        host_state.update(new_host_state())
    host_key = host_state.get("host_key") or ""
    host_invites = bool(host_state.get("invites", True))
    host_passcode = bool(host_state.get("allow_passcode", False))
    seen = set()
    here = CLASSES_DIR
    class_files = {key: os.path.join(here, key + ".png") for key in CLASS_KEYS.values()}
    ip_hits = {}
    user_hits = {}
    host_ip_hits = {}
    host_user_hits = {}
    rejected = {}

    def refuse(reason, status, headers=None):
        rejected[reason] = rejected.get(reason, 0) + 1
        count = rejected[reason]
        if count == 1 or count % 100 == 0:
            print("board: refused sheet post (%s), total %d" % (reason, count), flush=True)
        return web.json_response({"ok": False, "why": reason}, status=status, headers=headers)

    def remember(request):
        if site is None or site.get("fixed") or site.get("base"):
            return
        headers = request.headers
        host = headers.get("Host")
        proto = ""
        if proxy_peer_trusted(request.remote or "local", trusted_proxy):
            host = headers.get("X-Forwarded-Host") or host
            proto = headers.get("X-Forwarded-Proto") or ""
        if not host:
            return
        local = host_is_local(host)
        if not proto:
            proto = (request.scheme or "http") if local else "https"
        base = site_base(proto, host)
        if not base:
            return
        site["base"] = base
        site["fixed"] = True

    async def post(request):
        remote = client_ip(request, trusted_proxy)
        if not allow_rate(ip_hits, "ip:" + remote, rate):
            return refuse("rate", 429, {"Retry-After": str(SHEET_WINDOW)})
        if not key_ok(keys, request.headers.get("X-Sheet-Key")):
            return refuse("key", 403)
        try:
            raw = await request.read()
        except aiohttp.ClientError:
            return refuse("json", 400)
        if not signature_ok(keys, request.headers, raw):
            return refuse("signature", 403)
        body = json_body(raw)
        if body is None:
            return refuse("json", 400)
        if isinstance(body, dict) and body.get("clear") is True:
            user = ascii_id(body.get("user"))
            if not user:
                return refuse("sheet", 400)
            if not allow_rate(user_hits, "user:" + user, user_rate):
                return refuse("rate", 429, {"Retry-After": str(SHEET_WINDOW)})
            remember(request)
            sheets.pop(user, None)
            seen.discard(user)
            if isinstance(sessions_live, dict):
                sessions_live.pop(user, None)
            return web.json_response({"ok": True})
        sheet = sheet_of(body)
        if sheet is None:
            return refuse("sheet", 400)
        if not allow_rate(user_hits, "user:" + sheet["user"], user_rate):
            return refuse("rate", 429, {"Retry-After": str(SHEET_WINDOW)})
        if sheet["user"] in hidden or sheet["user"] in sheet_hidden:
            seen.discard(sheet["user"])
            if isinstance(sessions_live, dict):
                sessions_live.pop(sheet["user"], None)
            return web.json_response({"ok": True})
        remember(request)
        if sheet["user"] not in seen and len(seen) >= SHEET_PLAYERS:
            seen.clear()
        first = sheet["user"] not in seen
        keep_sheet(sheets, sheet)
        seen.add(sheet["user"])
        if on_sheet is not None:
            on_sheet(sheet)
        if note_session_sheet(sheet, sessions_live, sessions_week) and sessions_save is not None:
            sessions_save()
        if first:
            print("board: the first sheet: %d items" % len(sheet["items"]), flush=True)
        return web.json_response({"ok": True})

    def host_refuse(reason, status, headers=None):
        return web.json_response({"ok": False, "why": reason}, status=status, headers=headers)

    async def host_start(request):
        raw = await request.read()
        if not host_auth_ok(host_key, request.headers, raw):
            return host_refuse("key", 403)
        body = json_body(raw)
        if not isinstance(body, dict):
            return host_refuse("json", 400)
        owner = owner_of(body)
        name = clean_text(body.get("name"), 80)
        address = clean_text(body.get("address"), 300)
        port = body.get("port")
        key = clean_text(body.get("key"), 200)
        fingerprint = clean_text(body.get("fingerprint"), 100)
        if not owner or not name or not address or not key or not fingerprint:
            return host_refuse("body", 400)
        if (len(address.encode("utf-8")) > 255 or len(key.encode("utf-8")) > 64 or
                len(fingerprint.encode("utf-8")) > 23):
            return host_refuse("body", 400)
        if " " in key or "#" in key or "#" in address:
            return host_refuse("body", 400)
        if isinstance(port, bool) or not isinstance(port, int) or not 1 <= port <= 65535:
            return host_refuse("body", 400)
        if not isinstance(body.get("invites"), bool):
            return host_refuse("body", 400)
        if "passcode" in body and body.get("passcode") is not None and not isinstance(body.get("passcode"), str):
            return host_refuse("body", 400)
        invites = body.get("invites") and host_invites
        passcode = ""
        if invites and host_passcode:
            passcode = re.sub(r"[\x00-\x1f\x7f]", "", body.get("passcode") or "").strip()
            if len(passcode.encode("utf-8")) > 127:
                return host_refuse("body", 400)
        host_cleanup(host_state)
        now = time.time()
        for old_id, entry in list(host_state["sessions"].items()):
            old = open_host_session(host_state, entry)
            if old is not None and old.get("owner") == owner:
                delete_host_session(host_state, old_id, "replaced")
        session_id = secrets.token_hex(8)
        taken = set(host_state["host_codes"]) | set(host_state.get("expired_codes", {}))
        code = new_host_code(taken) if invites else ""
        expires = now + HOST_CODE_LIFE if invites else 0
        put_host_session(host_state, session_id, {
            "owner": owner, "name": name, "address": address, "port": port, "key": key,
            "fingerprint": fingerprint, "invites": invites, "passcode": passcode,
            "started": now, "last": now,
        })
        if invites:
            host_state["host_codes"][code] = {"session": session_id, "expires": expires}
        print("board: host session %s started" % session_id, flush=True)
        return web.json_response({"ok": True, "session": session_id, "code": code,
                                  "code_expires": int(expires)})

    async def host_heartbeat(request):
        raw = await request.read()
        if not host_auth_ok(host_key, request.headers, raw):
            return host_refuse("key", 403)
        body = json_body(raw)
        if not isinstance(body, dict):
            return host_refuse("json", 400)
        session_id = str(body.get("session") or "")
        owner = owner_of(body)
        host_cleanup(host_state)
        entry = host_state["sessions"].get(session_id)
        session = open_host_session(host_state, entry)
        if session is None or not owner or session.get("owner") != owner:
            return host_refuse("session", 404)
        entry["last"] = time.time()
        return web.json_response({"ok": True})

    async def host_stop(request):
        raw = await request.read()
        if not host_auth_ok(host_key, request.headers, raw):
            return host_refuse("key", 403)
        body = json_body(raw)
        if not isinstance(body, dict):
            return host_refuse("json", 400)
        session_id = str(body.get("session") or "")
        owner = owner_of(body)
        host_cleanup(host_state)
        entry = host_state["sessions"].get(session_id)
        session = open_host_session(host_state, entry)
        if session is None:
            return web.json_response({"ok": True})
        if not owner or session.get("owner") != owner:
            return host_refuse("session", 404)
        delete_host_session(host_state, session_id, "stopped")
        return web.json_response({"ok": True})

    async def host_join(request):
        def join_reply(payload, status=200, headers=None):
            merged = {"Cache-Control": "no-store"}
            if headers:
                merged.update(headers)
            return web.json_response(payload, status=status, headers=merged)

        def join_refuse(reason, status, headers=None):
            return join_reply({"ok": False, "why": reason}, status, headers)

        remote = client_ip(request, trusted_proxy)
        if not allow_rate(host_ip_hits, "ip:" + remote, host_join_rate):
            return join_refuse("rate", 429, {"Retry-After": str(SHEET_WINDOW)})
        raw = await request.read()
        body = json_body(raw)
        if not isinstance(body, dict):
            return join_refuse("json", 400)
        owner = owner_of(body)
        if not owner:
            return join_refuse("body", 400)
        if not allow_rate(host_user_hits, "owner:" + owner, host_join_user_rate):
            return join_refuse("rate", 429, {"Retry-After": str(SHEET_WINDOW)})
        if not host_invites:
            return join_refuse("invites", 403)
        host_cleanup(host_state)
        code = str(body.get("code") or "").strip().upper()
        if code in host_state.get("expired_codes", {}):
            return join_refuse("expired", 410)
        entry = host_state["guest_codes"].get(code)
        if entry is None:
            return join_refuse("code", 404)
        if entry.get("used") or float(entry.get("expires", 0)) <= time.time():
            return join_refuse("expired", 410)
        if entry.get("owner") != owner:
            return join_refuse("owner", 403)
        session = open_host_session(host_state, host_state["sessions"].get(entry.get("session")))
        if session is None:
            return join_refuse("expired", 410)
        if not session.get("invites", True):
            return join_refuse("invites", 403)
        entry["used"] = True
        answer = {"ok": True, "name": session["name"], "address": session["address"],
                  "port": session["port"], "key": session["key"],
                  "fingerprint": session["fingerprint"]}
        if session.get("passcode"):
            answer["passcode"] = session["passcode"]
        return join_reply(answer)

    async def class_png(request):
        name = request.match_info.get("name", "")
        path = class_files.get(name)
        if path is None or not os.path.isfile(path):
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "public, max-age=86400"})

    app = web.Application(client_max_size=SHEET_MAX)
    app.router.add_post("/sheet", post)
    app.router.add_post("/host/start", host_start)
    app.router.add_post("/host/heartbeat", host_heartbeat)
    app.router.add_post("/host/stop", host_stop)
    app.router.add_post("/host/join", host_join)
    app.router.add_get("/class/{name}.png", class_png)
    return app

async def host_cleanup_loop(state):
    while True:
        await asyncio.sleep(HOST_CLEANUP_EVERY)
        host_cleanup(state)

async def serve_sheets(cfg, sheets, site=None, hidden=None, host_state=None, sheet_hidden=None,
                       sessions_live=None, sessions_week=None, sessions_save=None, on_sheet=None,
                       service=None):
    if isinstance(service, dict):
        service["sheet"] = False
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
    keys = config_keys(cfg)
    if site is not None and not site.get("base"):
        raw = setting(cfg, "public_url", "").rstrip("/")
        if raw and not set_public_url(site, raw):
            print("board: public_url = %r must be https://host (http:// only for localhost); "
                  "class thumbnails use the sheet POST's address" % raw, flush=True)
    host = setting(cfg, "sheet_host", "0.0.0.0" if os.environ.get("PORT") else "127.0.0.1")
    rate = int(number(cfg, "sheet_rate", SHEET_RATE, 1))
    user_rate = int(number(cfg, "sheet_user_rate", SHEET_USER_RATE, 1))
    trusted_proxy = setting(cfg, "trusted_proxy", "")
    runner = web.AppRunner(sheet_app(sheets, "", site, keys=keys, rate=rate,
                                    user_rate=user_rate, hidden=hidden, host_state=host_state,
                                    sheet_hidden=sheet_hidden, sessions_live=sessions_live,
                                    sessions_week=sessions_week, sessions_save=sessions_save,
                                    on_sheet=on_sheet, trusted_proxy=trusted_proxy))
    try:
        await runner.setup()
        await web.TCPSite(runner, host, port).start()
    except (OSError, ValueError, OverflowError, RuntimeError) as error:
        print("board: the sheet endpoint did not start on %s:%d (%s)" % (host, port, error),
              flush=True)
        return
    if isinstance(service, dict):
        service["sheet"] = True
    note = "" if keys else "; no sheet_key: every POST is refused"
    if len(keys) > 1:
        note = "; %d sheet keys accepted" % len(keys)
    print("board: sheet endpoint on %s:%d%s" % (host, port, note), flush=True)

async def run(cfg):
    app = setting(cfg, "app", DEFAULT_APP)
    api = setting(cfg, "api", API)
    members = {}
    players = {}
    sheets = {}
    state_path = setting(cfg, "state_file", default_state_path())
    data_key = board_data_key(cfg)
    key_warning = state_key_warning(cfg)
    if key_warning:
        print(key_warning, flush=True)
    ranks = load_ranks(state_path, data_key)
    hidden, sheet_hidden = load_privacy_state(privacy_path(state_path), data_key)
    sessions_file = sessions_path(state_path)
    weekly_sessions = load_sessions(sessions_file, data_key)
    live_sessions = {}
    if ranks:
        print("board: %d saved rank record(s) loaded" % len(ranks), flush=True)
    if hidden:
        print("board: %d private member(s) loaded" % len(hidden), flush=True)
    if sheet_hidden:
        print("board: %d sheet-private member(s) loaded" % len(sheet_hidden), flush=True)
    if weekly_sessions:
        print("board: %d session total record(s) loaded" % len(weekly_sessions), flush=True)
    site = {"base": ""}
    host_key = setting(cfg, "host_key", "")
    if host_key and host_key in config_keys(cfg):
        print("board: host_key is the same as sheet_key; host routes are off", flush=True)
        host_key = ""
    invites_raw = setting(cfg, "host_invites", "1").strip().lower()
    passcode_raw = setting(cfg, "host_passcode", "0").strip().lower()
    host_state = new_host_state(session_timeout=int(number(cfg, "host_session", HOST_SESSION, HOST_SESSION_MIN)),
                                invites=invites_raw not in ("0", "off", "false", "no", "-"),
                                host_key=host_key,
                                passcode=passcode_raw not in ("", "0", "off", "false", "no", "-"))
    host_state.setdefault("lfg", {})
    host_state.setdefault("host_shares", {})
    if host_key:
        print("board: host routes are on", flush=True)
    else:
        print("board: host routes are off (no host_key)", flush=True)
    service = {"sheet": False, "host": bool(host_key), "encrypted": bool(data_key)}

    def save_weekly():
        save_sessions(weekly_sessions, sessions_file, data_key)

    def on_sheet(sheet):
        if sheet.get("user") in hidden or sheet.get("user") in sheet_hidden:
            return
        shown = ""
        for guild_members in members.values():
            if not isinstance(guild_members, dict):
                continue
            for member_id, display in guild_members.items():
                if str(member_id) == str(sheet.get("user")):
                    shown = display or ""
                    break
            if shown:
                break
        if update_rank_season(ranks, sheet.get("user"), sheet, name=shown) and state_path:
            save_ranks(ranks, state_path, data_key)

    registered = set()
    status = {"count": -1, "at": 0.0}
    wait = number(cfg, "reconnect", 15, 1)
    application_id = ""
    self_id = ""
    bad_frame_told = False
    gateway_base = setting(cfg, "gateway", GATEWAY)
    gateway_state = {"id": "", "url": "", "seq": None, "resume": False}

    every = number(cfg, "keepalive", 600, 1)
    if every < 60:
        print("board: keepalive = %g seconds is below one minute; use that only to test"
              % every, flush=True)
    loop = asyncio.get_running_loop()
    stop_event = asyncio.Event()
    installed_signals = []
    for signal_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, signal_name, None)
        if sig is None:
            continue
        try:
            loop.add_signal_handler(sig, stop_event.set)
            installed_signals.append(sig)
        except (NotImplementedError, RuntimeError, ValueError):
            pass
    fatal_stop = False
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15)) as session:
        tasks = [
            asyncio.create_task(keepalive(session, api, cfg["token"], every, app, players, hidden)),
            asyncio.create_task(serve_sheets(
                cfg, sheets, site, hidden, host_state, sheet_hidden=sheet_hidden,
                sessions_live=live_sessions, sessions_week=weekly_sessions,
                sessions_save=save_weekly, on_sheet=on_sheet, service=service)),
            asyncio.create_task(host_cleanup_loop(host_state)),
        ]
        while True:
            if stop_event.is_set():
                break
            beat_task = None
            stop_task = None
            delay = wait
            seq = {"v": gateway_state["seq"] if gateway_state["resume"] else None}
            url = gateway_url(gateway_state["url"], gateway_base) if gateway_state["resume"] \
                else gateway_base
            try:
                async with session.ws_connect(url, heartbeat=30) as ws:
                    stop_task = asyncio.create_task(close_on_stop(ws, stop_event))
                    async for message in ws:
                        if message.type != aiohttp.WSMsgType.TEXT:
                            continue
                        frame = json_loads(message.data)
                        if frame is None:
                            if not bad_frame_told:
                                print("board: Discord sent a frame that is not JSON; skipping it",
                                      flush=True)
                                bad_frame_told = True
                            continue
                        if not isinstance(frame, dict):
                            continue
                        seq_no = frame.get("s")
                        if isinstance(seq_no, int) and not isinstance(seq_no, bool):
                            seq["v"] = seq_no
                            gateway_state["seq"] = seq_no
                        op = frame.get("op")
                        if op == 10:
                            hello = frame.get("d")
                            if not isinstance(hello, dict) or not isinstance(
                                    hello.get("heartbeat_interval"), (int, float)):
                                clear_gateway_session(gateway_state)
                                print("board: Discord sent a bad HELLO; reconnecting", flush=True)
                                break
                            beat_task = asyncio.create_task(
                                beat(ws, hello["heartbeat_interval"] / 1000.0, seq))
                            if gateway_state["resume"] and gateway_state["id"]:
                                await ws.send_json({
                                    "op": 6,
                                    "d": {"token": cfg["token"],
                                          "session_id": gateway_state["id"],
                                          "seq": gateway_state["seq"]},
                                })
                                gateway_state["resume"] = False
                            else:
                                await ws.send_json({
                                    "op": 2,
                                    "d": {
                                        "token": cfg["token"],
                                        "intents": INTENTS,
                                        "properties": {"os": sys.platform,
                                                       "browser": "d3rpc-board",
                                                       "device": "d3rpc-board"},
                                    },
                                })
                        elif op == 1:
                            try:
                                await ws.send_json({"op": 1, "d": seq["v"]})
                            except (aiohttp.ClientError, OSError, RuntimeError):
                                break
                            continue
                        elif op == 7:
                            print("board: Discord asked for a reconnect", flush=True)
                            gateway_state["resume"] = bool(gateway_state["id"])
                            delay = min(wait, 1.0)
                            break
                        elif op == 9:
                            if frame.get("d") is True and gateway_state["id"]:
                                print("board: Discord sent a resumable invalid session; resuming",
                                      flush=True)
                                gateway_state["resume"] = True
                            else:
                                clear_gateway_session(gateway_state)
                                print("board: Discord sent an invalid session; reconnecting",
                                      flush=True)
                            delay = min(wait, 1.0)
                            break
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
                            session_id = data.get("session_id")
                            gateway_state["id"] = session_id if isinstance(session_id, str) else ""
                            resume_address = data.get("resume_gateway_url")
                            gateway_state["url"] = resume_address \
                                if isinstance(resume_address, str) else ""
                            gateway_state["resume"] = False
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
                        elif kind == "RESUMED":
                            print("board: resumed the Discord session", flush=True)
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
                                    state_path, hidden, data_key, sheets=sheets,
                                    sheet_hidden=sheet_hidden)
                            await maybe_status(ws, status, players, app, hidden)
                        elif kind == "GUILD_MEMBER_ADD":
                            guild_id = str(data.get("guild_id") or "")
                            user = as_dict(data.get("user"))
                            members.setdefault(guild_id, {})[user.get("id")] = display_name(data)
                        elif kind == "GUILD_MEMBER_REMOVE":
                            guild_id = str(data.get("guild_id") or "")
                            user_id = as_dict(data.get("user")).get("id")
                            members.get(guild_id, {}).pop(user_id, None)
                            players.get(guild_id, {}).pop(user_id, None)
                            reqs = (host_state.get("lfg") or {}).get(guild_id)
                            if isinstance(reqs, dict) and user_id:
                                reqs.pop(str(user_id), None)
                            await maybe_status(ws, status, players, app, hidden)
                        elif kind == "GUILD_DELETE":
                            guild_id = str(data.get("id"))
                            if data.get("unavailable"):
                                continue
                            players.pop(guild_id, None)
                            members.pop(guild_id, None)
                            registered.discard(guild_id)
                            (host_state.get("lfg") or {}).pop(guild_id, None)
                            print("board: left server %s" % guild_id, flush=True)
                            await maybe_status(ws, status, players, app, hidden)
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
                            see(players, members, guild_id, as_dict(data), app, ranks, state_path,
                                hidden, data_key, sheets=sheets, sheet_hidden=sheet_hidden)
                            await maybe_status(ws, status, players, app, hidden)
                        elif kind == "INTERACTION_CREATE":
                            await handle(session, api, data, players, members, app, self_id,
                                         application_id, ws, sheets, site, ranks, state_path,
                                         hidden, status, host_state, data_key,
                                         sheet_hidden=sheet_hidden, sessions_live=live_sessions,
                                         sessions_week=weekly_sessions, service=service)
                if stop_event.is_set():
                    break
                code = getattr(ws, "close_code", None)
                hint = gateway_close_hint(code)
                if hint:
                    clear_gateway_session(gateway_state)
                    print("board: %s" % hint, flush=True)
                    fatal_stop = True
                else:
                    if not gateway_state["resume"]:
                        clear_gateway_session(gateway_state)
                    print("board: the connection closed (code %s); trying again in %g seconds"
                          % (code, delay), flush=True)
            except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as error:
                clear_gateway_session(gateway_state)
                if not stop_event.is_set():
                    print("board: the connection failed (%s); trying again in %g seconds"
                          % (error, delay), flush=True)
            except Exception as error:
                clear_gateway_session(gateway_state)
                if not stop_event.is_set():
                    print("board: the connection failed (%s); trying again in %g seconds"
                          % (error, delay), flush=True)
            finally:
                if beat_task is not None:
                    beat_task.cancel()
                    try:
                        await beat_task
                    except asyncio.CancelledError:
                        pass
                    except Exception as error:
                        print("board: the heartbeat ended (%s)" % error, flush=True)
                if stop_task is not None:
                    stop_task.cancel()
                    try:
                        await stop_task
                    except asyncio.CancelledError:
                        pass
                    except Exception:
                        pass
            if stop_event.is_set() or fatal_stop:
                break
            await asyncio.sleep(delay)
        if stop_event.is_set():
            print("board: shutting down", flush=True)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for sig in installed_signals:
            try:
                loop.remove_signal_handler(sig)
            except (NotImplementedError, RuntimeError, ValueError):
                pass

async def handle(session, api, interaction, players, members, app, self_id="",
                 application_id="", ws=None, sheets=None, site=None, ranks=None,
                 state_path="", hidden=None, status=None, host_state=None, storage_key="",
                 sheet_hidden=None, sessions_live=None, sessions_week=None, service=None):
    if not isinstance(interaction, dict):
        return
    try:
        await dispatch(session, api, interaction, players, members, app, self_id,
                       application_id, ws, sheets, site, ranks, state_path, hidden, status,
                       host_state, storage_key, sheet_hidden=sheet_hidden,
                       sessions_live=sessions_live, sessions_week=sessions_week, service=service)
    except Exception as error:
        data = as_dict(interaction.get("data"))
        name = data.get("name") or data.get("custom_id") or "interaction"
        print("board: the command /%s failed: %s" % (name, error), flush=True)
        await answer(session, api, interaction,
                     "⚠️ **D3RPC** — that did not work. The log has the reason.", True)

async def dispatch(session, api, interaction, players, members, app, self_id="",
                   application_id="", ws=None, sheets=None, site=None, ranks=None,
                   state_path="", hidden=None, status=None, host_state=None, storage_key="",
                   sheet_hidden=None, sessions_live=None, sessions_week=None, service=None):
    if not isinstance(interaction, dict):
        return
    hidden = hidden if isinstance(hidden, set) else set(hidden or ())
    sheet_hidden = sheet_hidden if isinstance(sheet_hidden, set) else set(sheet_hidden or ())
    sheets = sheets if isinstance(sheets, dict) else {}
    host_state = host_state if isinstance(host_state, dict) else new_host_state()
    host_state.setdefault("lfg", {})
    host_state.setdefault("host_shares", {})
    live_sessions = sessions_live if isinstance(sessions_live, dict) else {}
    weekly_sessions = sessions_week if isinstance(sessions_week, dict) else {}
    rank_data = ranks if isinstance(ranks, dict) else None
    p_path = privacy_path(state_path)
    data = as_dict(interaction.get("data"))
    custom_id = data.get("custom_id") if isinstance(data.get("custom_id"), str) else ""
    if interaction.get("type") == 3 or custom_id:
        if not custom_id.startswith(HELP_PREFIX):
            await acknowledge(session, api, interaction)
            return
        if custom_id == HELP_MENU_ID:
            values = as_list(data.get("values"))
            chosen = values[0] if values and isinstance(values[0], str) and values[0] in HELP else ""
            if chosen:
                await answer(session, api, interaction, help_page(chosen), True,
                             components=help_back_components(), update=True)
            else:
                await answer(session, api, interaction, help_text(), True,
                             components=help_menu_components(), update=True)
        elif custom_id == HELP_BACK_ID:
            await answer(session, api, interaction, help_text(), True,
                         components=help_menu_components(), update=True)
        else:
            await acknowledge(session, api, interaction)
        return
    name = data.get("name")
    guild_id = str(interaction.get("guild_id") or "")
    options = as_list(data.get("options"))
    here = players.get(guild_id) or {}
    quiet = not bool(option(options, "public", False))
    who_id = str(as_dict(as_dict(interaction.get("member")).get("user")).get("id") or "")
    components = None
    if name == "board":
        text = board_text(here, app, hidden, bool(option(options, "compact", False)))
        private = bool(option(options, "private", False))
    elif name == "online":
        text, private = online_text(players, app, hidden), bool(option(options, "private", False))
    elif name == "presence":
        who = str(option(options, "member", "") or "") or who_id
        if not who:
            text, private = "%s That member — is not in this server." % MARK["presence"], True
        elif who in hidden:
            member_name, _card, _here = member_card(players, members, guild_id, who, app)
            text, private = _private_member(MARK["presence"], member_name, hidden, who), True
        elif who not in here:
            member_name, _card, in_server = member_card(players, members, guild_id, who, app)
            if in_server:
                text = ("%s **%s** — no presence seen yet in this server. "
                        "Try again in a moment." % (MARK["presence"], member_name))
            elif member_name == "?":
                text = "%s That member — is not in this server." % MARK["presence"]
            else:
                text = "%s **%s** — is not in this server." % (MARK["presence"], member_name)
            private = True
        else:
            text, private = presence_text({who: here[who]}, app, self_id, sheets, hidden=hidden,
                                          sheet_hidden=sheet_hidden, detail=(who == who_id)), True
    elif name == "diagnose":
        text, private = diagnose_text(players, members, guild_id, who_id, app, sheets,
                                      hidden, sheet_hidden, ranks, service, storage_key), True
    elif name == "who":
        who = str(option(options, "member", "") or "")
        if who in hidden:
            member_name, _card, _here = member_card(players, members, guild_id, who, app)
            text, private = _private_member(MARK["who"], member_name, hidden, who), quiet
        else:
            text, private = who_text(players, members, guild_id, who, app,
                                     ranks=rank_data), quiet
    elif name == "player":
        who = str(option(options, "member", "") or "")
        if who in hidden:
            member_name, _card, _here = member_card(players, members, guild_id, who, app)
            text, private = _private_member(MARK["player"], member_name, hidden, who), quiet
        else:
            sheet_private = who in sheet_hidden
            held = None if sheet_private else fresh_sheet(sheets, who)
            age = "" if sheet_private else sheet_age_text(sheets, who)
            embed = player_embed(players, members, guild_id, who, app, held,
                                 (site or {}).get("base", ""), age, sheet_private=sheet_private)
            if embed is not None:
                await answer(session, api, interaction, "", quiet, embed)
                return
            text, private = player_text(players, members, guild_id, who, app, held, age,
                                        sheet_private=sheet_private, ranks=rank_data), quiet
    elif name == "session":
        who = str(option(options, "member", "") or "") or who_id
        if not who:
            text, private = "%s That member — is not in this server." % MARK["session"], quiet
        elif who in hidden:
            member_name, _card, _here = member_card(players, members, guild_id, who, app)
            text, private = _private_member(MARK["session"], member_name, hidden, who), quiet
        else:
            held = None if who in sheet_hidden else fresh_sheet(sheets, who)
            text, private = session_text(players, members, guild_id, who, app, held,
                                         live_sessions, weekly_sessions, hidden=hidden,
                                         sheet_hidden=sheet_hidden), quiet
    elif name == "gear":
        who = str(option(options, "member", "") or "")
        text, private = gear_text(players, members, guild_id, who, app, sheets, hidden,
                                  sheet_hidden), quiet
    elif name == "skills":
        who = str(option(options, "member", "") or "")
        text, private = skills_text(players, members, guild_id, who, app, sheets, hidden,
                                    sheet_hidden), quiet
    elif name == "compare":
        first = str(option(options, "member", "") or "")
        second = str(option(options, "other", "") or "")
        text, private = compare_text(players, members, guild_id, first, second, app,
                                     sheets, hidden, sheet_hidden, ranks=rank_data), quiet
    elif name == "privacy":
        action = str(option(options, "action", "status") or "status").lower()
        scope = str(option(options, "scope", "all") or "all").lower()
        if scope not in ("all", "sheet"):
            scope = "all"
        if not who_id:
            text = "%s **Your privacy**\n\nI cannot see your member id in this interaction." % MARK["privacy"]
        elif action == "hide":
            capped = ((scope == "sheet" and who_id not in sheet_hidden
                       and len(sheet_hidden) >= PRIVACY_MAX)
                      or (scope != "sheet" and who_id not in hidden
                          and len(hidden) >= PRIVACY_MAX))
            if capped:
                text = ("%s **Your privacy**\n\nThe bot's private list is full (%d members). "
                        "Nothing was changed. Ask the bot host to raise the limit."
                        % (MARK["privacy"], PRIVACY_MAX))
            else:
                sheets.pop(who_id, None)
                live_sessions.pop(who_id, None)
                if scope == "sheet":
                    sheet_hidden.add(who_id)
                    save_privacy(hidden, p_path, storage_key, sheet_hidden)
                    text = ("%s **Your privacy**\n\nYour sheet data is hidden: `/player`, "
                            "`/gear`, `/skills`, `/compare`, `/session` and `/diagnose` will "
                            "not show it. Your Discord card and saved ranks stay visible. Use "
                            "`/privacy action: show scope: sheet` to return." % MARK["privacy"])
                else:
                    hidden.add(who_id)
                    sheet_hidden.discard(who_id)
                    for guild_players in players.values():
                        guild_players.pop(who_id, None)
                    if rank_data is not None and forget_ranks(rank_data, who_id) and state_path:
                        save_ranks(rank_data, state_path, storage_key)
                    if forget_sessions(weekly_sessions, who_id):
                        save_sessions(weekly_sessions, sessions_path(state_path), storage_key)
                    forget_lfg(host_state, who_id)
                    save_privacy(hidden, p_path, storage_key, sheet_hidden)
                    if ws is not None and status is not None:
                        await maybe_status(ws, status, players, app, hidden)
                    text = ("%s **Your privacy**\n\nYou are hidden from `/board`, `/online`, "
                            "`/ranks`, `/player`, `/session` and the bot's count. Use "
                            "`/privacy action: show` to return." % MARK["privacy"])
        elif action == "show":
            if scope == "sheet":
                sheet_hidden.discard(who_id)
                save_privacy(hidden, p_path, storage_key, sheet_hidden)
                if who_id in hidden:
                    text = ("%s **Your privacy**\n\nYour sheet data is visible again, but you "
                            "are still fully hidden. Use `/privacy action: show` to return."
                            % MARK["privacy"])
                else:
                    text = ("%s **Your privacy**\n\nYour sheet data is visible in bot answers "
                            "again." % MARK["privacy"])
            else:
                hidden.discard(who_id)
                sheet_hidden.discard(who_id)
                save_privacy(hidden, p_path, storage_key, sheet_hidden)
                text = ("%s **Your privacy**\n\nYou are visible in bot answers again."
                        % MARK["privacy"])
        else:
            lines = ["%s **Your privacy**" % MARK["privacy"], "",
                     "Card and ranks: %s." % ("hidden" if who_id in hidden else "visible"),
                     "Sheet data: %s." % (
                         "hidden" if (who_id in hidden or who_id in sheet_hidden) else "visible")]
            if who_id in hidden:
                lines.append("Use `/privacy action: show` to return.")
            elif who_id in sheet_hidden:
                lines.append("Use `/privacy action: show scope: sheet` to show sheet data.")
            text = "\n".join(lines)
        private = True
    elif name == "forget-me":
        confirm = bool(option(options, "confirm", False))
        had_sheet = who_id in sheets
        removed = 0
        if rank_data is not None:
            removed = sum(1 for key in rank_data if str(key).split(":", 1)[0] == who_id)
        if not confirm:
            text = ("%s **Your data**\n\nThis will delete %d saved rank record%s and %s fresh "
                    "sheet, delete your weekly session totals, and hide you from bot answers. "
                    "Nothing has been changed. Run `/forget-me confirm: true` to do it."
                    % (MARK["forget-me"], removed, "" if removed == 1 else "s",
                       "your" if had_sheet else "no"))
        else:
            sheets.pop(who_id, None)
            live_sessions.pop(who_id, None)
            if rank_data is not None and forget_ranks(rank_data, who_id) and state_path:
                save_ranks(rank_data, state_path, storage_key)
            if forget_sessions(weekly_sessions, who_id):
                save_sessions(weekly_sessions, sessions_path(state_path), storage_key)
            if who_id:
                hidden.add(who_id)
                sheet_hidden.discard(who_id)
                save_privacy(hidden, p_path, storage_key, sheet_hidden)
                for guild_players in players.values():
                    guild_players.pop(who_id, None)
                forget_lfg(host_state, who_id)
                if ws is not None and status is not None:
                    await maybe_status(ws, status, players, app, hidden)
            text = ("%s **Your data**\n\nDeleted %d saved rank record%s and %s fresh sheet. "
                    "You are hidden from bot answers."
                    % (MARK["forget-me"], removed, "" if removed == 1 else "s",
                       "your" if had_sheet else "no"))
        private = True
    elif name == "me":
        if who_id in hidden:
            text = ("%s **Your card**\n\nYour data is hidden. Use `/privacy action: show` "
                    "to show it again." % MARK["me"])
        else:
            text = who_text(players, members, guild_id, who_id, app, MARK["me"], ranks=rank_data)
        private = True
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
            hidden, sheets, sheet_hidden,
        ), quiet
    elif name == "ranks":
        mode = option(options, "mode", "softcore") or "softcore"
        wanted_class = str(option(options, "class", "") or "")
        sort = str(option(options, "sort", "paragon") or "paragon")
        season_raw = option(options, "season", 0)
        try:
            season = 0 if isinstance(season_raw, bool) else int(season_raw or 0)
        except (TypeError, ValueError):
            season = 0
        text, private = ranks_text(ranks or {}, mode == "hardcore", hidden, wanted_class,
                                   sort, season), quiet
    elif name == "lfg":
        host_cleanup(host_state)
        action = str(option(options, "action", "list") or "list").lower()
        wanted_class = str(option(options, "class", "") or "")
        mode = str(option(options, "mode", "") or "")
        tier_raw = option(options, "tier", 0)
        try:
            wanted_tier = 0 if isinstance(tier_raw, bool) else int(tier_raw or 0)
        except (TypeError, ValueError):
            wanted_tier = 0
        wanted_tier = min(max(wanted_tier, 0), 150)
        want_private = bool(option(options, "private", False))
        if action == "open":
            if not who_id:
                text = ("%s **Looking for group**\n\nI cannot see your member id in this "
                        "interaction." % MARK["lfg"])
                private = True
            elif who_id in hidden:
                text = ("%s **Looking for group**\n\nYour data is hidden. Use `/privacy action: "
                        "show` before you open a request." % MARK["lfg"])
                private = True
            elif not guild_id:
                text = ("%s **Looking for group**\n\nUse `/lfg` in a server channel."
                        % MARK["lfg"])
                private = True
            else:
                member_name, card, _here = member_card(players, members, guild_id, who_id, app)
                facts = facts_of(card) if card is not None else None
                if not member_name or member_name == "?":
                    member_name = display_name(as_dict(interaction.get("member")))
                member_name = clean_text(member_name, 40) or "?"
                reqs = host_state.setdefault("lfg", {}).setdefault(guild_id, {})
                if who_id not in reqs and len(reqs) >= LFG_MAX_PER_GUILD:
                    text = ("%s **Looking for group**\n\nThis server has too many open "
                            "requests now. Try again later." % MARK["lfg"])
                    private = True
                else:
                    wanted = str(option(options, "class", "") or "")
                    cls = class_name(wanted) or clean_text(wanted, 40)
                    if not cls and facts and facts.get("class"):
                        cls = facts["class"]
                    mode_val = mode if mode in ("hardcore", "softcore") else ""
                    if not mode_val and facts and any(
                            (facts.get("class"), facts.get("level"), facts.get("paragon"),
                             facts.get("hardcore"))):
                        mode_val = "hardcore" if facts.get("hardcore") else "softcore"
                    reqs[who_id] = {"name": member_name, "class": cls, "mode": mode_val,
                                    "tier": wanted_tier,
                                    "note": clean_text(option(options, "note", ""), 80),
                                    "expires": time.time() + LFG_LIFE}
                    text = lfg_text(host_state, guild_id, app, hidden=hidden, players=players,
                                    note="Your request is open for 30 minutes. Use `/lfg action: "
                                         "close` to stop.")
                    private = want_private
        elif action == "close":
            reqs = (host_state.get("lfg") or {}).get(guild_id) or {}
            had = who_id in reqs
            reqs.pop(who_id, None)
            text = ("%s **Looking for group**\n\n%s"
                    % (MARK["lfg"], "Your request is closed." if had else "You had no open request."))
            private = True
        else:
            text = lfg_text(host_state, guild_id, app, hidden=hidden,
                            wanted_class=wanted_class, mode=mode, min_tier=wanted_tier,
                            players=players)
            private = want_private
    elif name == "ping":
        text, private = await ping_text(ws), quiet
    elif name == "invite":
        text, private = invite_text(application_id), True
    elif name == "host":
        host_cleanup(host_state)
        share = str(option(options, "share", "") or "").strip().lower()
        if share not in ("on", "off"):
            share = ""
        live = None
        owner = owner_tag(who_id)
        for sid, entry in host_state.get("sessions", {}).items():
            host_session = open_host_session(host_state, entry)
            if owner and host_session is not None and host_session.get("owner") == owner:
                live = (sid, host_session)
                break
        if live is None:
            if share == "on":
                text = ("%s **Your server**\n\nNo live server session. Start your server "
                        "in the game first." % MARK["host"])
            else:
                text = "%s **Your server**\n\nNo live server session." % MARK["host"]
        else:
            sid, host_session = live
            now = time.time()
            code = ""
            code_expires = 0
            for one, entry in host_state.get("host_codes", {}).items():
                if entry.get("session") == sid and float(entry.get("expires", 0)) > now:
                    code = one
                    code_expires = entry.get("expires", 0)
                    break
            shares = host_state.setdefault("host_shares", {})
            share_error = ""
            if share == "on":
                if not guild_id:
                    share_error = "Use `/host share: on` in a server channel."
                elif not host_session.get("invites", True):
                    share_error = "Invites are off, so there is no join code to share."
                elif not code or code_expires <= now:
                    share_error = "The join code expired. Start the server again for a new code."
                else:
                    shares[sid] = {"guild_id": guild_id, "owner": owner, "code": code,
                                   "expires": code_expires}
            elif share == "off":
                shares.pop(sid, None)
            if share_error:
                text = "%s **Your server**\n\n%s" % (MARK["host"], share_error)
            else:
                existing = shares.get(sid)
                shared_on = (isinstance(existing, dict)
                             and str(existing.get("guild_id") or "") == guild_id
                             and bool(code)
                             and str(existing.get("code") or "") == code)
                lines = ["%s **Your server**" % MARK["host"], "",
                         "Name: **%s**" % host_session.get("name", "?"),
                         "Address: `%s:%s`" % (host_session.get("address", "?"), host_session.get("port", "?")),
                         "Fingerprint: `%s`" % host_session.get("fingerprint", "?"),
                         "Invites: %s" % ("on" if host_session.get("invites") else "off")]
                if code:
                    lines.append("Join code: `%s` (expires in %s)"
                                 % (code, duration(max(0, code_expires - now))))
                elif not host_session.get("invites", True):
                    lines.append("Join code: invites are off.")
                else:
                    lines.append("Join code: expired. Start the server again for a new code.")
                lines.append("LFG share: %s" % ("on in this server" if shared_on else "off"))
                if share == "on" and shared_on:
                    lines.append("The server name and join code show in `/lfg` here. "
                                 "Use `/host share: off` to stop.")
                text = "\n".join(lines)
        private = True
    elif name == "join":
        host_cleanup(host_state)
        code = str(option(options, "code", "") or "").strip().upper()
        if not who_id:
            text = "%s **Join server**\n\nI cannot see your member id in this interaction." % MARK["join"]
        elif not host_state.get("invites", True):
            text = "%s **Join server**\n\nThe host has invites off." % MARK["join"]
        elif code in host_state.get("expired_codes", {}):
            text = "%s **Join server**\n\nThat join code has expired." % MARK["join"]
        else:
            entry = host_state.get("host_codes", {}).get(code)
            if entry is None:
                text = "%s **Join server**\n\nThat join code is not valid." % MARK["join"]
            elif float(entry.get("expires", 0)) <= time.time():
                text = "%s **Join server**\n\nThat join code has expired." % MARK["join"]
            else:
                host_session = open_host_session(
                    host_state, host_state.get("sessions", {}).get(entry.get("session")))
                if host_session is None:
                    text = "%s **Join server**\n\nThat join code has expired." % MARK["join"]
                elif not host_session.get("invites", True):
                    text = "%s **Join server**\n\nThe host has invites off." % MARK["join"]
                else:
                    now = time.time()
                    owner = owner_tag(who_id)
                    guest = ""
                    active = 0
                    for one, held in host_state.get("guest_codes", {}).items():
                        if (held.get("owner") == owner and not held.get("used") and
                                float(held.get("expires", 0)) > now):
                            active += 1
                            if held.get("session") == entry.get("session"):
                                guest = one
                    if not guest and (active >= GUEST_CODES_PER_OWNER or
                                      len(host_state.get("guest_codes", {})) >= GUEST_CODES_MAX):
                        text = ("%s **Join server**\n\nYou have too many game codes now. "
                                "Wait a minute and try again." % MARK["join"])
                    else:
                        if not guest:
                            guest = new_host_code(set(host_state.get("guest_codes", {})) |
                                                  set(host_state.get("expired_codes", {})), 8)
                            host_state.setdefault("guest_codes", {})[guest] = {
                                "session": entry.get("session"), "owner": owner,
                                "expires": now + GUEST_CODE_LIFE, "used": False}
                        text = ("%s **Join server**\n\nServer: **%s**\nFingerprint: `%s`\nGame code: `%s`\n\n"
                                "This code works once and expires in 2 minutes. The game menu "
                                "to enter it is not in NSD3Recomp v0.4.74 yet."
                                % (MARK["join"], host_session.get("name", "?"),
                                   host_session.get("fingerprint", "?"), guest))
        private = True
    elif name == "help":
        asked = str(option(options, "command", "") or "")
        if asked:
            text, private = help_page(asked), bool(option(options, "private", False))
        else:
            text, private = help_text(), True
            components = help_menu_components()
    else:
        return
    await answer(session, api, interaction, text, private, components=components)

def playing_count(players, app=DEFAULT_APP, hidden=None):
    hidden = hidden or set()
    seen = set()
    for guild_players in players.values():
        for user_id, (name, presence) in guild_players.items():
            if str(user_id) not in hidden and user_id not in seen and card_of(presence, app) is not None:
                seen.add(user_id)
    return len(seen)

async def maybe_status(ws, status, players, app=DEFAULT_APP, hidden=None):
    count = playing_count(players, app, hidden)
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

def see(players, members, guild_id, presence, app=DEFAULT_APP, ranks=None, state_path="", hidden=None,
        storage_key="", sheets=None, sheet_hidden=None):
    presence = as_dict(presence)
    user = as_dict(presence.get("user"))
    user_id = user.get("id")
    if not isinstance(user_id, str) or not user_id:
        return
    if hidden and user_id in hidden:
        players.get(guild_id, {}).pop(user_id, None)
        if ranks is not None and forget_ranks(ranks, user_id) and state_path:
            save_ranks(ranks, state_path, storage_key)
        return
    name = (members.get(guild_id) or {}).get(user_id) or display_name({"user": user})
    kept = {"status": presence.get("status") or "",
            "activities": [kept_card(a) for a in as_list(presence.get("activities"))]}
    held = players.setdefault(guild_id, {})
    first = user_id not in held
    held[user_id] = (name, kept)
    if ranks is not None:
        card = card_of(kept, app)
        sheet = (fresh_sheet(sheets, user_id)
                 if sheets is not None and str(user_id) not in (sheet_hidden or set()) else None)
        if card is not None and update_ranks(ranks, user_id, name, card, sheet=sheet):
            if state_path:
                save_ranks(ranks, state_path, storage_key)
    if first and kept["activities"]:
        count = len(kept["activities"])
        print("board: first presence in server %s: %s · %d activit%s · %s"
              % (guild_id, kept["status"], count, "y" if count == 1 else "ies",
                 "card found" if card_of(kept, app) is not None else "no card"), flush=True)

async def keepalive(session, api, token, every, app, players, hidden=None):
    while True:
        await asyncio.sleep(every)
        try:
            print("board: keepalive, up %s, %d playing in %d server(s)"
                  % (duration(time.monotonic() - STARTED), playing_count(players, app, hidden),
                     len(players)), flush=True)
            url = "%s/users/@me" % api
            async with session.get(url, headers={"Authorization": "Bot " + token}) as reply:
                if reply.status != 200:
                    print("board: keepalive: Discord answered %s for the token" % reply.status,
                          flush=True)
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError, RuntimeError) as error:
            print("board: keepalive failed (%s); the next one is in %g seconds" % (error, every),
                  flush=True)

def gateway_close_hint(code):
    try:
        return FATAL_GATEWAY_CLOSES.get(int(code), "")
    except (TypeError, ValueError):
        return ""

def gateway_url(resume_url, fallback):
    url = resume_url.strip() if isinstance(resume_url, str) else ""
    if not url:
        return fallback
    if "?" in url:
        return url
    return url.rstrip("/") + "/?v=10&encoding=json"

def clear_gateway_session(state):
    state["id"] = ""
    state["url"] = ""
    state["seq"] = None
    state["resume"] = False

async def close_on_stop(ws, stop_event):
    await stop_event.wait()
    try:
        await ws.close()
    except (aiohttp.ClientError, OSError, RuntimeError):
        pass

async def beat(ws, every, seq=None):
    while True:
        await asyncio.sleep(every)
        if ws.closed:
            return
        try:
            last = seq.get("v") if isinstance(seq, dict) else None
            await ws.send_json({"op": 1, "d": last})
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
        print("board: set the token in %s, or set DISCORD_TOKEN" % args.config)
        return 2
    try:
        asyncio.run(run(cfg))
    except KeyboardInterrupt:
        pass
    return 0

if __name__ == "__main__":
    sys.exit(main())
