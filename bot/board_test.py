#!/usr/bin/env python3
import asyncio
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import time

from types import SimpleNamespace

from board import (BUILD, COMMANDS, DEFAULT_APP, HELP, MARK, NAMES, PAGE, RANKS_MAX, SHEET_LIFE,
                   SHEET_MAX, as_dict, as_list, board_text, card_of, class_name, command_reply,
                   duration, clean_number, clean_decimal, default_state_path, display_name, facts_of,
                   fresh_sheet, handle, help_page, help_text, player_embed, player_text, invite_text,
                   keep_sheet, kept_card, key_ok, load_ranks, number, online_text,
                   ping_text, playing_count, presence_text, ranks_text, read_config,
                   row_of, save_ranks, see, sheet_app, sheet_of, sheet_gear_name, sheet_rows, sheet_status,
                   short_number, site_base, set_public_url, top_text, trim_ranks, update_ranks,
                   who_text, state_key_warning, client_ip, host_is_local,
                   CLASS_ART_REV, CLASS_COLORS, PLAYER_COLOR, _class_art_rev,
                   allow_rate, compare_text, config_keys, dispatch, forget_ranks, gear_text,
                   load_privacy, load_privacy_state, privacy_path, save_privacy, sheet_age_text,
                   signature_ok, sign_sheet, skills_text, _private_member,
                   component_reply, diagnose_text, help_menu_components, help_back_components,
                   HELP_MENU_ID, HELP_BACK_ID, HELP_PREFIX, lfg_text, session_text, sessions_path,
                   load_sessions, save_sessions, note_session_sheet, week_key, update_rank_season,
                   forget_sessions, clean_lfg, LFG_LIFE,
                   HOST_SESSION, HOST_SESSION_MIN, HOST_CODE_LIFE, GUEST_CODE_LIFE, host_auth_ok,
                   host_signature_ok, sign_host, new_host_state, host_cleanup, host_code,
                   board_data_key, owner_tag, owner_of, open_text, put_host_session,
                   open_host_session, seal_text, serve_sheets, gateway_url,
                   clear_gateway_session, PRIVACY_MAX, gateway_close_hint, log_save_failure,
                   sheet_progress_text, _chacha20_block, _aead_seal, _aead_open)

APP = DEFAULT_APP

def presence(user_id, username, activities=None, status="online"):
    return {"user": {"id": user_id, "username": username, "global_name": username.capitalize()},
            "status": status, "activities": activities or []}

def card(details, state=None, app=APP, large="game", small=None):
    activity = {"name": "Diablo III", "type": 0, "details": details}
    if app:
        activity["application_id"] = app
    if state:
        activity["state"] = state
    if large or small:
        activity["assets"] = {k: v for k, v in (("large_image", large), ("small_image", small)) if v}
    return activity

failed = 0

def check(name, got, want):
    global failed
    if got != want:
        failed += 1
        print("FAIL %s\n  got:  %r\n  want: %r" % (name, got, want))
    else:
        print("ok   %s" % name)

players = {
    "1": ("Arno", presence("1", "arno", [card("New Tristram · Act 1", "Necro · LVL 61")])),
    "2": ("Tide", presence("2", "tide", [card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC")])),
    "3": ("Sam", presence("3", "sam", [{"name": "Overwatch", "type": 0,
                                        "details": "In a match",
                                        "application_id": "356875570916753438"}])),
    "4": ("Kit", presence("4", "kit", [])),
}

board = board_text(players, APP)
print(board)
print()
check("row: story",
      row_of("Arno", card("New Tristram · Act 1", "Necro · LVL 61")),
      "**Arno** — New Tristram · Act 1 · Necro · LVL 61")
check("row: rift",
      row_of("Tide", card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC")),
      "**Tide** — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC")
check("row: menus", row_of("Arno", card("In the menus")), "**Arno** — In the menus")
check("the board has the two players, not the other games", len(board.splitlines()), 6)
check("the board names the game", board.splitlines()[0], "🎲 **Diablo III — who is playing**")
check("the board puts a blank line under the title", board.splitlines()[1], "")
check("the board sorts by name", board.splitlines()[2].startswith("🎲 **Arno**"), True)
check("the board counts the players", board.splitlines()[-1], "_2 playing_")
check("the board puts a blank line before the count", board.splitlines()[-2], "")
check("no card for another game", card_of(players["3"][1], APP), None)
check("no card for no activity", card_of(players["4"][1], APP), None)
check("shape: a non-dict is empty", as_dict("bad"), {})
check("shape: a non-list is empty", as_list("bad"), [])
check("shape: bad activities are not a card", card_of({"activities": "bad"}, APP), None)
check("shape: bad assets keep the text",
      kept_card({"name": "Diablo III", "assets": "bad", "party": "bad"}),
      {"name": "Diablo III"})
bad_players = {}
see(bad_players, {}, "10", {"user": "bad", "activities": "bad"})
check("shape: a bad presence is ignored", bad_players, {})
check("shape: a bad user gives a name", display_name({"user": "bad"}), "?")
asyncio.run(handle(None, None, "bad", {}, {}, APP))
check("shape: a bad interaction is ignored", True, True)

no_app = card("New Tristram · Act 1", "Necro · LVL 61", app=None,
              large="act1", small="diff_torment6")
check("a card with no app id is still ours", card_of({"activities": [no_app]}, APP), no_app)
check("another game with a picture is not ours",
      card_of({"activities": [{"name": "X", "application_id": "1", "details": "hi",
                               "assets": {"large_image": "cover"}}]}, APP), None)

plain = card("In the menus", app=APP, large=None)
check("a card with the app id counts even without pictures",
      card_of({"activities": [plain]}, APP), plain)
with_pictures = card("In the menus", app=APP, large="game")
check("a card with the app id and the pictures is ours",
      card_of({"activities": [with_pictures]}, APP), with_pictures)
check("a card with pictures and no app id is ours",
      card_of({"activities": [card("In the menus", app=None, large="game")]}, APP) is not None, True)
asset_card = {"name": "Diablo III Ultimate Evil Edition", "application_id": APP,
              "details": "Idle in the menus",
              "assets": {"large_image": "1581560428398387271"}}
check("the real card, with an asset id as its picture",
      card_of({"activities": [asset_card]}, APP), asset_card)
check("an asset id and no app id still counts",
      card_of({"activities": [{"details": "Idle in the menus",
                                "assets": {"large_image": "1581560428398387271"}}]}, APP)
      is not None, True)
check("another app with an id of its own is not ours",
      card_of({"activities": [{"application_id": "356", "details": "x",
                                "assets": {"large_image": "1581560428398387271"}}]}, APP), None)

check("empty board", board_text({}, APP),
      "🎲 **Diablo III — who is playing**\n\n🎲 nobody is playing right now.")

two = {"10": {"1": players["1"]}, "20": {"2": players["2"]}}
lines = online_text(two, APP).splitlines()
check("online: title", lines[0], "🌐 **Diablo III — all servers**")
check("online: two rows", len(lines), 6)
check("online: no server name anywhere", any("(" in line for line in lines), False)
check("online: a member in two servers is listed once",
      len(online_text({"10": {"1": players["1"]}, "20": {"1": players["1"]}}, APP).splitlines()), 5)
check("online: nobody", online_text({}, APP),
      "🌐 **Diablo III — all servers**\n\n🌐 nobody is playing right now.")

helped = help_text()
check("help names every command", all("/%s" % name in helped for name in NAMES), True)
check("help shows each command's own character",
      all("%s **/%s**" % (MARK[name], name) in helped for name in NAMES), True)
check("every command has its own character", len(set(MARK.values())), len(NAMES))
check("help says server names are not shown", "Server names are never shown" in helped, True)
check("help names the Discord setting", "Friends & All Servers" in helped, True)
check("help points to command pages",
      "Use `/help` (`/command`) to view more of that command." in helped, True)
check("help keeps debug details out of the list",
      all(part not in helped for part in (
          "never posts a message on its own",
          "writes its own work to its log",
          "Bot permissions cannot change that",
          "Every command except /online reads only this server.")), True)
check("help is short enough for one message", len(helped) < 1900, True)

debug = presence_text(players, APP)
check("presence: names every member in the server data", debug.count("**") >= 8, True)
check("presence: says when the card was found", "✔ card" in debug, True)
check("presence: says when it was not", "no card" in debug, True)
check("presence: shows line 2 of a found card", "'Barb · LVL 70 · Paragon 812 · HC'" in debug, True)
check("presence: a member with no card lists the activity", "pictures None / None" in debug, True)
check("presence: a card with the app id alone says there is no text",
      "✔ card · no text" in presence_text(
          {"1": ("Arno", {"status": "online", "activities": [{"application_id": APP}]})},
          APP), True)
check("presence: empty", presence_text({}, APP),
      "🔍 **What the bot sees**\n\n🔍 no member data yet. Try again in a moment.")
check("presence: another member's other activities are summarized only",
      [part in presence_text({"3": players["3"]}, APP, detail=False)
       for part in ("no card · 1 other activity", "Overwatch", "In a match", "pictures")],
      [True, False, False, False])
check("presence: the caller keeps their own activity details",
      "Overwatch" in presence_text({"3": players["3"]}, APP), True)
check("presence help names the sheet status", "sheet" in help_page("presence").lower(), True)

check("presence: the bot itself is left out",
      "Diablo Bot" not in presence_text({"9": ("Diablo Bot", presence("9", "bot"))}, APP, "9"), True)

async def ping_check():
    class Fake:
        async def ping(self):
            return None
    return await ping_text(Fake())
ping_shown = asyncio.run(ping_check())
check("ping: shows the build stamp", "Build `%s`." % BUILD in ping_shown, True)

check("count: the two playing members", playing_count({"10": players}, APP), 2)
check("count: a member in two servers is one person",
      playing_count({"10": {"1": players["1"]}, "20": {"1": players["1"]}}, APP), 1)
check("count: nobody", playing_count({}, APP), 0)
check("count: an empty server does not add", playing_count({"10": {}, "20": {}}, APP), 0)

check("number: a good value is kept", number({"keepalive": "300"}, "keepalive", 600, 1), 300.0)
check("number: text uses the default", number({"keepalive": "abc"}, "keepalive", 600, 1), 600.0)
check("number: zero is lifted to the floor", number({"keepalive": "0"}, "keepalive", 600, 1), 1.0)
check("number: a missing setting uses the default", number({}, "keepalive", 600, 1), 600.0)
check("number: nan uses the default", number({"keepalive": "nan"}, "keepalive", 600, 1), 600.0)
check("number: infinity uses the default", number({"keepalive": "inf"}, "keepalive", 600, 1), 600.0)
check("duration: seconds", duration(42), "42s")
check("duration: an hour", duration(3 * 3600 + 12 * 60), "3h 12m")
check("duration: two days", duration(2 * 86400 + 4 * 3600), "2d 4h")

check("facts: the whole line",
      facts_of(card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC")),
      {"class": "Barbarian", "level": 70, "paragon": 812, "hardcore": True, "rift": 87})
check("facts: a story card has no rift",
      facts_of(card("New Tristram · Act 1", "Necro · LVL 61"))["rift"], 0)
check("facts: no paragon and no HC",
      facts_of(card("In the menus", "Wizard · LVL 70")),
      {"class": "Wizard", "level": 70, "paragon": 0, "hardcore": False, "rift": 0})
check("facts: a missing second line", facts_of(card("In the menus"))["class"], "")
check("class: the full name", class_name("Demon Hunter"), "Demon Hunter")
check("class: the short name", class_name("WD"), "Witch Doctor")
check("class: another word is not one", class_name("Act 1"), "")

check("top: class filter", top_text(players, wanted_class="Necro"),
      "🏆 **Diablo III — Necromancer (by Paragon)**\n\n"
      "🏆 1. **Arno** — New Tristram · Act 1 · Necro · LVL 61")
check("top: nobody on a class", top_text(players, wanted_class="Wizard"),
      "🏆 **Diablo III — Wizard (by Paragon)**\n\n🏆 nobody is playing right now.")
check("top: hardcore only", top_text(players, hardcore=True),
      "🏆 **Diablo III — hardcore (by Paragon)**\n\n"
      "🏆 1. **Tide** — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC")
check("top: softcore only", top_text(players, hardcore=False),
      "🏆 **Diablo III — softcore (by Paragon)**\n\n"
      "🏆 1. **Arno** — New Tristram · Act 1 · Necro · LVL 61")
check("top: Paragon 800 and above", top_text(players, minimum=800),
      "🏆 **Diablo III — Paragon 800 and above (by Paragon)**\n\n"
      "🏆 1. **Tide** — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC")
check("top: above the best", top_text(players, minimum=900),
      "🏆 **Diablo III — Paragon 900 and above (by Paragon)**\n\n"
      "🏆 nobody is playing right now.")
check("top: nobody in a rift", top_text({"1": players["1"]}, rift_only=True),
      "🏆 **Diablo III — Greater Rifts now (by Paragon)**\n\n🏆 nobody is playing right now.")
check("top: only the rift", top_text(players, rift_only=True),
      "🏆 **Diablo III — Greater Rifts now (by Paragon)**\n\n"
      "🏆 1. **Tide** — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC")
check("top: combined filters", top_text(players, wanted_class="Barb", hardcore=True,
                                        minimum=800, rift_only=True),
      "🏆 **Diablo III — Greater Rifts now · Barbarian · hardcore · Paragon 800 and above "
      "(by Paragon)**\n\n🏆 1. **Tide** — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC")
check("top: Paragon first", top_text(players).splitlines()[2].startswith("🏆 1. **Tide**"), True)
level_order = {
    "1": ("A", presence("1", "a", [card("In the menus", "Wizard · LVL 70 · Paragon 10")])),
    "2": ("B", presence("2", "b", [card("In the menus", "Wizard · LVL 20 · Paragon 900")])),
}
check("top: level first beats Paragon",
      top_text(level_order, "level").splitlines()[2].startswith("🏆 1. **A**"), True)
check("top: name first", top_text(players, "name").splitlines()[2].startswith("🏆 1. **Arno**"), True)
check("top: each numbered entry has its own line",
      top_text(players).splitlines()[2:],
      ["🏆 1. **Tide** — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC",
       "🏆 2. **Arno** — New Tristram · Act 1 · Necro · LVL 61"])
check("top: no line holds two entries",
      all(line.count("🏆 ") <= 1 for line in top_text(players).splitlines()), True)
check("who: one member's card", who_text({"10": players}, {}, "10", "2"),
      "👤 **Tide** — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC")
check("who: here but not playing", who_text({"10": players}, {}, "10", "4"),
      "👤 **Kit** — is here, but not playing Diablo III now.")
check("who: not in this server",
      who_text({"10": players}, {}, "10", "9").endswith("is not in this server."), True)
check("who: an id with no name at all", who_text({"10": players}, {}, "10", "77"),
      "👤 That member — is not in this server.")
check("me: an id card of your own",
      who_text({"10": players}, {}, "10", "2", mark="🪪").startswith("🪪 **Tide**"), True)

check("player: the sheet of one member", player_text({"10": players}, {}, "10", "2"),
      "📋 **Diablo III — Tide**\n\n📋 **Where** — Greater Rift 87\n"
      "📋 **Hero** — Barb · LVL 70 · Paragon 812 · HC\n\n"
      "_No gear and no stats yet: the mod has not sent a sheet. "
      "A Discord card has no room for them._")
check("player: one row per line, never one long line",
      all(line.count("**") <= 2 for line in player_text({"10": players}, {}, "10", "2").splitlines()),
      True)
check("player: here but not playing", player_text({"10": players}, {}, "10", "4"),
      "📋 **Kit** — is here, but not playing Diablo III now.")
check("player: not in this server",
      player_text({"10": players}, {}, "10", "9").endswith("is not in this server."), True)
check("player: an id with no name at all", player_text({"10": players}, {}, "10", "77"),
      "📋 That member — is not in this server.")
rich = card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC")
rich["assets"] = {"large_image": "rift", "small_image": "diff_torment13",
                  "large_text": "The Fallen Star", "small_text": "Torment XIII"}
rich["party"] = {"id": "d3", "size": [2, 4]}
rich_kept = kept_card(rich)
check("player: the hovers and the bar survive the trim",
      sorted(rich_kept["assets"]),
      ["large_image", "large_text", "small_image", "small_text"])
check("player: the difficulty, the mission and the group",
      sheet_rows(rich_kept)[2:],
      ["**Difficulty** — Torment XIII", "**Mission** — The Fallen Star",
       "**Group** — 2 of 4 players"])
progress = card("Greater Rift 87", "Barb · LVL 70")
progress["party"] = {"size": [45, 100]}
check("player: the rift's progress bar", sheet_rows(progress), ["**Where** — Greater Rift 87",
                                                              "**Hero** — Barb · LVL 70",
                                                              "**Rift progress** — 45%"])
level = card("New Tristram · Act 1", "Necro · LVL 12")
level["party"] = {"size": [9, 100]}
check("player: the level's progress bar", sheet_rows(level)[-1], "**Level progress** — 9%")
posted = {"v": 1, "user": "2", "hero": "Kadala", "damage": 4270000, "toughness": 31000000,
          "healing": 120000, "mainstat": 21400, "long": "x" * 500,
          "items": [{"slot": "Head", "name": "Mask of the Searing Sky", "junk": "x"},
                    {"slot": "Right Hand", "name": "The Furnace"},
                    {"slot": "Feet", "name": ""}]}
sheet = sheet_of(posted)
check("sheet: the hero and the four numbers",
      [sheet["hero"], sheet["damage"], sheet["toughness"], sheet["mainstat"]],
      ["Kadala", 4270000, 31000000, 21400])
check("sheet: two items, and the one with no name is dropped",
      sheet["items"], [{"slot": "Head", "name": "Mask of the Searing Sky"},
                       {"slot": "Right Hand", "name": "The Furnace"}])
check("sheet: an unknown field is dropped", "long" in sheet, False)
newer = sheet_of({"v": 3, "user": "2", "hero": "Kadala", "class": "Barbarian", "new_field": "x"})
check("sheet: a newer version is read with the version 2 fields",
      [newer.get("v"), newer.get("class"), "new_field" in newer], [2, "Barbarian", False])
check("sheet: version 0 is refused", sheet_of({"v": 0, "user": "2"}), None)
check("sheet: a negative version is refused", sheet_of({"v": -1, "user": "2"}), None)
check("sheet: a text version is refused", sheet_of({"v": "2", "user": "2"}), None)
check("sheet: a decimal version is refused", sheet_of({"v": 2.0, "user": "2"}), None)
check("sheet: a boolean version is refused", sheet_of({"v": True, "user": "2"}), None)
check("sheet: version 2 is taken", sheet_of({"v": 2, "user": "2"})["v"], 2)
check("sheet: version 1 drops version 2 fields",
      sorted(sheet_of({"v": 1, "user": "2", "class": "Barbarian", "season": 34})),
      ["damage", "healing", "hero", "items", "mainstat", "toughness", "user"])
check("sheet: a user id is needed", sheet_of({"v": 1, "user": "Tide"}), None)
check("sheet: a huge number is dropped",
      sheet_of({"v": 1, "user": "2", "damage": 1 << 60})["damage"], 0)
check("sheet: a huge integer does not overflow",
      sheet_of({"v": 1, "user": "2", "damage": 10 ** 400})["damage"], 0)
check("decimal: a huge integer is refused", clean_decimal(10 ** 400), None)
check("decimal: a huge float is refused", clean_decimal(1e308), None)
check("sheet: a text keeps one line",
      sheet_of({"v": 1, "user": "2", "hero": "Ka\ndala"})["hero"], "Ka dala")
check("sheet: a long text is cut",
      len(sheet_of({"v": 1, "user": "2", "hero": "x" * 90})["hero"]), 30)
check("sheet: items must be a list",
      sheet_of({"v": 1, "user": "2", "items": "not a list"}), None)
check("number: 950", short_number(950), "950")
check("number: 21.4k", short_number(21400), "21.4k")
check("number: 4.27M", short_number(4270000), "4.27M")
check("number: 1.02B", short_number(1020000000), "1.02B")

MOD_SHEET = ('{"v":1,"user":"123456789012345678","hero":"Kadala",'
             '"damage":4270000,"toughness":31000000,"healing":120000,'
             '"mainstat":21400,"items":[{"slot":"Head","name":"Mask of the Searing Sky"},'
             '{"slot":"Right Hand","name":"The Furnace"}]}')
from_mod = sheet_of(json.loads(MOD_SHEET))
check("sheet: the mod's own JSON is taken",
      [from_mod["hero"], from_mod["damage"], from_mod["items"][1]["name"]],
      ["Kadala", 4270000, "The Furnace"])
MOD_SHEET2_CPP = ('{"v":2,"user":"123456789012345678","hero":"Kadala",'
                  '"damage":4270000,"toughness":31000000,"healing":120000,"mainstat":21400,'
                  '"class":"Barbarian","level":70,"paragon":812,"hardcore":true,'
                  '"season":34,"played_seconds":123456,"deaths":42,'
                  '"currency":{"gold":123456789,"blood_shards":1200},'
                  '"session":{"monsters":100,"elites":5,"gold":50000},'
                  '"stats":{"attack_speed":1.8,"crit_chance":55.0,"crit_damage":480.0,'
                  '"cooldown_reduction":35.0,"area_damage":80.0,"life":650000,'
                  '"armor":9000,"all_resist":1200},'
                  '"skills":{"active":[{"name":"Bash","rune":"Punish"},'
                  '{"name":"Whirlwind"}],"passive":["Ruthless","Berserker Rage"]},'
                  '"items":[{"slot":"Head","name":"Mask of the Searing Sky",'
                  '"quality":9,"ancient":true,"primal":false},{"slot":"Right Hand",'
                  '"name":"The Furnace","quality":9,"ancient":true,"primal":true}]}')
from_cpp = sheet_of(json.loads(MOD_SHEET2_CPP))
check("sheet: the mod's exact v2 JSON is taken",
      [from_cpp["hero"], from_cpp["class"], from_cpp["season"], from_cpp["played_seconds"],
       from_cpp["deaths"], from_cpp["skills"]["active"][1], from_cpp["items"][1]["quality"]],
      ["Kadala", "Barbarian", 34, 123456, 42, {"name": "Whirlwind"}, 9])
check("sheet: the mod's v2 JSON carries no party field", "party" in from_cpp, False)
check("key: no key set refuses every POST", key_ok("", ""), False)
check("key: no key set refuses a key too", key_ok("", "anything"), False)
check("key: a missing header is refused", key_ok("secret", None), False)
check("key: a wrong key is refused", key_ok("secret", "Secret"), False)
check("key: the key is taken", key_ok("secret", "secret"), True)
check("key: a key with non-ASCII text is compared as bytes", key_ok("s\u00e9cret", "s\u00e9cret"), True)
check("key: a wrong non-ASCII key is refused", key_ok("s\u00e9cret", "secret"), False)
check("key: a non-string key is refused", key_ok(123, "123"), False)
check("key: a list takes any listed key", key_ok(["old", "new"], "new"), True)
check("key: a list refuses another key", key_ok(["old", "new"], "other"), False)
check("keys: config reads sheet_key and the comma list",
      config_keys({"sheet_key": "a, b", "sheet_keys": "b,c"}), ["a", "b", "c"])
body = '{"v":2,"user":"2"}'
ts = 1700000000
sig = sign_sheet("secret", ts, body)
check("signature: a valid signature is accepted",
      signature_ok(["secret"], {"X-Sheet-Signature": sig, "X-Sheet-Time": str(ts)},
                   body.encode(), now=ts + 10), True)
check("signature: no headers still works for an old mod",
      signature_ok(["secret"], {}, body.encode(), now=ts), True)
check("signature: a wrong signature is refused",
      signature_ok(["secret"], {"X-Sheet-Signature": "0" * 64, "X-Sheet-Time": str(ts)},
                   body.encode(), now=ts), False)
check("signature: a stale time is refused",
      signature_ok(["secret"], {"X-Sheet-Signature": sig, "X-Sheet-Time": str(ts)},
                   body.encode(), now=ts + 301), False)
check("signature: a time without a signature is refused",
      signature_ok(["secret"], {"X-Sheet-Time": str(ts)}, body.encode(), now=ts), False)
check("signature: another key does not sign",
      signature_ok(["other"], {"X-Sheet-Signature": sig, "X-Sheet-Time": str(ts)},
                   body.encode(), now=ts), False)
hits = {}
check("rate: under the limit is accepted",
      [allow_rate(hits, "ip", 2, now=100), allow_rate(hits, "ip", 2, now=101)], [True, True])
check("rate: at the limit is refused", allow_rate(hits, "ip", 2, now=102), False)
check("rate: after the window it is accepted", allow_rate(hits, "ip", 2, now=161), True)
check("privacy: path beside the state file", privacy_path("/tmp/board_state.json"),
      "/tmp/board_state.privacy.json")
with tempfile.TemporaryDirectory() as tmp:
    ppath = privacy_path(os.path.join(tmp, "board_state.json"))
    check("privacy: save without a key is refused", save_privacy({"2"}, ppath), False)
    with open(ppath, "w", encoding="utf-8") as f:
        f.write('{"version":1,"hidden":["2"]}')
    loaded_privacy = load_privacy(ppath, "state-secret")
    raw_privacy = open(ppath, encoding="utf-8").read()
    check("privacy: legacy plaintext loads and becomes encrypted",
          [loaded_privacy, "\"2\"" in raw_privacy, '"encrypted"' in raw_privacy],
          [{"2"}, False, True])
    check("privacy: wrong key does not reveal the hidden list",
          load_privacy(ppath, "other-secret"), set())
    check("privacy: wrong key keeps a backup", os.path.isfile(ppath + ".bad"), True)
check("crypto: seal and open round trip",
      open_text(seal_text("hello", "key", "label"), "key", "label"), "hello")
check("crypto: wrong key gives no text",
      open_text(seal_text("hello", "key", "label"), "other", "label"), None)
_sealed_hello = seal_text("hello", "key", "label")
_bad_hello = ("B" if _sealed_hello[0] != "B" else "C") + _sealed_hello[1:]
check("crypto: a changed byte gives no text", open_text(_bad_hello, "key", "label"), None)
check("crypto: RFC 8439 ChaCha20 block vector",
      _chacha20_block(bytes(range(32)), 1, bytes.fromhex("000000090000004a00000000")).hex(),
      "10f1e7e4d13b5915500fdd1fa32071c4c7d1f4c733c068030422aa9ac3d46c4e"
      "d2826446079faa0914c2d705d98b02a2b5129cd1de164eb9cbd083e8a2503c4e")
_rfc_key = bytes(range(0x80, 0xA0))
_rfc_nonce = bytes.fromhex("070000004041424344454647")
_rfc_aad = bytes.fromhex("50515253c0c1c2c3c4c5c6c7")
_rfc_plain = (b"Ladies and Gentlemen of the class of '99: If I could offer you "
              b"only one tip for the future, sunscreen would be it.")
_rfc_sealed = bytes.fromhex(
    "d31a8d34648e60db7b86afbc53ef7ec2a4aded51296e08fea9e2b5a736ee62d6"
    "3dbea45e8ca9671282fafb69da92728b1a71de0a9e060b2905d6a5b67ecd3b36"
    "92ddbd7f2d778b8c9803aee328091b58fab324e4fad675945585808b4831d7bc"
    "3ff4def08e4b7a9de576d26586cec64b6116"
    "1ae10b594f09e26a7e902ecbd0600691")
check("crypto: RFC 8439 ChaCha20-Poly1305 AEAD vector",
      _aead_seal(_rfc_key, _rfc_nonce, _rfc_plain, _rfc_aad), _rfc_sealed)
check("crypto: RFC 8439 AEAD open returns the plaintext",
      _aead_open(_rfc_key, _rfc_nonce, _rfc_sealed, _rfc_aad), _rfc_plain)
check("crypto: RFC 8439 AEAD open rejects a changed tag",
      _aead_open(_rfc_key, _rfc_nonce, _rfc_sealed[:-1] + bytes([_rfc_sealed[-1] ^ 1]),
                 _rfc_aad), None)
_save_buf = io.StringIO()
with contextlib.redirect_stdout(_save_buf):
    _save_first = log_save_failure(("test", "throttle"), "board: cannot save the test file (x)", now=100)
    _save_second = log_save_failure(("test", "throttle"), "board: cannot save the test file (x)", now=130)
    _save_third = log_save_failure(("test", "throttle"), "board: cannot save the test file (x)", now=161)
check("save log: repeated failures are throttled",
      [_save_first, _save_second, _save_third, _save_buf.getvalue().count("cannot save")],
      [True, False, True, 2])
check("privacy: forget ranks for one user",
      forget_ranks({"2:h": {}, "2:s": {}, "1:s": {}}, "2"), True)
check("privacy: hidden member text",
      _private_member(MARK["who"], "?", {"2"}, "2"),
      "👤 **That member** — keeps player data private.")
compact_board = board_text(players, APP, hidden={"2"}, compact=True)
check("compact board: short lines and hidden member left out",
      ["Tide" in compact_board, "New Tristram · Act 1" in compact_board], [False, True])
check("bad presence: a non-text card is read as empty, not a crash",
      [row_of("Tide", {"details": 5, "state": 7}),
       facts_of({"details": 5, "state": 7})["class"]],
      ["**Tide**", ""])
bad_card = kept_card({"application_id": 12, "details": 5, "state": ["x"],
                      "assets": {"large_image": 5, "small_text": "Torment I"}})
check("bad presence: only string fields are kept",
      [bad_card.get("details"), bad_card.get("state"), bad_card["assets"]],
      [None, None, {"small_text": "Torment I"}])

MOD_SHEET2 = ('{"v":2,"user":"123456789012345678","hero":"Kadala",'
              '"damage":4270000,"toughness":31000000,"healing":120000,'
              '"mainstat":21400,"class":"Barbarian","level":70,"paragon":812,'
              '"hardcore":true,"season":34,"played_seconds":3661,"deaths":42,'
              '"currency":{"gold":123456789,"blood_shards":1200},'
              '"session":{"monsters":100,"elites":5,"gold":50000},'
              '"party":["Tide","Arno"],'
              '"stats":{"attack_speed":1.8,"crit_chance":55.0,"crit_damage":480.0,'
              '"cooldown_reduction":35.0,"area_damage":80.0,"life":650000,'
              '"armor":9000,"all_resist":1200},'
              '"skills":{"active":[{"name":"Bone Spear","rune":"Blood Spear"},'
              '{"name":"Skeletal Mage","rune":"Gift of Death"}],'
              '"passive":["Stand Alone","Final Service"]},'
              '"items":[{"slot":"Head","name":"Mask of the Searing Sky","quality":9,'
              '"ancient":true},{"slot":"Right Hand","name":"The Furnace","primal":true}]}')
v2 = sheet_of(json.loads(MOD_SHEET2))
check("sheet v2: class, level, paragon, hardcore, season",
      [v2["class"], v2["level"], v2["paragon"], v2["hardcore"], v2["season"]],
      ["Barbarian", 70, 812, True, 34])
check("sheet v2: played time, deaths, currency and session",
      [v2["played_seconds"], v2["deaths"], v2["currency"], v2["session"]],
      [3661, 42, {"gold": 123456789, "blood_shards": 1200},
       {"monsters": 100, "elites": 5, "gold": 50000}])
check("sheet v2: stats keep decimals and whole numbers",
      [v2["stats"]["attack_speed"], v2["stats"]["crit_chance"], v2["stats"]["life"]],
      [1.8, 55.0, 650000])
check("sheet v2: skills keep active runes and passives",
      v2["skills"], {"active": [{"name": "Bone Spear", "rune": "Blood Spear"},
                                {"name": "Skeletal Mage", "rune": "Gift of Death"}],
                     "passive": ["Stand Alone", "Final Service"]})
check("sheet v2: item quality marks", v2["items"],
      [{"slot": "Head", "name": "Mask of the Searing Sky", "quality": 9, "ancient": True},
       {"slot": "Right Hand", "name": "The Furnace", "primal": True}])
check("sheet v2: party names sent by the mod are dropped", "party" in v2, False)
check("gear: quality names map the known levels",
      [sheet_gear_name({"slot": "Head", "quality": 9}),
       sheet_gear_name({"slot": "Hands", "quality": 11}),
       sheet_gear_name({"slot": "Feet", "quality": 6}),
       sheet_gear_name({"slot": "Waist", "quality": 1}),
       sheet_gear_name({"slot": "Wrist", "quality": 70})],
      ["Head · Legendary", "Hands · Set", "Feet · Rare", "Waist", "Wrist"])
check("sheet v2: an unknown quality number is left out",
      sheet_of({"v": 2, "user": "2", "items": [{"slot": "Head", "name": "Mask",
                                                    "quality": 70}]})["items"],
      [{"slot": "Head", "name": "Mask"}])
bad_v2 = sheet_of({"v": 2, "user": "2", "class": 5, "level": "70", "paragon": -1,
                   "hardcore": "yes", "season": float("nan"), "played_seconds": -5,
                   "deaths": "many", "currency": "gold", "session": [],
                   "stats": {"attack_speed": "fast", "crit_chance": -1, "life": float("inf"),
                             "armor": 9000},
                   "skills": {"active": "bad", "passive": ["Stand Alone", 5, ""]},
                   "items": [{"slot": "Head", "name": "Mask", "quality": "high",
                              "ancient": "yes", "primal": False}]})
check("sheet v2: wrong fields are left out without breaking the card",
      [bad_v2["hero"], bad_v2["items"], bad_v2["stats"], bad_v2["skills"]],
      ["", [{"slot": "Head", "name": "Mask"}], {"armor": 9000},
       {"passive": ["Stand Alone"]}])
check("sheet v2: no v2 keys on a broken optional field",
      [key for key in ("class", "level", "paragon", "hardcore", "season", "played_seconds",
                       "deaths", "currency", "session") if key in bad_v2], [])
check("sheet v2: rift tier and progress are kept",
      [sheet_of({"v": 2, "user": "2", "rift_tier": 120, "rift_progress": 63}).get("rift_tier"),
       sheet_of({"v": 2, "user": "2", "rift_tier": 120, "rift_progress": 63}).get("rift_progress")],
      [120, 63])
check("sheet v2: zero rift fields are kept as zero",
      [sheet_of({"v": 2, "user": "2", "rift_tier": 0, "rift_progress": 0}).get("rift_tier"),
       sheet_of({"v": 2, "user": "2", "rift_tier": 0, "rift_progress": 0}).get("rift_progress")],
      [0, 0])
check("sheet v2: out of range rift fields are dropped",
      [sheet_of({"v": 2, "user": "2", "rift_tier": 151, "rift_progress": 101}).get("rift_tier"),
       sheet_of({"v": 2, "user": "2", "rift_tier": 151, "rift_progress": 101}).get("rift_progress")],
      [None, None])
check("sheet v2: bad type rift fields are dropped",
      [sheet_of({"v": 2, "user": "2", "rift_tier": True,
                 "rift_progress": "50"}).get("rift_tier"),
       sheet_of({"v": 2, "user": "2", "rift_tier": True,
                 "rift_progress": "50"}).get("rift_progress")], [None, None])
check("sheet v1: rift fields are dropped",
      "rift_tier" in sheet_of({"v": 1, "user": "2", "rift_tier": 120}), False)
check("sheet v2: rift fields in the progress line",
      "Greater Rift 120 (63%)" in sheet_progress_text(
          {"v": 2, "rift_tier": 120, "rift_progress": 63}), True)
capped_v2 = sheet_of({"v": 2, "user": "2", "skills": {
    "active": [{"name": "A%d" % n} for n in range(9)],
    "passive": ["P%d" % n for n in range(7)]}})
check("sheet v2: skills are capped at 6 active and 4 passive",
      [len(capped_v2["skills"]["active"]), len(capped_v2["skills"]["passive"])], [6, 4])
check("sheet v2: long skill text is cut",
      len(sheet_of({"v": 2, "user": "2", "skills": {
          "active": [{"name": "x" * 90, "rune": "y" * 90}]}})["skills"]["active"][0]["name"]), 32)

sheets = {}
keep_sheet(sheets, sheet)
with_sheet = player_text({"10": players}, {}, "10", "2", APP, fresh_sheet(sheets, "2"))
check("sheet: /player puts the hero's name in the title", with_sheet.splitlines()[0],
      "📋 **Diablo III — Tide (Kadala)**")
check("sheet: /player shows the numbers and the gear",
      [line for line in with_sheet.splitlines()
       if any(word in line for word in ("Damage", "Toughness", "Healing", "Main stat",
                                        "Head", "Right Hand"))],
      ["📋 **Damage** — 4.27M", "📋 **Toughness** — 31.00M", "📋 **Healing** — 120.0k",
       "📋 **Main stat** — 21.4k", "📋 **Head** — Mask of the Searing Sky",
       "📋 **Right Hand** — The Furnace"])
check("sheet: /player has no source note when a sheet is present",
      "come from the mod" not in with_sheet, True)
card_embed = player_embed({"10": players}, {}, "10", "2", APP, fresh_sheet(sheets, "2"),
                        "https://bot.example")
check("embed: the card title and the hero", card_embed["title"],
      "Diablo III — Tide (Kadala)")
check("embed: the colour is the class colour", card_embed["color"], CLASS_COLORS["Barbarian"])
check("embed: the class thumbnail is served by the bot", card_embed["thumbnail"],
      {"url": "https://bot.example/class/barbarian.png?v=" + CLASS_ART_REV})
check("class art rev: a short hash of the class pictures",
      (len(CLASS_ART_REV) == 8 and all(c in "0123456789abcdef" for c in CLASS_ART_REV)), True)
with tempfile.TemporaryDirectory() as art_tmp:
    art_src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "classes")
    for art_name in os.listdir(art_src):
        if art_name.endswith(".png"):
            shutil.copyfile(os.path.join(art_src, art_name), os.path.join(art_tmp, art_name))
    art_before = _class_art_rev(art_tmp)
    with open(os.path.join(art_tmp, "barbarian.png"), "ab") as art_file:
        art_file.write(b"\0")
    check("class art rev: changes when a picture changes", _class_art_rev(art_tmp) != art_before, True)
check("embed: the gear is inline, one field for each item",
      [f for f in card_embed["fields"] if f["name"] in ("Head", "Right Hand")],
      [{"name": "Head", "value": "Mask of the Searing Sky", "inline": True},
       {"name": "Right Hand", "value": "The Furnace", "inline": True}])
check("embed: the stats are fields too",
      [f["value"] for f in card_embed["fields"] if f["name"] == "Damage"], ["4.27M"])
check("embed: no footer when a sheet is present", "footer" in card_embed, False)
v2_sheets = {}
v2_tide = dict(v2, user="2")
keep_sheet(v2_sheets, v2_tide)
v2_embed = player_embed({"10": players}, {}, "10", "2", APP, fresh_sheet(v2_sheets, "2"),
                        "https://bot.example")
check("embed v2: title and class colour", [v2_embed["title"], v2_embed["color"]],
      ["Diablo III — Tide (Kadala)", CLASS_COLORS["Barbarian"]])
check("embed v2: stats, skills and gear fields",
      [(f["name"], f["value"]) for f in v2_embed["fields"]
       if f["name"] in ("Offence", "Defence", "Skills", "Head · Ancient", "Right Hand · Primal")],
      [("Offence", "Attack speed 1.8 · Crit chance 55% · Crit damage 480% · Cooldown 35% · Area damage 80%"),
       ("Defence", "Life 650.0k · Armor 9.00k · All resist 1.20k"),
       ("Skills", "Active: Bone Spear (Blood Spear) · Skeletal Mage (Gift of Death)\nPassive: Stand Alone · Final Service"),
       ("Head · Ancient", "Mask of the Searing Sky"),
       ("Right Hand · Primal", "The Furnace")])
check("embed v2: progress is in the footer", v2_embed["footer"]["text"],
      "Played 1h 1m · Deaths 42 · Season 34 · Gold 123.46M · Blood shards 1.20k · "
      "Session: 100 monsters, 5 elites, 50.0k gold")
check("embed v2: no note when a sheet is present",
      "has not sent a sheet" in v2_embed["footer"]["text"], False)
check("embed v2: field and embed limits",
      [len(v2_embed["fields"]) <= 25, len(v2_embed["title"]) <= 256,
       all(len(f["value"]) <= 1024 for f in v2_embed["fields"]),
       sum(len(f["name"]) + len(f["value"]) for f in v2_embed["fields"])
       + len(v2_embed["title"]) + len(v2_embed["author"]["name"])
       + len(v2_embed["footer"]["text"]) <= 6000], [True, True, True, True])
no_state = {"10": {"2": ("Tide", {"status": "online", "activities": [
    {"name": "Diablo III", "application_id": APP, "details": "In the menus"}]})}}
fallback = player_embed(no_state, {}, "10", "2", APP, v2_tide, "https://bot.example")
check("embed v2: hero line, colour and thumbnail from the sheet when the card has none",
      [fallback["fields"][1], fallback["color"], fallback["thumbnail"]],
      [{"name": "Hero", "value": "Barbarian · LVL 70 · Paragon 812 · HC", "inline": True},
       CLASS_COLORS["Barbarian"],
       {"url": "https://bot.example/class/barbarian.png?v=" + CLASS_ART_REV}])
full_card = card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC")
full_card["assets"] = {"large_image": "rift", "small_image": "diff_torment13",
                       "large_text": "The Fallen Star", "small_text": "Torment XIII"}
full_card["party"] = {"size": [2, 4]}
full_sheet = sheet_of({"v": 2, "user": "2", "hero": "Kadala", "damage": 4270000,
                       "toughness": 31000000, "healing": 120000, "mainstat": 21400,
                       "class": "Barbarian", "level": 70, "paragon": 812, "hardcore": True,
                       "season": 34, "played_seconds": 3661, "deaths": 42,
                       "currency": {"gold": 123456789, "blood_shards": 1200},
                       "session": {"monsters": 100, "elites": 5, "gold": 50000},
                       "stats": {"attack_speed": 1.8, "crit_chance": 55.0, "crit_damage": 480.0,
                                 "cooldown_reduction": 35.0, "area_damage": 80.0,
                                 "life": 650000, "armor": 9000, "all_resist": 1200},
                       "skills": {"active": [{"name": "Skill %d" % n, "rune": "Rune %d" % n}
                                             for n in range(6)],
                                  "passive": ["Passive %d" % n for n in range(4)]},
                       "items": [{"slot": "Slot %d" % n, "name": "Item %d" % n,
                                  "quality": 9, "ancient": n % 2 == 0}
                                 for n in range(13)]})
full_embed = player_embed({"10": {"2": ("Tide", presence("2", "tide", [full_card]))}},
                          {}, "10", "2", APP, full_sheet, "https://bot.example")
full_names = [f["name"] for f in full_embed["fields"]]
check("embed v2: a full hero stays inside 25 fields and keeps every section",
      [len(full_names), "Offence" in full_names, "Defence" in full_names,
       "Skills" in full_names, sum(1 for n in full_names if n.startswith("Slot "))],
      [25, True, True, True, 13])
check("embed v2: a full hero stays inside 6000 characters",
      sum(len(f["name"]) + len(f["value"]) for f in full_embed["fields"])
      + len(full_embed["title"]) + len(full_embed["author"]["name"])
      + len(full_embed["footer"]["text"]) <= 6000, True)
v2_text = player_text({"10": players}, {}, "10", "2", APP, v2)
check("player v2: plain text shows stats, skills and progress",
      all(part in v2_text for part in ("**Offence**", "**Defence**", "**Skills**",
                                       "**Head · Ancient**", "**Progress**")), True)
broken_embed = player_embed({"10": players}, {}, "10", "2", APP, bad_v2, "https://bot.example")
check("embed v2: a sheet with only bad fields still shows the card",
      [broken_embed["title"], any(f["name"] == "Where" for f in broken_embed["fields"]),
       "footer" in broken_embed], ["Diablo III — Tide", True, False])
check("embed: no public address, no thumbnail",
      "thumbnail" in player_embed({"10": players}, {}, "10", "2", APP, None, ""), False)
check("embed: no card gives no embed", player_embed({"10": players}, {}, "10", "4"), None)
check("embed: another class colour and thumbnail",
      (player_embed({"10": {"1": players["1"]}}, {}, "10", "1", APP)["color"],
       player_embed({"10": {"1": players["1"]}}, {}, "10", "1", APP, None,
                    "https://b.example")["thumbnail"]),
      (CLASS_COLORS["Necromancer"], {"url": "https://b.example/class/necromancer.png?v=" + CLASS_ART_REV}))
no_class = {"10": {"2": ("Tide", {"status": "online", "activities": [
    {"name": "Diablo III", "application_id": APP, "details": "In the menus"}]})}}
check("embed: no class, no thumbnail and the plain colour",
      player_embed(no_class, {}, "10", "2", APP, None, "https://b.example"),
      {"author": {"name": "📋 /player"}, "title": "Diablo III — Tide", "color": PLAYER_COLOR,
       "fields": [{"name": "Where", "value": "In the menus", "inline": True}],
       "footer": {"text": "No gear and no stats yet: the mod has not sent a sheet. "
                          "A Discord card has no room for them."}})
check("site: a forwarded public address", site_base("https", "bot.example"),
      "https://bot.example")
check("site: a host with a port and an IPv6 address",
      [site_base("https", "bot.example:8443"), site_base("https", "[::1]:8080")],
      ["https://bot.example:8443", "https://[::1]:8080"])
check("site: a bad host is refused", site_base("https", "bad host/x"), "")
check("site: host characters that break a URL are refused",
      [site_base("https", host) for host in ("bot.example@evil", "bot.example?x",
                                               "bot.example#x", "bot.example\\x", "a/b")],
      ["", "", "", "", ""])
check("site: only http and https", site_base("ftp", "bot.example"), "")

def fake_request(remote, headers, scheme="http"):
    return SimpleNamespace(remote=remote, headers=headers, scheme=scheme)

fixed_site = {}
check("site: an explicit public URL is set", set_public_url(fixed_site, "https://bot.example/"), True)
check("site: an explicit public URL is fixed",
      [fixed_site.get("base"), fixed_site.get("fixed")], ["https://bot.example", True])
check("site: a bad explicit public URL is refused", set_public_url({}, "ftp://bot.example"), False)
check("site: a public HTTP URL is refused", set_public_url({}, "http://bot.example"), False)
local_site = {}
check("site: a local HTTP URL is allowed",
      [set_public_url(local_site, "http://localhost:8080"), local_site.get("base")],
      [True, "http://localhost:8080"])
check("site: site_base refuses public HTTP and allows local HTTP",
      [site_base("http", "bot.example"), site_base("http", "localhost:8080")],
      ["", "http://localhost:8080"])
check("site: forwarded host and proto lists use the rightmost value",
      [site_base("http, https", "evil.example, bot.example"),
       site_base("https, http", "bot.example, bot.example")],
      ["https://bot.example", ""])
check("site: local hosts are recognised",
      [host_is_local("bot.example"), host_is_local("localhost:8080"),
       host_is_local("127.0.0.1"), host_is_local("[::1]:80"), host_is_local("::1")],
      [False, True, True, True, True])
check("proxy: off ignores forwarded headers",
      client_ip(fake_request("127.0.0.1", {"X-Forwarded-For": "198.51.100.7"}), ""), "127.0.0.1")
check("proxy: loopback trust reads the rightmost forwarded IP",
      client_ip(fake_request("127.0.0.1", {"X-Forwarded-For": "203.0.113.5, 198.51.100.7"}), "1"),
      "198.51.100.7")
check("proxy: an explicit trusted peer reads X-Real-IP without a forwarded list",
      client_ip(fake_request("10.0.0.2", {"X-Real-IP": "198.51.100.8"}), "10.0.0.2"),
      "198.51.100.8")
check("proxy: an untrusted peer ignores forwarded headers",
      client_ip(fake_request("10.0.0.3", {"X-Forwarded-For": "198.51.100.7"}), "10.0.0.2"),
      "10.0.0.3")
check("proxy: IPv6 loopback is trusted",
      client_ip(fake_request("::1", {"X-Forwarded-For": "2001:db8::5"}), "1"), "2001:db8::5")
check("proxy: an invalid forwarded value is ignored",
      client_ip(fake_request("127.0.0.1", {"X-Forwarded-For": "not-an-ip"}), "1"), "127.0.0.1")
check("proxy: a trusted chain skips trusted proxy hops",
      client_ip(fake_request("127.0.0.1",
                             {"X-Forwarded-For": "203.0.113.5, 198.51.100.7, 10.0.0.3"}),
                "127.0.0.1, 10.0.0.0/8"), "198.51.100.7")
check("proxy: a proxy list accepts the loopback shorthand",
      client_ip(fake_request("127.0.0.1",
                             {"X-Forwarded-For": "203.0.113.5, 198.51.100.7, 10.0.0.3"}),
                "1, 10.0.0.0/8"), "198.51.100.7")
check("proxy: a chain of trusted addresses keeps the leftmost client",
      client_ip(fake_request("127.0.0.1", {"X-Forwarded-For": "10.0.0.4, 10.0.0.3"}),
                "127.0.0.1, 10.0.0.0/8"), "10.0.0.4")
check("sheet: an old sheet is not used",
      fresh_sheet(sheets, "2", now=time.time() + SHEET_LIFE + 1), None)
check("sheet: another member has no sheet", fresh_sheet(sheets, "1"), None)
check("sheet: /player asks for one when there is none",
      "the mod has not sent a sheet" in player_text({"10": players}, {}, "10", "2"), True)
stale = {}
keep_sheet(stale, sheet, now=100)
keep_sheet(stale, sheet_of({"v": 1, "user": "3", "hero": "Tide"}), now=1000)
check("sheet: the stale ones are dropped", sorted(stale), ["3"])

debug_sheets = {}
keep_sheet(debug_sheets, sheet, now=100)
check("sheet status: fresh age and items",
      sheet_status(debug_sheets, "2", now=112), "2 items · 12s old")
check("sheet status: no sheet", sheet_status(debug_sheets, "1", now=112), "none")
check("sheet status: expired age and items",
      sheet_status(debug_sheets, "2", now=100 + SHEET_LIFE + 1),
      "expired · 2 items · 5m 1s old")
debug_with_sheets = presence_text(players, APP, sheets=debug_sheets, now=112)
check("presence: shows sheet status", "sheet: 2 items · 12s old" in debug_with_sheets, True)
check("presence: shows no sheet", "sheet: none" in debug_with_sheets, True)

ranks = {}
hard = card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC")
soft = card("New Tristram · Act 1", "Necro · LVL 61")
check("ranks: a card is saved", update_ranks(ranks, "2", "Tide", hard, now=100), True)
check("ranks: fields are minimal", ranks["2:h"],
      {"name": "Tide", "class": "Barbarian", "level": 70, "paragon": 812,
       "hardcore": True, "last_seen": 100, "rift_best": 87, "rift_last": 87})
check("ranks: same card at the same time does not rewrite",
      update_ranks(ranks, "2", "Tide", hard, now=100), False)
check("ranks: a quick refresh does not rewrite",
      update_ranks(ranks, "2", "Tide", hard, now=200), False)
check("ranks: a later refresh updates last seen",
      update_ranks(ranks, "2", "Tide", hard, now=500), True)
check("ranks: same card refreshes last seen value", ranks["2:h"]["last_seen"], 500)
update_ranks(ranks, "1", "Arno", soft, now=150)
update_ranks(ranks, "4", "Kit", card("In the menus", "Monk · LVL 70 · Paragon 1200"), now=160)
check("ranks: one record per user across servers", len(ranks), 3)
hard_ranks = ranks_text(ranks, True)
check("ranks: hardcore title", hard_ranks.splitlines()[0],
      "🏅 **Diablo III — Hardcore ranks**")
check("ranks: hardcore row", ranks_text(ranks, True, now=800).splitlines()[2],
      "🏅 1. **Tide** — Barbarian · LVL 70 · Paragon 812 · GR 87 · last seen 5m 0s ago")
check("ranks: hardcore excludes softcore", "Arno" in hard_ranks, False)
soft_ranks = ranks_text(ranks, False)
check("ranks: softcore sorted by Paragon then level",
      [line.split("**")[1] for line in soft_ranks.splitlines()[2:4]], ["Kit", "Arno"])
check("ranks: softcore count", soft_ranks.splitlines()[-1], "_2 players_")
check("ranks: empty board", ranks_text({}, True),
      "🏅 **Diablo III — Hardcore ranks**\n\n🏅 no hardcore players saved yet.")
both = {}
update_ranks(both, "2", "Tide", hard, now=100)
update_ranks(both, "2", "Tide", soft, now=110)
check("ranks: hardcore and softcore records both stay",
      [len(both), "Tide" in ranks_text(both, True), "Tide" in ranks_text(both, False)],
      [2, True, True])
tied = {
    "a": {"name": "Zed", "class": "Monk", "level": 70, "paragon": 100, "hardcore": False, "last_seen": 1},
    "b": {"name": "Amy", "class": "Monk", "level": 70, "paragon": 100, "hardcore": False, "last_seen": 2},
    "c": {"name": "Bob", "class": "Monk", "level": 1, "paragon": 200, "hardcore": False, "last_seen": 3},
    "d": {"name": "Cid", "class": "Monk", "level": 61, "paragon": 100, "hardcore": False, "last_seen": 4},
}
check("ranks: Paragon, then level, then name",
      [line.split("**")[1] for line in ranks_text(tied).splitlines()[2:6]],
      ["Bob", "Amy", "Zed", "Cid"])
cap = {"%d" % n: {"name": "P%d" % n, "class": "Monk", "level": 70, "paragon": n,
                     "hardcore": False, "last_seen": n} for n in range(1, RANKS_MAX + 6)}
check("ranks: trim drops oldest", trim_ranks(cap), True)
check("ranks: trim keeps limit", len(cap), RANKS_MAX)
check("ranks: trim keeps newest", "1" not in cap and str(RANKS_MAX + 5) in cap, True)
check("gear: list from fresh sheet",
      "Mask of the Searing Sky" in gear_text({"10": players}, {}, "10", "2", APP, v2_sheets, set()),
      True)
check("skills: list from fresh sheet",
      "Blood Spear" in skills_text({"10": players}, {}, "10", "2", APP, v2_sheets, set()), True)
check("gear: hidden member",
      "private" in gear_text({"10": players}, {}, "10", "2", APP, v2_sheets, {"2"}), True)
cmp_text = compare_text({"10": players}, {}, "10", "1", "2", APP, v2_sheets)
check("compare: both members and sheet numbers",
      ["Arno" in cmp_text, "Tide" in cmp_text, "Damage 4.27M" in cmp_text], [True, True, True])
check("sheet age: fresh sheet age", sheet_age_text(debug_sheets, "2", now=112), "Sheet 12s old")
check("ranks: class filter",
      ["Kit" in ranks_text(ranks, False, wanted_class="Monk"),
       "Arno" in ranks_text(ranks, False, wanted_class="Monk")], [True, False])
check("ranks: hidden member left out", "Tide" in ranks_text(ranks, True, hidden={"2"}), False)
saved_fallback = {"2:h": {"name": "Tide", "class": "Barbarian", "level": 70, "paragon": 812,
                          "hardcore": True, "season": 34, "rift_best": 87, "rift_last": 85,
                          "last_seen": 900}}
offline_live = {"10": {"1": players["1"], "4": players["4"]}}
check("who: offline saved rank fallback",
      who_text(offline_live, {"10": {"2": "Tide"}}, "10", "2", ranks=saved_fallback, now=1000),
      "👤 **Tide** — saved: Barbarian · LVL 70 · Paragon 812 · HC · S34 · GR 87 · "
      "last seen 1m 40s ago")
check("who: saved fallback notes a member away from the server",
      who_text(offline_live, {}, "10", "2", ranks=saved_fallback, now=1000).endswith(
          "(not in this server now)"), True)
offline_player = player_text(offline_live, {"10": {"2": "Tide"}}, "10", "2",
                             ranks=saved_fallback, now=1000)
check("player: offline saved rank fallback",
      ["Diablo III — Tide" in offline_player,
       "**Class** — Barbarian" in offline_player,
       "**Best Greater Rift** — 87" in offline_player,
       "**Last seen** — 1m 40s ago" in offline_player,
       "Saved rank record only; no fresh sheet" in offline_player,
       "**Damage**" in offline_player], [True, True, True, True, True, False])
offline_compare = compare_text(offline_live, {}, "10", "1", "2", APP,
                               ranks=saved_fallback, now=1000)
check("compare: offline saved rank fallback",
      ["**Arno**" in offline_compare,
       "**Tide** — saved: Barbarian · LVL 70 · Paragon 812 · HC · S34 · GR 87" in offline_compare,
       "last seen 1m 40s ago" in offline_compare], [True, True, True])
check("compare: hidden saved member stays private",
      "saved:" in compare_text(offline_live, {}, "10", "1", "2", APP, ranks=saved_fallback,
                               hidden={"2"}), False)
check("top: sheet sort names the key",
      top_text(players, "damage", sheets=v2_sheets).splitlines()[0],
      "🏆 **Diablo III — by damage**")
check("state: default file is beside board.py",
      default_state_path().endswith(os.sep + "board_state.json"), True)
with tempfile.TemporaryDirectory(prefix="d3rpc-ranks-") as folder:
    state = os.path.join(folder, "board_state.json")
    check("ranks: missing file loads empty", load_ranks(state), {})
    check("ranks: save without a key is refused", save_ranks(ranks, state), False)
    with open(state, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "players": ranks}, f)
    check("ranks: legacy plaintext loads and becomes encrypted",
          [load_ranks(state, "state-secret"), "Tide" in open(state, encoding="utf-8").read(),
           '"encrypted"' in open(state, encoding="utf-8").read()], [ranks, False, True])
    check("ranks: encrypted save and load round trip",
          load_ranks(state, "state-secret"), ranks)
    raw_state = open(state, encoding="utf-8").read()
    check("ranks: store has only minor stats",
          all(part not in raw_state for part in ("Kadala", "Mask of the Searing Sky",
                                                   "Old Ruins", "Second Server", "sheet_key")), True)
    enc_state = os.path.join(folder, "enc_ranks.json")
    check("ranks: encrypted save succeeds", save_ranks(ranks, enc_state, "state-secret"), True)
    raw_enc = open(enc_state, encoding="utf-8").read()
    check("ranks: encrypted file hides names and ids",
          ["Tide" in raw_enc, "Arno" in raw_enc, '"2:h"' in raw_enc,
           '"encrypted"' in raw_enc], [False, False, False, True])
    check("ranks: encrypted save and load round trip",
          load_ranks(enc_state, "state-secret"), ranks)
    check("ranks: wrong key loads empty", load_ranks(enc_state, "other-secret"), {})
    check("ranks: wrong key keeps a backup", os.path.isfile(enc_state + ".bad"), True)
    check("data key: explicit key wins", board_data_key({"data_key": "a", "token": "t"}), "a")
    check("data key: bot token is the fallback",
          board_data_key({"host_key": "b", "sheet_key": "c", "token": "t"}), "t")
    check("data key: shared host and sheet keys are never used",
          board_data_key({"host_key": "b", "sheet_key": "c"}), "")
    token_warning = state_key_warning({"token": "SENTINEL_TOKEN_9f2c"})
    check("state key: the token fallback warns safely about a later key change",
          ["BOARD_DATA_KEY" in token_warning,
           "before the first save" in token_warning,
           "key change resets saved files" in token_warning,
           "SENTINEL_TOKEN_9f2c" in token_warning],
          [True, True, True, False])
    check("state key: an explicit data key has no warning",
          state_key_warning({"token": "t", "data_key": "k"}), "")
    check("state key: no token means no warning", state_key_warning({}), "")
    with open(state, "w", encoding="utf-8") as f:
        f.write("{broken")
    check("ranks: corrupt file starts empty", load_ranks(state), {})
    check("ranks: corrupt file is kept as .bad", os.path.isfile(state + ".bad"), True)
    with open(state, "w", encoding="utf-8") as f:
        f.write('{"version":1,"players":{"bad":{"name":"X"},"5":{"name":"Nova",'
                '"class":"Wizard","level":70,"paragon":9,"hardcore":false,"last_seen":5}}}')
    check("ranks: bad records dropped", sorted(load_ranks(state)), ["5:s"])
    with open(state, "w", encoding="utf-8") as f:
        f.write('{"version":1,"players":{'
                '"1":{"name":"NaN","class":"Monk","level":NaN,"paragon":1,"hardcore":false,"last_seen":1},'
                '"2":{"name":"Inf","class":"Monk","level":70,"paragon":Infinity,"hardcore":false,"last_seen":1},'
                '"3":{"name":"Nano","class":"Monk","level":70,"paragon":1,"hardcore":false,"last_seen":NaN},'
                '"4":{"name":"Good","class":"Monk","level":70,"paragon":2,"hardcore":false,"last_seen":2}}}')
    check("ranks: non-finite numbers are dropped safely", sorted(load_ranks(state)), ["4:s"])
    with open(state, "w", encoding="utf-8") as f:
        f.write("[" * 5000)
    check("ranks: deeply nested JSON does not crash", load_ranks(state, "state-secret"), {})
    with open(state, "w", encoding="utf-8") as f:
        f.write('{"version":1,"players":{'
                '"6":{"name":"Odd","class":5,"level":70,"paragon":2,"hardcore":false,"last_seen":2},'
                '"7":{"name":"Good","class":"Monk","level":70,"paragon":2,"hardcore":false,"last_seen":2}}}')
    loaded = load_ranks(state)
    check("ranks: a non-text class does not crash the load",
          [sorted(loaded), loaded["7:s"]["class"]], [["6:s", "7:s"], "Monk"])
    check("sheet: non-finite numbers become zero", [clean_number(float("nan")), clean_number(float("inf"))], [0, 0])
    saved = {}
    kept_players, kept_members = {}, {"10": {"2": "Tide"}}
    see_path = os.path.join(folder, "seen.json")
    see(kept_players, kept_members, "10", presence("2", "tide", [hard]), APP, saved, see_path,
        storage_key="state-secret")
    check("ranks: see saves a valid card", sorted(saved), ["2:h"])
    check("ranks: see writes the state file", load_ranks(see_path, "state-secret"), saved)
    seen_card = card("Greater Rift 87", "Barb · LVL 70 · Paragon 900 · HC")
    see(kept_players, kept_members, "20", presence("2", "tide", [seen_card]),
        APP, saved, see_path, storage_key="state-secret")
    check("ranks: another server updates one record",
          [len(saved), saved["2:h"]["paragon"]], [1, 900])
    check("ranks: updated record is saved", load_ranks(see_path, "state-secret")["2:h"]["paragon"], 900)
    saved["2:h"]["last_seen"] = 1
    see(kept_players, kept_members, "20", presence("2", "tide", [seen_card]),
        APP, saved, see_path, storage_key="state-secret")
    check("ranks: refreshed last seen is saved",
          load_ranks(see_path, "state-secret")["2:h"]["last_seen"] > 1, True)
    cfg_path = os.path.join(folder, "bot.txt")
    with open(cfg_path, "w", encoding="utf-8") as f:
        f.write("state_file = saved-ranks.json\n")
    old_env = os.environ.pop("BOARD_STATE_FILE", None)
    try:
        check("state: state_file from bot.txt", read_config(cfg_path).get("state_file"),
              "saved-ranks.json")
        os.environ["BOARD_STATE_FILE"] = "from-env.json"
        check("state: BOARD_STATE_FILE wins", read_config(cfg_path).get("state_file"),
              "from-env.json")
    finally:
        if old_env is None:
            os.environ.pop("BOARD_STATE_FILE", None)
        else:
            os.environ["BOARD_STATE_FILE"] = old_env

check("player: a card with no text says so",
      player_text({"10": {"2": ("Tide", {"status": "online",
                                        "activities": [{"application_id": APP}]})}}, {}, "10", "2"),
      "📋 **Diablo III — Tide**\n\n📋 the card carries no text yet.\n\n"
      "_No gear and no stats yet: the mod has not sent a sheet. "
      "A Discord card has no room for them._")

kept, names = {}, {"10": {"5": "Nova"}}
see(kept, names, "10", presence("5", "nova", [card("In the menus", "Wizard · LVL 70")]))
check("storage: a stored name is the display name", kept["10"]["5"][0], "Nova")
check("storage: the presence keeps only status and activities",
      sorted(kept["10"]["5"][1]), ["activities", "status"])
check("storage: the card is still found after the trim",
      card_of(kept["10"]["5"][1], APP) is not None, True)
check("storage: an activity keeps only the fields an answer reads",
      kept_card({"name": "Diablo III", "type": 0, "application_id": APP,
                 "details": "Greater Rift 87", "state": "Barb · LVL 70",
                 "party": {"id": "d3", "size": [2, 4]}, "timestamps": {"start": 1},
                 "buttons": ["a"], "assets": {"large_image": "game",
                                               "small_image": "diff_torment13"},
                 "emoji": {"name": "x"}}),
      {"application_id": APP, "name": "Diablo III", "details": "Greater Rift 87",
       "state": "Barb · LVL 70", "party": {"size": [2, 4]},
       "assets": {"large_image": "game", "small_image": "diff_torment13"}})
check("invite: the link has both scopes",
      "client_id=42&scope=bot%20applications.commands&permissions=3072" in invite_text("42"), True)
check("invite: no id yet", invite_text("").startswith("🔗 **Add the bot**"), True)
check("help: one page", help_page("top").startswith("%s **D3RPC — /top**" % PAGE), True)
check("commands: the full set", NAMES,
      ["board", "online", "presence", "diagnose", "who", "player", "session", "gear", "skills",
       "compare", "privacy", "forget-me", "me", "top", "ranks", "lfg", "ping", "invite",
       "host", "join", "help"])
check("help: a page for every command, and no other",
      sorted(HELP) == sorted(NAMES) == sorted(c["name"] for c in COMMANDS), True)
check("help: one table holds the short text, the options and the page",
      all(isinstance(entry[0], str) and isinstance(entry[1], list)
          and isinstance(entry[2], str) for entry in HELP.values()), True)
check("help: the whole list fits one message", len(help_text()) < 1900, True)
check("help: every command is in the list",
      all("**/%s**" % n in help_text() for n in NAMES), True)
check("help: an unknown name gives the list", help_page("nope"), help_text())
check("each answer starts with its command's character",
      all(text.startswith(MARK[name]) for name, text in
          (("board", board_text(players)), ("online", online_text(two)),
           ("presence", presence_text(players)),
           ("who", who_text({"10": players}, {}, "10", "2")),
           ("player", player_text({"10": players}, {}, "10", "2")),
           ("me", who_text({"10": players}, {}, "10", "2", mark=MARK["me"])),
           ("top", top_text(players)), ("top", top_text(players, wanted_class="Necro")),
           ("top", top_text(players, hardcore=True)),
           ("top", top_text(players, rift_only=True)),
           ("ranks", ranks_text(ranks)),
           ("invite", invite_text("42")), ("help", help_text()))), True)

many = {"%d" % n: ("Player%03d" % n, presence(str(n), "p%d" % n, [
    card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC")])) for n in range(120)}
for name, text in (("board", board_text(many)), ("top", top_text(many)),
                   ("top class", top_text(many, wanted_class="Barb")),
                   ("top hardcore", top_text(many, hardcore=True)),
                   ("top rift", top_text(many, rift_only=True)),
                   ("player", player_text({"10": many}, {}, "10", "1")),
                   ("presence", presence_text(many)),
                   ("presence with sheets", presence_text(many, APP, sheets={}))):
    check("length: /%s stays under 2000 with 120 players" % name, len(text) < 2000, True)
many_ranks = {"%d" % n: {"name": "Player%03d" % n, "class": "Barbarian", "level": 70,
                         "paragon": 812, "hardcore": n % 2 == 0, "last_seen": n} for n in range(120)}
for mode in (True, False):
    shown_text = ranks_text(many_ranks, mode)
    shown = sum(1 for line in shown_text.splitlines()
                if line.startswith(MARK["ranks"] + " ") and line.split()[1].rstrip(".").isdigit())
    note_ok = ("top %d of 60 players" % shown) in shown_text if shown < 60 else "_60 players_" in shown_text
    check("length: /ranks stays under 2000 with 120 players (%s)" % ("hardcore" if mode else "softcore"),
          len(shown_text) < 2000 and note_ok, True)
_top_many = top_text(many)
check("top: cut list shows the shown and total count",
      [any("showing " in line and " of 120" in line for line in _top_many.splitlines()),
       len(_top_many) < 2000], [True, True])

async def endpoint_checks():
    from aiohttp.test_utils import TestClient, TestServer
    sheets = {}
    async with TestClient(TestServer(sheet_app(sheets, ""))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET))
        check("endpoint: no key, a good sheet gets 403", reply.status, 403)
        check("endpoint: no key, nothing is kept", sheets, {})
        reply = await client.post("/sheet", data="not json")
        check("endpoint: no key, even a bad body gets 403", reply.status, 403)
    async with TestClient(TestServer(sheet_app(sheets, "secret"))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET))
        check("endpoint: no header with a key set gets 403", reply.status, 403)
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "Secret"})
        check("endpoint: a wrong key gets 403", reply.status, 403)
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret"})
        check("endpoint: the key takes the mod's sheet", reply.status, 200)
        check("endpoint: it is kept under its user", sorted(sheets), ["123456789012345678"])
        reply = await client.get("/class/barbarian.png")
        check("endpoint: serves a class thumbnail", reply.status, 200)
        reply = await client.get("/class/barbarian.png?v=" + CLASS_ART_REV)
        check("endpoint: serves a class thumbnail with the version tag", reply.status, 200)
        reply = await client.get("/class/nope.png")
        check("endpoint: refuses another class name", reply.status, 404)
        check("endpoint: the body cap is 16 KB", SHEET_MAX, 16384)
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET2),
                                  headers={"X-Sheet-Key": "secret"})
        check("endpoint: the key takes a version 2 sheet", reply.status, 200)
        check("endpoint: version 2 is kept under its user", sorted(sheets),
              ["123456789012345678"])
        newer_sheet = json.loads(MOD_SHEET2)
        newer_sheet["v"] = 3
        newer_sheet["future_field"] = {"ignored": True}
        reply = await client.post("/sheet", json=newer_sheet,
                                  headers={"X-Sheet-Key": "secret"})
        check("endpoint: the key takes a newer sheet version", reply.status, 200)
        big = {"v": 2, "user": "2", "hero": "x" * (SHEET_MAX + 100)}
        reply = await client.post("/sheet", json=big, headers={"X-Sheet-Key": "secret"})
        check("endpoint: a body over 16 KB is refused", reply.status, 413)
        reply = await client.get("/sheet")
        check("endpoint: GET /sheet is refused", reply.status, 405)
        signed_time = int(time.time())
        signed_headers = {"X-Sheet-Key": "secret", "Content-Type": "application/json",
                          "X-Sheet-Time": str(signed_time),
                          "X-Sheet-Signature": sign_sheet("secret", signed_time, MOD_SHEET)}
        reply = await client.post("/sheet", data=MOD_SHEET, headers=signed_headers)
        check("endpoint: a signed sheet is taken", reply.status, 200)
        bad_headers = dict(signed_headers, **{"X-Sheet-Signature": "0" * 64})
        reply = await client.post("/sheet", data=MOD_SHEET, headers=bad_headers)
        check("endpoint: a wrong signature is refused", reply.status, 403)
        old_time = signed_time - 1000
        old_headers = {"X-Sheet-Key": "secret", "X-Sheet-Time": str(old_time),
                       "X-Sheet-Signature": sign_sheet("secret", old_time, MOD_SHEET)}
        reply = await client.post("/sheet", data=MOD_SHEET, headers=old_headers)
        check("endpoint: a stale signature is refused", reply.status, 403)
        reply = await client.post("/sheet", data=MOD_SHEET,
                                  headers={"X-Sheet-Key": "secret",
                                           "X-Sheet-Time": str(signed_time)})
        check("endpoint: a time without a signature is refused", reply.status, 403)
    site = {}
    async with TestClient(TestServer(sheet_app(sheets, "secret", site))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"Host": "evil.example", "X-Forwarded-Host": "evil.example"})
        check("endpoint: a refused POST does not set the public address",
              [reply.status, site], [403, {}])
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret", "Host": "bot.example",
                                           "X-Forwarded-Host": "evil.example",
                                           "X-Forwarded-Proto": "http"})
        check("endpoint: an untrusted peer cannot set or downgrade the public address",
              [reply.status, site.get("base"), site.get("fixed")],
              [200, "https://bot.example", True])
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret", "Host": "other.example"})
        check("endpoint: a learned public address is not overwritten",
              [reply.status, site.get("base")], [200, "https://bot.example"])
    site = {}
    async with TestClient(TestServer(sheet_app(sheets, "secret", site, trusted_proxy="1"))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret", "Host": "internal:8767",
                                           "X-Forwarded-Host": "evil.example, bot.example",
                                           "X-Forwarded-Proto": "http, https"})
        check("endpoint: a trusted proxy sets an HTTPS public address",
              [reply.status, site.get("base"), site.get("fixed")],
              [200, "https://bot.example", True])
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret", "Host": "internal:8767",
                                           "X-Forwarded-Host": "other.example",
                                           "X-Forwarded-Proto": "https"})
        check("endpoint: a fixed public address is not overwritten",
              [reply.status, site.get("base")], [200, "https://bot.example"])
    plain = {}
    async with TestClient(TestServer(sheet_app(sheets, "secret", plain, trusted_proxy="1"))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret", "Host": "internal:8767",
                                           "X-Forwarded-Host": "bot.example",
                                           "X-Forwarded-Proto": "http"})
        check("endpoint: a public HTTP address is refused", [reply.status, plain], [200, {}])
    explicit = {}
    set_public_url(explicit, "https://fixed.example")
    async with TestClient(TestServer(sheet_app(sheets, "secret", explicit, trusted_proxy="1"))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret", "Host": "internal:8767",
                                           "X-Forwarded-Host": "other.example",
                                           "X-Forwarded-Proto": "https"})
        check("endpoint: an explicit public URL survives POST",
              [reply.status, explicit.get("base")], [200, "https://fixed.example"])
    async with TestClient(TestServer(sheet_app(sheets, keys=["new", "old"], rate=2, user_rate=10))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "old"})
        check("endpoint: an old rotating key is taken", reply.status, 200)
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "new"})
        check("endpoint: the new rotating key is taken", reply.status, 200)
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "new"})
        check("endpoint: over the rate limit is refused", reply.status, 429)
    async with TestClient(TestServer(sheet_app(sheets, "secret", rate=2, user_rate=10,
                                               trusted_proxy="1"))) as client:
        def forwarded(ip):
            return {"X-Sheet-Key": "secret", "X-Forwarded-For": ip}
        first = await client.post("/sheet", json=json.loads(MOD_SHEET), headers=forwarded("198.51.100.1"))
        second = await client.post("/sheet", json=json.loads(MOD_SHEET), headers=forwarded("198.51.100.1"))
        third = await client.post("/sheet", json=json.loads(MOD_SHEET), headers=forwarded("198.51.100.1"))
        other = await client.post("/sheet", json=json.loads(MOD_SHEET), headers=forwarded("198.51.100.2"))
        check("endpoint: a trusted proxy gives each client its own IP limit",
              [first.status, second.status, third.status, other.status], [200, 200, 429, 200])
    async with TestClient(TestServer(sheet_app(sheets, "secret", rate=2, user_rate=10,
                                               trusted_proxy="203.0.113.9"))) as client:
        first = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers=forwarded("198.51.100.1"))
        second = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                   headers=forwarded("198.51.100.1"))
        third = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers=forwarded("198.51.100.2"))
        check("endpoint: an untrusted peer cannot spoof the client IP",
              [first.status, second.status, third.status], [200, 200, 429])
    async with TestClient(TestServer(sheet_app(sheets, "secret"))) as client:
        reply = await client.post("/sheet", json={"v": 2, "user": "123456789012345678", "clear": True},
                                  headers={"X-Sheet-Key": "secret"})
        check("endpoint: clear removes the sheet",
              [reply.status, "123456789012345678" in sheets], [200, False])
    hidden_sheets = {}
    async with TestClient(TestServer(sheet_app(hidden_sheets, "secret", hidden={"123456789012345678"}))) as client:
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "secret"})
        check("endpoint: a hidden member's sheet is not kept",
              [reply.status, hidden_sheets], [200, {}])
        hidden_sheets["123456789012345678"] = (time.time(), {"user": "123456789012345678"})
        reply = await client.post("/sheet", json={"v": 2, "user": "123456789012345678", "clear": True},
                                  headers={"X-Sheet-Key": "secret"})
        check("endpoint: a hidden member's clear still removes an old sheet",
              [reply.status, hidden_sheets], [200, {}])

asyncio.run(endpoint_checks())

async def sheet_endpoint_failure_check():
    import socket
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    port = sock.getsockname()[1]
    try:
        service = {"sheet": True, "host": False, "encrypted": False}
        cfg = {"sheet_port": str(port), "sheet_host": "127.0.0.1"}
        await serve_sheets(cfg, {}, service=service)
        diag = diagnose_text({}, {}, "10", "2", APP, service=service)
        check("diagnose: a sheet endpoint that cannot start is off",
              [service.get("sheet"), "Sheet endpoint: off" in diag], [False, True])
    finally:
        sock.close()

asyncio.run(sheet_endpoint_failure_check())

async def host_checks():
    from aiohttp.test_utils import TestClient, TestServer

    def signed(body, key="hostsecret", ts=None, sig=None, extra=None):
        raw = body if isinstance(body, bytes) else json.dumps(body).encode("utf-8")
        when = int(time.time()) if ts is None else ts
        headers = {"X-Host-Key": key, "X-Host-Time": str(when),
                   "X-Host-Signature": sign_host(key, when, raw) if sig is None else sig,
                   "Content-Type": "application/json"}
        if extra:
            headers.update(extra)
        return raw, headers

    body = '{"user":"1"}'
    ts = 1700000000
    sig = sign_host("hostsecret", ts, body)
    check("host signature: valid",
          host_signature_ok("hostsecret", {"X-Host-Signature": sig, "X-Host-Time": str(ts)},
                            body.encode(), now=ts + 10), True)
    check("host signature: wrong key",
          host_signature_ok("other", {"X-Host-Signature": sig, "X-Host-Time": str(ts)},
                            body.encode(), now=ts), False)
    check("host signature: stale time",
          host_signature_ok("hostsecret", {"X-Host-Signature": sig, "X-Host-Time": str(ts)},
                            body.encode(), now=ts + 301), False)
    check("host signature: missing time",
          host_signature_ok("hostsecret", {"X-Host-Signature": sig}, body.encode(), now=ts), False)
    check("host auth: valid",
          host_auth_ok("hostsecret", {"X-Host-Key": "hostsecret", "X-Host-Time": str(ts),
                                      "X-Host-Signature": sig}, body.encode(), now=ts), True)
    check("host auth: sheet key header refused",
          host_auth_ok("hostsecret", {"X-Host-Key": "hostsecret", "X-Host-Time": str(ts),
                                      "X-Host-Signature": sig, "X-Sheet-Key": "sheetsecret"},
                       body.encode(), now=ts), False)
    check("host auth: sheet key as host key refused",
          host_auth_ok("hostsecret", {"X-Host-Key": "sheetsecret", "X-Host-Time": str(ts),
                                      "X-Host-Signature": sig}, body.encode(), now=ts), False)

    user_id = "123456789012345678"
    owner = owner_tag(user_id)
    check("owner: tag matches the mod",
          owner, "747d5579a928083686f1c5d68eda317c80ae0cfb9a6c1c82ae77c07326328c10")
    check("owner: legacy numeric id gives the same tag", owner_of({"user": user_id}), owner)
    check("owner: new owner tag is accepted", owner_of({"owner": owner}), owner)
    check("owner: a bad owner gives no tag", owner_of({"owner": "x", "user": "bad"}), "")
    check("owner: non-ASCII digits give no tag", owner_tag("٢"), "")
    check("sheet: non-ASCII digits are refused", sheet_of({"v": 1, "user": "٢"}), None)

    check("host session: low timeout uses the minimum",
          number({"host_session": "2"}, "host_session", HOST_SESSION, HOST_SESSION_MIN),
          float(HOST_SESSION_MIN))
    start_body = {"owner": owner, "name": "My Server", "address": "203.0.113.7",
                  "port": 41750, "key": "A" * 64, "fingerprint": "AAAA-BBBB-CCCC-DDDD",
                  "invites": True, "passcode": "PASS-SECRET-123"}
    state = new_host_state(host_key="hostsecret", invites=True)
    async with TestClient(TestServer(sheet_app({}, "sheetsecret", host_state=state))) as client:
        raw, headers = signed(start_body)
        reply = await client.post("/host/start", data=raw, headers=headers)
        data = await reply.json()
        check("host start: 200", reply.status, 200)
        check("host start: session and code",
              [data.get("ok"), isinstance(data.get("session"), str), len(data.get("code", "")),
               data.get("code_expires", 0) > time.time()], [True, True, 6, True])
        sid, code = data["session"], data["code"]
        stored_json = json.dumps(state["sessions"], sort_keys=True)
        check("host start: session details are sealed",
              ["sealed" in state["sessions"][sid],
               all(part not in stored_json for part in (user_id, owner, "My Server", "203.0.113.7",
                                                        "PASS-SECRET-123", "A" * 64,
                                                        "AAAA-BBBB-CCCC-DDDD", "upnp"))],
              [True, True])
        stored = open_host_session(state, state["sessions"][sid])
        check("host start: default keeps passcode off the bot",
              [stored.get("passcode") == "", stored.get("invites"), "upnp" in stored],
              [True, True, False])
        raw, headers = signed(start_body, key="wrong")
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: wrong host key 403", reply.status, 403)
        raw, headers = signed(start_body, extra={"X-Sheet-Key": "sheetsecret"})
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: X-Sheet-Key refused", reply.status, 403)
        raw, headers = signed(start_body, key="sheetsecret")
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: sheet_key as host key refused", reply.status, 403)
        reply = await client.post("/sheet", json=json.loads(MOD_SHEET),
                                  headers={"X-Sheet-Key": "hostsecret"})
        check("sheet: host_key refused", reply.status, 403)
        raw, headers = signed(dict(start_body, invites="false"))
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: non-boolean invites refused", reply.status, 400)
        raw, headers = signed(dict(start_body, key="A" * 65))
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: overlong key refused", reply.status, 400)
        raw, headers = signed(dict(start_body, fingerprint="A" * 24))
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: overlong fingerprint refused", reply.status, 400)
        raw, headers = signed(dict(start_body, key="A" * 63 + "#"))
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: bad key character refused", reply.status, 400)
        raw, headers = signed(dict(start_body, address="203.0.113.7#x"))
        reply = await client.post("/host/start", data=raw, headers=headers)
        check("host start: bad address character refused", reply.status, 400)
        raw, headers = signed({"session": sid, "owner": owner})
        reply = await client.post("/host/heartbeat", data=raw, headers=headers)
        check("host heartbeat: 200", reply.status, 200)
        raw, headers = signed({"session": sid, "owner": owner_tag("999")})
        reply = await client.post("/host/heartbeat", data=raw, headers=headers)
        check("host heartbeat: wrong owner 404", reply.status, 404)
        raw, headers = signed({"session": "nope", "owner": owner})
        reply = await client.post("/host/heartbeat", data=raw, headers=headers)
        check("host heartbeat: unknown 404", reply.status, 404)
        raw, headers = signed(start_body)
        reply = await client.post("/host/start", data=raw, headers=headers)
        data2 = await reply.json()
        check("host start: replaces old session",
              [reply.status, data2.get("session") != sid, sid not in state["sessions"]],
              [200, True, True])
        sid2 = data2["session"]
        raw, headers = signed({"session": sid, "user": "123456789012345678"})
        reply = await client.post("/host/heartbeat", data=raw, headers=headers)
        check("host heartbeat: replaced session 404", reply.status, 404)
        raw, headers = signed({"session": sid2, "owner": owner})
        reply = await client.post("/host/stop", data=raw, headers=headers)
        check("host stop: 200", reply.status, 200)
        reply = await client.post("/host/stop", data=raw, headers=headers)
        check("host stop: repeat 200", reply.status, 200)
        raw, headers = signed({"session": sid2, "owner": owner})
        reply = await client.post("/host/heartbeat", data=raw, headers=headers)
        check("host heartbeat: stopped session 404", reply.status, 404)
        raw, headers = signed(start_body)
        reply = await client.post("/host/start", data=raw, headers=headers)
        data3 = await reply.json()
        sid3 = data3["session"]
        state["sessions"][sid3]["last"] = time.time() - HOST_SESSION - 1
        raw, headers = signed({"session": sid3, "owner": owner})
        reply = await client.post("/host/heartbeat", data=raw, headers=headers)
        check("host heartbeat: expired session 404", reply.status, 404)
        check("host cleanup: expired session removed", sid3 in state["sessions"], False)
    off_state = new_host_state(host_key="hostsecret", invites=False)
    async with TestClient(TestServer(sheet_app({}, "sheetsecret", host_state=off_state))) as off_client:
        raw, headers = signed(start_body)
        reply = await off_client.post("/host/start", data=raw, headers=headers)
        data4 = await reply.json()
        off_session = open_host_session(off_state, off_state["sessions"][data4["session"]])
        check("host start: invites off stores no passcode",
              [reply.status, off_session["invites"], off_session["passcode"] == ""],
              [200, False, True])
        check("host start: invites off makes no join code",
              [data4.get("code"), len(off_state["host_codes"]), data4.get("code_expires")], ["", 0, 0])
        raw, headers = signed({"code": "ABC123", "owner": owner})
        reply = await off_client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        check("host join: invites off 403", reply.status, 403)

    pass_state = new_host_state(host_key="hostsecret", invites=True, passcode=True)
    async with TestClient(TestServer(sheet_app({}, "sheetsecret", host_state=pass_state))) as pass_client:
        raw, headers = signed(dict(start_body, passcode=["x"]))
        reply = await pass_client.post("/host/start", data=raw, headers=headers)
        check("host start: non-string passcode refused", reply.status, 400)
        raw, headers = signed(start_body)
        reply = await pass_client.post("/host/start", data=raw, headers=headers)
        data5 = await reply.json()
        pass_session = open_host_session(pass_state, pass_state["sessions"][data5["session"]])
        stored_pass = json.dumps(pass_state["sessions"], sort_keys=True)
        check("host start: passcode on stores the passcode only sealed",
              [reply.status, pass_session["passcode"] == "PASS-SECRET-123",
               "PASS-SECRET-123" in stored_pass], [200, True, False])
        pass_state["guest_codes"]["PASS99"] = {"session": data5["session"],
                                                "owner": owner_tag("2"),
                                                "expires": time.time() + GUEST_CODE_LIFE,
                                                "used": False}
        raw, headers = signed({"code": "PASS99", "owner": owner_tag("2")})
        reply = await pass_client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        body5 = await reply.json()
        check("host join: passcode on returns the passcode",
              [reply.status, body5.get("passcode") == "PASS-SECRET-123"], [200, True])

    state = new_host_state(host_key="hostsecret", invites=True)
    put_host_session(state, "s1", {"owner": owner, "name": "My Server",
                                    "address": "203.0.113.7", "port": 41750, "key": "A" * 64,
                                    "fingerprint": "AAAA-BBBB-CCCC-DDDD", "invites": True,
                                    "passcode": "", "started": time.time(), "last": time.time()})
    check("host state: put seals the session", "sealed" in state["sessions"]["s1"], True)
    state["host_codes"]["K7M2Q9"] = {"session": "s1", "expires": time.time() + HOST_CODE_LIFE}

    class Reply:
        status = 204

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def text(self):
            return ""

    class Session:
        def __init__(self):
            self.posts = []

        def post(self, url, json=None):
            self.posts.append(json)
            return Reply()

    def interaction(name, options, user="2"):
        return {"id": "1", "token": "t", "guild_id": "10",
                "data": {"name": name, "options": options},
                "member": {"user": {"id": user, "username": "tide"}}}

    session = Session()
    await dispatch(session, "", interaction("join", [{"name": "code", "value": "K7M2Q9"}]),
                   {}, {}, APP, host_state=state)
    reply = session.posts[-1]
    content = reply["data"]["content"]
    check("join command: private", reply["data"].get("flags"), 64)
    check("join command: shows server and fingerprint",
          ["My Server" in content, "AAAA-BBBB-CCCC-DDDD" in content], [True, True])
    check("join command: hides passcode", "PASS-SECRET-123" in content, False)
    guest_codes = [c for c, e in state["guest_codes"].items() if e["owner"] == owner_tag("2")]
    check("join command: creates one guest code", len(guest_codes), 1)
    guest = guest_codes[0]
    check("join command: guest code in reply", guest in content, True)
    check("join command: says the game menu is not in this release yet",
          "NSD3Recomp v0.4.74" in content, True)
    session2 = Session()
    await dispatch(session2, "", interaction("host", [], user="123456789012345678"),
                   {}, {}, APP, host_state=state)
    content2 = session2.posts[-1]["data"]["content"]
    check("host command: private", session2.posts[-1]["data"].get("flags"), 64)
    check("host command: shows live session and code",
          ["My Server" in content2, "K7M2Q9" in content2], [True, True])
    check("host command: hides passcode", "PASS-SECRET-123" in content2, False)

    async with TestClient(TestServer(sheet_app({}, "sheetsecret", host_state=state,
                                               host_join_rate=100, host_join_user_rate=5))) as client:
        raw, headers = signed({"code": guest, "owner": owner_tag("999")})
        reply = await client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        check("host join: wrong owner 403", reply.status, 403)
        check("host join: error reply is no-store", reply.headers.get("Cache-Control"), "no-store")
        raw, headers = signed({"code": guest, "owner": owner_tag("2")})
        reply = await client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        data = await reply.json()
        check("host join: valid 200", reply.status, 200)
        check("host join: valid reply is no-store", reply.headers.get("Cache-Control"), "no-store")
        check("host join: returns connection details without passcode",
              [data.get("name"), data.get("address"), data.get("port"), data.get("key"),
               data.get("fingerprint"), data.get("passcode") is None, "passcode" in data],
              ["My Server", "203.0.113.7", 41750, "A" * 64, "AAAA-BBBB-CCCC-DDDD", True, False])
        state["guest_codes"]["LEGACY"] = {"session": "s1", "owner": owner_tag("2"),
                                           "expires": time.time() + GUEST_CODE_LIFE, "used": False}
        raw, headers = signed({"code": "LEGACY", "user": "2"})
        reply = await client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        check("host join: old numeric user field still works", reply.status, 200)
        raw, headers = signed({"code": guest, "owner": owner_tag("2")})
        reply = await client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        check("host join: used code 410", reply.status, 410)
        raw, headers = signed({"code": "NOPE99", "owner": owner_tag("2")})
        reply = await client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        check("host join: unknown code 404", reply.status, 404)
        state["guest_codes"]["EXP123"] = {"session": "s1", "owner": owner_tag("2"),
                                           "expires": time.time() - 1, "used": False}
        raw, headers = signed({"code": "EXP123", "owner": owner_tag("2")})
        reply = await client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        check("host join: expired code 410", reply.status, 410)
        for _ in range(6):
            raw, headers = signed({"code": "NOPE99", "owner": owner_tag("2")})
            reply = await client.post("/host/join", data=raw, headers={"Content-Type": "application/json"})
        check("host join: rate limit 429", reply.status, 429)
        check("host join: rate limit reply is no-store", reply.headers.get("Cache-Control"),
              "no-store")

    state["host_codes"]["OLD123"] = {"session": "s1", "expires": time.time() - 1}
    session3 = Session()
    await dispatch(session3, "", interaction("join", [{"name": "code", "value": "OLD123"}]),
                   {}, {}, APP, host_state=state)
    check("join command: expired code message",
          "expired" in session3.posts[-1]["data"]["content"].lower(), True)
    state["host_codes"]["GONE12"] = {"session": "s1", "expires": time.time() - 1}
    state["guest_codes"]["GONE34"] = {"session": "s1", "owner": owner_tag("2"),
                                       "expires": time.time() - 1, "used": False}
    host_cleanup(state)
    check("host cleanup: expired codes removed",
          ["GONE12" in state["host_codes"], "GONE34" in state["guest_codes"],
           "GONE12" in state["expired_codes"], "GONE34" in state["expired_codes"]],
          [False, False, True, True])

asyncio.run(host_checks())

async def privacy_checks():
    class Reply:
        status = 204

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def text(self):
            return ""

    class Session:
        def post(self, url, json=None):
            return Reply()

    class WS:
        def __init__(self):
            self.frames = []

        async def send_json(self, frame):
            self.frames.append(frame)

    def interaction(name, options):
        return {"id": "1", "token": "t", "guild_id": "10",
                "data": {"name": name, "options": options},
                "member": {"user": {"id": "2", "username": "tide"}}}

    with tempfile.TemporaryDirectory() as tmp:
        state_path = os.path.join(tmp, "board_state.json")
        live = {"10": {"1": players["1"], "2": players["2"]}}
        live_sheets = {"2": (time.time(), {"user": "2"})}
        live_ranks = {"2:h": {"name": "Tide", "class": "Barbarian", "level": 70,
                              "paragon": 812, "hardcore": True, "last_seen": 1}}
        hidden = set()
        status = {"count": -1, "at": 0.0}
        ws = WS()
        await dispatch(Session(), "", interaction("privacy", [{"name": "action", "value": "hide"}]),
                       live, {}, APP, ws=ws, sheets=live_sheets, ranks=live_ranks,
                       state_path=state_path, hidden=hidden, status=status)
        check("privacy: hide drops the live card, sheet and ranks",
              ["2" in live["10"], "2" in live_sheets, "2:h" in live_ranks, "2" in hidden],
              [False, False, False, True])
        check("privacy: hide updates the bot status",
              [status["count"], ws.frames[-1]["d"]["activities"][0]["name"]],
              [1, "1 playing D3RPC"])
        see(live, {}, "10", presence("2", "tide", [card("Greater Rift 87", "Barb · LVL 70")]),
            APP, live_ranks, state_path, hidden)
        check("privacy: a hidden presence does not come back", "2" in live["10"], False)
        await dispatch(Session(), "", interaction("privacy", [{"name": "action", "value": "show"}]),
                       live, {}, APP, ws=ws, sheets=live_sheets, ranks=live_ranks,
                       state_path=state_path, hidden=hidden, status=status)
        check("privacy: show makes the member visible again",
              ["2" in hidden, "2" in live["10"]], [False, False])
        live["10"]["2"] = players["2"]
        live_sheets["2"] = (time.time(), {"user": "2"})
        live_ranks["2:h"] = {"name": "Tide", "class": "Barbarian", "level": 70,
                              "paragon": 812, "hardcore": True, "last_seen": 1}
        status["count"] = -1
        status["at"] = 0.0
        await dispatch(Session(), "", interaction("forget-me", []),
                       live, {}, APP, ws=ws, sheets=live_sheets, ranks=live_ranks,
                       state_path=state_path, hidden=hidden, status=status)
        check("privacy: forget-me without confirm changes nothing",
              ["2" in live["10"], "2" in live_sheets, "2:h" in live_ranks,
               "2" in hidden, status["count"]], [True, True, True, False, -1])
        await dispatch(Session(), "", interaction("forget-me", [{"name": "confirm", "value": True}]),
                       live, {}, APP, ws=ws, sheets=live_sheets, ranks=live_ranks,
                       state_path=state_path, hidden=hidden, status=status)
        check("privacy: forget-me with confirm drops data and hides again",
              ["2" in live["10"], "2" in live_sheets, "2:h" in live_ranks,
               "2" in hidden, status["count"]], [False, False, False, True, 1])
        lfg_state = new_host_state(host_key="hostsecret", invites=True)
        put_host_session(lfg_state, "s1", {"owner": owner_tag("2"), "name": "Mine",
                                           "address": "203.0.113.7", "port": 41750,
                                           "key": "A" * 64, "fingerprint": "AAAA-BBBB-CCCC-DDDD",
                                           "invites": True, "passcode": "",
                                           "started": time.time(), "last": time.time()})
        lfg_state["host_codes"]["K7M2Q9"] = {"session": "s1",
                                                "expires": time.time() + HOST_CODE_LIFE}
        lfg_state["host_shares"]["s1"] = {"guild_id": "10", "owner": owner_tag("2"),
                                           "code": "K7M2Q9",
                                           "expires": time.time() + HOST_CODE_LIFE}
        lfg_state["lfg"]["10"] = {"2": {"name": "Tide", "class": "", "mode": "",
                                          "tier": 0, "note": "",
                                          "expires": time.time() + LFG_LIFE}}
        weekly2 = {"2": {"week": week_key(), "monsters": 1, "elites": 0, "gold": 0,
                          "last_seen": int(time.time())}}
        sheet_hidden2 = {"2"}
        hidden2 = set()
        live_ranks["2:s"] = {"name": "Tide", "class": "Barbarian", "level": 70,
                              "paragon": 812, "hardcore": False, "last_seen": 1}
        await dispatch(Session(), "", interaction("forget-me", [{"name": "confirm", "value": True}]),
                       {}, {}, APP, sheets=live_sheets, ranks=live_ranks,
                       state_path=state_path, hidden=hidden2, host_state=lfg_state,
                       storage_key="state-secret", sheet_hidden=sheet_hidden2,
                       sessions_live={}, sessions_week=weekly2)
        check("privacy: forget-me clears lfg, host share, ranks, weekly totals and sheet flag",
              ["2" in lfg_state["lfg"].get("10", {}), "s1" in lfg_state["host_shares"],
               "2:s" in live_ranks, "2" in weekly2, "2" in sheet_hidden2, "2" in hidden2],
              [False, False, False, False, False, True])
        with tempfile.TemporaryDirectory() as cap_tmp:
            over_cap = {"%d" % n for n in range(PRIVACY_MAX + 1)}
            check("privacy: save over the cap is refused",
                  save_privacy(over_cap, os.path.join(cap_tmp, "p.json"), "state-secret"), False)

async def feature_checks():
    from aiohttp.test_utils import TestClient, TestServer

    class Reply:
        status = 204

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def text(self):
            return ""

    class Session:
        def __init__(self):
            self.posts = []

        def post(self, url, json=None):
            self.posts.append(json)
            return Reply()

    class WS:
        def __init__(self):
            self.frames = []

        async def send_json(self, frame):
            self.frames.append(frame)

    def interaction(name, options, user="2"):
        return {"id": "1", "token": "t", "type": 2, "guild_id": "10",
                "data": {"name": name, "options": options},
                "member": {"user": {"id": user, "username": "tide", "global_name": "Tide"}}}

    def component(custom_id, values=None):
        data = {"custom_id": custom_id}
        if values is not None:
            data["values"] = values
        return {"id": "2", "token": "t", "type": 3, "guild_id": "10",
                "data": data, "member": {"user": {"id": "2", "username": "tide"}}}

    with tempfile.TemporaryDirectory() as tmp:
        state_path = os.path.join(tmp, "board_state.json")
        live = {"10": {"1": players["1"], "2": players["2"], "3": players["3"]}}
        sheet2 = dict(sheet_of(json.loads(MOD_SHEET2)), user="2")
        live_sheets = {"2": (time.time(), sheet2)}
        live_ranks = {}
        hidden, sheet_hidden = set(), set()
        live_sessions = {"2": {"started_at": time.time() - 65,
                                "sheet_at": time.time(), "counts": {"monsters": 100}}}
        weekly = {"2": {"week": week_key(), "monsters": 100, "elites": 5,
                         "gold": 50000, "last_seen": int(time.time())}}
        status = {"count": -1, "at": 0.0}
        ws = WS()
        guild_members = {"10": {"1": "Arno", "2": "Tide", "3": "Sam", "4": "Kit"}}
        host_state = new_host_state(host_key="hostsecret", invites=True)
        put_host_session(host_state, "s1", {
            "owner": owner_tag("123456789012345678"), "name": "My Server",
            "address": "203.0.113.7", "port": 41750, "key": "A" * 64,
            "fingerprint": "AAAA-BBBB-CCCC-DDDD", "invites": True,
            "passcode": "PASS-SECRET-123", "started": time.time(), "last": time.time()})
        host_state["host_codes"]["K7M2Q9"] = {"session": "s1",
                                                "expires": time.time() + HOST_CODE_LIFE}

        async def send(inter, host=None, hidden_set=None, sheet_set=None, weekly_set=None,
                       members_map=None):
            sess = Session()
            await dispatch(sess, "", inter, live,
                           guild_members if members_map is None else members_map, APP,
                           ws=ws, sheets=live_sheets,
                           ranks=live_ranks, state_path=state_path,
                           hidden=hidden if hidden_set is None else hidden_set,
                           status=status, host_state=host_state if host is None else host,
                           storage_key="state-secret",
                           sheet_hidden=sheet_hidden if sheet_set is None else sheet_set,
                           sessions_live=live_sessions,
                           sessions_week=weekly if weekly_set is None else weekly_set,
                           service={"sheet": True, "host": True, "encrypted": True})
            return sess.posts[-1] if sess.posts else None

        reply = await send(interaction("privacy", [{"name": "action", "value": "hide"},
                                                   {"name": "scope", "value": "sheet"}]))
        check("privacy sheet: hides sheet only and keeps card",
              ["2" in sheet_hidden, "2" in hidden, "2" in live["10"], "2" in live_sheets,
               reply["data"].get("flags"), "sheet data is hidden" in reply["data"]["content"]],
              [True, False, True, False, 64, True])
        reply = await send(interaction("board", []))
        check("privacy sheet: card stays on the board", "Tide" in reply["data"]["content"], True)
        reply = await send(interaction("gear", [{"name": "member", "value": "2"}]))
        check("privacy sheet: gear says private", "keeps sheet data private" in reply["data"]["content"],
              True)
        reply = await send(interaction("session", [{"name": "member", "value": "2"}]))
        check("privacy sheet: session says private",
              "keeps sheet data private" in reply["data"]["content"] and
              reply["data"].get("flags") == 64, True)
        blocked_sheets, blocked_live, blocked_week = {}, {}, {}
        async with TestClient(TestServer(sheet_app(
                blocked_sheets, "secret", hidden=hidden, host_state=host_state,
                sheet_hidden={"123456789012345678"}, sessions_live=blocked_live,
                sessions_week=blocked_week))) as client:
            reply = await client.post("/sheet", json=json.loads(MOD_SHEET2),
                                      headers={"X-Sheet-Key": "secret"})
            check("privacy sheet: sheet route ignores the post",
                  [reply.status, blocked_sheets, blocked_live, blocked_week], [200, {}, {}, {}])
        reply = await send(interaction("privacy", [{"name": "action", "value": "show"},
                                                   {"name": "scope", "value": "sheet"}]))
        check("privacy sheet: show scope sheet returns sheet visibility",
              ["2" in sheet_hidden, "2" in hidden,
               "sheet data is visible" in reply["data"]["content"]], [False, False, True])
        hidden.add("2")
        reply = await send(interaction("privacy", [{"name": "action", "value": "show"},
                                                   {"name": "scope", "value": "sheet"}]))
        check("privacy sheet: show sheet while full hidden says still hidden",
              ["2" in hidden, "still fully hidden" in reply["data"]["content"]], [True, True])
        hidden.discard("2")
        live_sheets["2"] = (time.time(), sheet2)
        reply = await send(interaction("session", [{"name": "member", "value": "2"}]))
        check("session command: shows sheet session data and week",
              ["Tide (Kadala) — session" in reply["data"]["content"],
               "Hero play time" in reply["data"]["content"],
               "This week" in reply["data"]["content"], reply["data"].get("flags")], [True, True, True, 64])
        reply = await send(interaction("diagnose", []))
        check("diagnose command: private and complete",
              [reply["data"].get("flags"), "D3RPC diagnosis" in reply["data"]["content"],
               "Build" in reply["data"]["content"], "Sheet endpoint: on" in reply["data"]["content"],
               "state-secret" in reply["data"]["content"]], [64, True, True, True, False])
        reply = await send(interaction("help", []))
        menu = reply["data"].get("components") or []
        check("help menu: private select and every command",
              [reply["data"].get("flags"),
               menu[0]["components"][0]["custom_id"] if menu else "",
               len(menu[0]["components"][0]["options"]) if menu else 0],
              [64, HELP_MENU_ID, len(NAMES)])
        reply = await send(component(HELP_MENU_ID, ["ranks"]))
        check("help menu: select updates the page with a back button",
              [reply["type"], "**D3RPC — /ranks**" in reply["data"]["content"],
               reply["data"]["components"][0]["components"][0]["custom_id"]],
              [7, True, HELP_BACK_ID])
        reply = await send(component(HELP_BACK_ID))
        check("help menu: back returns to the list",
              [reply["type"], reply["data"]["content"] == help_text(),
               reply["data"]["components"][0]["components"][0]["custom_id"]],
              [7, True, HELP_MENU_ID])
        check("help menu: unknown help component is acknowledged",
              (await send(component(HELP_PREFIX + "nope"))) == {"type": 6}, True)
        check("help menu: other components are acknowledged safely",
              (await send(component("other:thing"))) == {"type": 6}, True)

        reply = await send(interaction("presence", []))
        content = reply["data"]["content"]
        check("presence scope: caller sees own card and sheet, not others",
              ["Tide" in content, "✔ card" in content, "sheet: 2 items" in content,
               "Sam" in content, "Overwatch" in content], [True, True, True, False, False])
        check("presence scope: caller answer is private", reply["data"].get("flags"), 64)
        reply = await send(interaction("presence", [{"name": "member", "value": "3"}]))
        content = reply["data"]["content"]
        check("presence scope: another member gets card and sheet summary only",
              ["Sam" in content, "no card · 1 other activity" in content, "Overwatch" in content,
               "In a match" in content, "pictures" in content, "sheet: none" in content],
              [True, True, False, False, False, True])
        check("presence scope: another member answer is private", reply["data"].get("flags"), 64)
        reply = await send(interaction("presence", [], user="3"))
        content = reply["data"]["content"]
        check("presence scope: the caller keeps their own activity details",
              ["Sam" in content, "Overwatch" in content, "In a match" in content,
               "Tide" in content, reply["data"].get("flags")], [True, True, True, False, 64])
        reply = await send(interaction("presence", [{"name": "member", "value": "3"}]),
                           hidden_set={"3"})
        check("presence scope: a hidden member stays private",
              ["keeps player data private" in reply["data"]["content"],
               "Overwatch" in reply["data"]["content"], reply["data"].get("flags")], [True, False, 64])
        reply = await send(interaction("presence", [{"name": "member", "value": "4"}]))
        check("presence scope: a member with no presence says so",
              ["Kit" in reply["data"]["content"], "no presence seen yet" in reply["data"]["content"],
               reply["data"].get("flags")], [True, True, 64])
        reply = await send(interaction("presence", [{"name": "member", "value": "999"}]))
        check("presence scope: an unknown member says it is not in this server",
              ["not in this server" in reply["data"]["content"],
               "no presence seen yet" in reply["data"]["content"],
               "999" in reply["data"]["content"], reply["data"].get("flags")],
              [True, False, False, 64])

        reply = await send(interaction("host", [], user="123456789012345678"))
        check("host: view reports LFG share off",
              ["LFG share: off" in reply["data"]["content"], reply["data"].get("flags")], [True, 64])
        reply = await send(interaction("host", [{"name": "share", "value": "on"}],
                                       user="123456789012345678"))
        check("host: share on is private and names the server only for lfg",
              ["LFG share: on in this server" in reply["data"]["content"],
               "PASS-SECRET-123" in reply["data"]["content"], reply["data"].get("flags")],
              [True, False, 64])
        reply = await send(interaction("lfg", [{"name": "action", "value": "open"},
                                               {"name": "class", "value": "Barbarian"},
                                               {"name": "mode", "value": "hardcore"},
                                               {"name": "tier", "value": 90},
                                               {"name": "note", "value": "Push"}]))
        content = reply["data"]["content"]
        check("lfg open: public request and shared host without private details",
              ["Tide" in content, "Barbarian" in content, "hardcore" in content, "GR 90" in content,
               "Push" in content, "My Server" in content, "K7M2Q9" in content,
               "203.0.113.7" in content, "AAAA-BBBB-CCCC-DDDD" in content,
               "PASS-SECRET-123" in content, reply["data"].get("flags")],
              [True, True, True, True, True, True, True, False, False, False, None])
        reply = await send(interaction("lfg", [{"name": "action", "value": "list"},
                                               {"name": "class", "value": "Wizard"}]))
        check("lfg list: class filter excludes other requests",
              ["Tide" in reply["data"]["content"], "My Server" in reply["data"]["content"]],
              [False, True])
        reply = await send(interaction("lfg", [{"name": "action", "value": "list"},
                                               {"name": "tier", "value": 100}]))
        check("lfg list: tier minimum filters requests", "Tide" in reply["data"]["content"], False)
        reply = await send(interaction("lfg", [{"name": "action", "value": "open"}]))
        content = reply["data"]["content"]
        check("lfg open: fills class and mode from the live card and marks in game now",
              ["Tide" in content, "Barbarian" in content, "hardcore" in content,
               "in game now" in content], [True, True, True, True])
        check("lfg list: shared host line includes a /join hint",
              "/join code: K7M2Q9" in content, True)
        reply = await send(interaction("lfg", [{"name": "action", "value": "close"}]))
        check("lfg close: removes the caller request and stays private",
              ["closed" in reply["data"]["content"].lower(), reply["data"].get("flags")], [True, 64])
        other = new_host_state(host_key="hostsecret", invites=True)
        other["lfg"]["10"] = {"2": {"name": "Tide", "class": "Barbarian", "mode": "",
                                          "tier": 0, "note": "", "expires": time.time() + LFG_LIFE}}
        reply = await send(interaction("lfg", [{"name": "action", "value": "list"}]),
                           hidden_set={"2"})
        check("lfg: hidden member is left out of the list", "Tide" in reply["data"]["content"], False)
        reply = await send(interaction("lfg", [{"name": "action", "value": "open"}]),
                           hidden_set={"2"})
        check("lfg: hidden member cannot open a request",
              ["Your data is hidden" in reply["data"]["content"], reply["data"].get("flags")],
              [True, 64])
        reply = await send(interaction("host", [{"name": "share", "value": "off"}],
                                       user="123456789012345678"))
        check("host: share off hides the server from lfg",
              ["LFG share: off" in reply["data"]["content"],
               "My Server" in lfg_text(host_state, "10")], [True, False])
        host_state["host_shares"]["old"] = {"guild_id": "10", "owner": owner_tag("9"),
                                               "code": "OLD999", "expires": time.time() - 1}
        clean_lfg(host_state)
        check("lfg: cleanup drops expired shared hosts", "old" in host_state["host_shares"], False)
        host_state["lfg"]["10"] = {"2": {"name": "Tide", "class": "", "mode": "", "tier": 0,
                                          "note": "", "expires": time.time() + LFG_LIFE}}
        hidden.add("2")
        reply = await send(interaction("privacy", [{"name": "action", "value": "hide"}]))
        check("privacy hide all: clears weekly totals and lfg entries",
              ["2" in hidden, "2" in weekly, "2" in host_state["lfg"].get("10", {})],
              [True, False, False])
        full_hidden = {"%d" % n for n in range(1, PRIVACY_MAX + 1)}
        reply = await send(interaction("privacy", [{"name": "action", "value": "hide"}],
                                       user="99999"), hidden_set=full_hidden)
        check("privacy cap: full hidden list fails loudly and keeps records",
              ["private list is full" in reply["data"]["content"],
               "99999" in full_hidden, len(full_hidden) == PRIVACY_MAX,
               reply["data"].get("flags")], [True, False, True, 64])
        full_sheet = {"%d" % n for n in range(1, PRIVACY_MAX + 1)}
        reply = await send(interaction("privacy", [{"name": "action", "value": "hide"},
                                                   {"name": "scope", "value": "sheet"}],
                                       user="99999"), sheet_set=full_sheet)
        check("privacy cap: full sheet list fails loudly and keeps records",
              ["private list is full" in reply["data"]["content"],
               "99999" in full_sheet, len(full_sheet) == PRIVACY_MAX,
               reply["data"].get("flags")], [True, False, True, 64])

asyncio.run(privacy_checks())
asyncio.run(feature_checks())

# New feature checks.
with tempfile.TemporaryDirectory() as tmp:
    ppath = os.path.join(tmp, "board_state.privacy.json")
    check("privacy state: save hidden and sheet hidden",
          save_privacy({"1"}, ppath, "state-secret", {"2"}), True)
    check("privacy state: both lists load back",
          load_privacy_state(ppath, "state-secret"), ({"1"}, {"2"}))
    check("privacy state: old loader still returns full hidden",
          load_privacy(ppath, "state-secret"), {"1"})
    check("privacy state: wrong key gives empty lists",
          load_privacy_state(ppath, "wrong-secret"), (set(), set()))
    legacy = os.path.join(tmp, "legacy.privacy.json")
    with open(legacy, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "hidden": ["3"]}, f)
    check("privacy state: legacy file has no sheet hidden",
          load_privacy_state(legacy, "state-secret"), ({"3"}, set()))

rr = {}
made = card("Greater Rift 120", "Barb · LVL 70 · Paragon 900 · HC")
check("ranks v2: season and rift saved",
      update_ranks(rr, "2", "Tide", made, now=100,
                   sheet={"v": 2, "season": 34, "hardcore": True}), True)
check("ranks v2: fields",
      [rr["2:h"].get("season"), rr["2:h"].get("rift_best"), rr["2:h"].get("rift_last")],
      [34, 120, 120])
update_ranks(rr, "2", "Tide", card("Greater Rift 90", "Barb · LVL 70 · Paragon 900 · HC"),
             now=400, sheet={"v": 2, "season": 35, "hardcore": True})
check("ranks v2: best rift never falls, last follows card, season updates",
      [rr["2:h"].get("season"), rr["2:h"].get("rift_best"), rr["2:h"].get("rift_last")],
      [35, 120, 90])
update_ranks(rr, "2", "Tide", card("New Tristram · Act 1", "Barb · LVL 70 · Paragon 900 · HC"),
             now=700)
check("ranks v2: a card with no rift keeps saved rift values",
      [rr["2:h"].get("rift_best"), rr["2:h"].get("rift_last")], [120, 90])
check("ranks v2: season helper needs a display name for a new record",
      update_rank_season(rr, "9", {"v": 2, "class": "Monk", "level": 70,
                                    "season": 36, "hardcore": False}), False)
check("ranks v2: sheet creates a saved record with a known display name",
      update_rank_season(rr, "5", {"v": 2, "class": "Barbarian", "level": 70,
                                    "paragon": 900, "hardcore": True, "season": 34,
                                    "rift_tier": 110}, name="Tide", now=500), True)
check("ranks v2: sheet-created record fields",
      [rr["5:h"].get("name"), rr["5:h"].get("class"), rr["5:h"].get("level"),
       rr["5:h"].get("paragon"), rr["5:h"].get("hardcore"), rr["5:h"].get("season"),
       rr["5:h"].get("rift_best"), rr["5:h"].get("rift_last"), rr["5:h"].get("last_seen")],
      ["Tide", "Barbarian", 70, 900, True, 34, 110, 110, 500])
check("ranks v2: season helper updates existing softcore record",
      update_rank_season({"3:s": {"name": "Arno", "season": 1}},
                         "3", {"v": 2, "season": 34, "hardcore": False}), True)
rr2 = {
    "a:h": {"name": "Zed", "class": "Monk", "level": 70, "paragon": 100, "hardcore": True,
            "last_seen": 1, "season": 34, "rift_best": 110},
    "b:h": {"name": "Amy", "class": "Monk", "level": 70, "paragon": 900, "hardcore": True,
            "last_seen": 2, "season": 34, "rift_best": 120},
    "c:h": {"name": "Bob", "class": "Monk", "level": 70, "paragon": 999, "hardcore": True,
            "last_seen": 3, "season": 33, "rift_best": 130},
}
rift_board = ranks_text(rr2, True, sort="rift")
check("ranks v2: rift sort title and order",
      [rift_board.splitlines()[0], [line.split("**")[1] for line in rift_board.splitlines()[2:5]]],
      ["🏅 **Diablo III — Hardcore ranks · by Greater Rift**", ["Bob", "Amy", "Zed"]])
season_board = ranks_text(rr2, True, season=34)
check("ranks v2: season filter and rows",
      ["Season 34" in season_board.splitlines()[0], "Bob" in season_board, "S34" in season_board,
       "GR 120" in season_board], [True, False, True, True])
with tempfile.TemporaryDirectory() as tmp:
    rpath = os.path.join(tmp, "ranks.json")
    check("ranks v2: save with optional fields", save_ranks(rr, rpath, "state-secret"), True)
    check("ranks v2: round trip keeps optional fields", load_ranks(rpath, "state-secret"), rr)

sh = sheet_of(json.loads(MOD_SHEET2))
sh = dict(sh, user="2")
live, weekly = {}, {}
check("session: first sheet starts watch and weekly totals",
      note_session_sheet(sh, live, weekly, now=1000), True)
check("session: live and weekly first values",
      [live["2"]["started_at"], weekly["2"]["monsters"], weekly["2"]["elites"],
       weekly["2"]["gold"]], [1000, 100, 5, 50000])
sh2 = dict(sh, session={"monsters": 120, "elites": 7, "gold": 60000})
note_session_sheet(sh2, live, weekly, now=1060)
check("session: deltas add once and watch start stays",
      [weekly["2"]["monsters"], weekly["2"]["elites"], weekly["2"]["gold"],
       live["2"]["started_at"]], [120, 7, 60000, 1000])
sh_empty = {key: value for key, value in sh.items() if key != "session"}
note_session_sheet(sh_empty, live, weekly, now=1090)
check("session: sheet with no counts keeps the last counts",
      [weekly["2"]["monsters"], live["2"]["counts"].get("monsters"),
       live["2"]["started_at"]], [120, 120, 1000])
sh3 = dict(sh, session={"monsters": 3, "elites": 1, "gold": 500})
note_session_sheet(sh3, live, weekly, now=1120)
check("session: count drop starts a new session",
      [weekly["2"]["monsters"], weekly["2"]["elites"], weekly["2"]["gold"],
       live["2"]["started_at"]], [123, 8, 60500, 1120])
stext = session_text({"10": players}, {}, "10", "2", APP, sh,
                     live={"2": {"started_at": 1000}}, weekly=weekly, now=1120)
check("session text: hero, counts, currency, hero time and week",
      ["Diablo III — Tide (Kadala) — session" in stext, "100 monsters" in stext,
       "Blood shards" in stext, "Hero play time" in stext,
       "Watched this session" in stext, "This week" in stext,
       "Party names are never kept" in stext], [True] * 7)
check("session text: no sheet",
      "no fresh sheet" in session_text({"10": players}, {}, "10", "2", APP, None),
      True)
check("session text: member not in server",
      ["is not in this server" in session_text({"10": players}, {}, "10", "999", APP, sh),
       "Kadala" not in session_text({"10": players}, {}, "10", "999", APP, sh)], [True, True])
check("session text: sheet private",
      "keeps sheet data private" in session_text({"10": players}, {}, "10", "2", APP, sh,
                                                  sheet_hidden={"2"}), True)
check("session text: hidden member",
      "private" in session_text({"10": players}, {}, "10", "2", APP, sh, hidden={"2"}), True)
check("session text: week rollover resets weekly values",
      note_session_sheet(sh, live, weekly, now=1000 + 8 * 86400) and
      weekly["2"]["monsters"] == 100, True)
with tempfile.TemporaryDirectory() as tmp:
    spath = sessions_path(os.path.join(tmp, "board_state.json"))
    check("sessions: path beside state", spath.endswith("board_state.sessions.json"), True)
    check("sessions: save encrypted", save_sessions({"2": weekly["2"]}, spath, "state-secret"), True)
    raw_s = open(spath, encoding="utf-8").read()
    check("sessions: no plaintext id or data", ["\"2\"" in raw_s, '"encrypted"' in raw_s],
          [False, True])
    check("sessions: round trip", load_sessions(spath, "state-secret"), {"2": weekly["2"]})
    check("sessions: wrong key empty", load_sessions(spath, "wrong-secret"), {})
    check("sessions: forget removes one user", forget_sessions(weekly, "2") and "2" not in weekly,
          True)
check("help menu: has one select menu for every command",
      [len(help_menu_components()[0]["components"][0]["options"]),
       help_menu_components()[0]["components"][0]["custom_id"]],
      [len(NAMES), HELP_MENU_ID])
check("help menu: back button id", help_back_components()[0]["components"][0]["custom_id"],
      HELP_BACK_ID)
check("component reply: update type 7",
      component_reply("page", help_back_components(), update=True)["type"], 7)
check("component reply: normal private type 4",
      component_reply("list", help_menu_components(), private=True)["data"].get("flags"), 64)
diag = diagnose_text({"10": players}, {}, "10", "2", APP, sheets={"2": (time.time(), sh)},
                     service={"sheet": True, "host": True, "encrypted": True}, storage_key="SECRET-X")
check("diagnose: build, card, sheet and services without secrets",
      ["Build" in diag, "Card: seen" in diag, "Sheet: fresh" in diag,
       "Sheet endpoint: on" in diag, "Host routes: on" in diag,
       "Saved data encryption: on" in diag, "SECRET-X" in diag],
      [True, True, True, True, True, True, False])
check("diagnose: no card advice",
      "Discord presence is on" in diagnose_text({"10": {"4": players["4"]}}, {}, "10", "4", APP),
      True)
check("diagnose: sheet private state",
      "scope: sheet" in diagnose_text({"10": players}, {}, "10", "2", APP, sheets={"2": (time.time(), sh)},
                                      sheet_hidden={"2"}), True)

check("gateway: resume url adds the query",
      gateway_url("wss://gateway-us-east1-b.discord.gg",
                  "wss://gateway.discord.gg/?v=10&encoding=json"),
      "wss://gateway-us-east1-b.discord.gg/?v=10&encoding=json")
check("gateway: resume url with a slash adds the query",
      gateway_url("wss://gateway-us-east1-b.discord.gg/", "wss://fallback"),
      "wss://gateway-us-east1-b.discord.gg/?v=10&encoding=json")
check("gateway: resume url keeps its query",
      gateway_url("wss://resume.example/?v=10&encoding=json", "wss://fallback"),
      "wss://resume.example/?v=10&encoding=json")
check("gateway: empty resume url uses the fallback",
      gateway_url("", "wss://fallback"), "wss://fallback")
gateway_state = {"id": "sess-1", "url": "wss://resume.example", "seq": 42, "resume": True}
clear_gateway_session(gateway_state)
check("gateway: clear session removes resume data", gateway_state,
      {"id": "", "url": "", "seq": None, "resume": False})
check("gateway: fatal close codes have clear hints",
      [bool(gateway_close_hint(code)) for code in (4004, 4010, 4011, 4012, 4013, 4014)],
      [True] * 6)
check("gateway: bad token hint names the fix",
      "check the token" in gateway_close_hint(4004), True)
check("gateway: non-fatal closes have no hint",
      [gateway_close_hint(1006), gateway_close_hint(None), gateway_close_hint("x")], ["", "", ""])
check("ranks v2: sheet rift updates an existing record",
      update_rank_season({"3:s": {"name": "Arno", "hardcore": False}},
                         "3", {"v": 2, "rift_tier": 100, "rift_progress": 50}), True)
rift_rank = {"3:s": {"name": "Arno", "class": "Monk", "level": 70, "paragon": 100,
                      "hardcore": False, "last_seen": 1}}
update_rank_season(rift_rank, "3", {"v": 2, "hardcore": False, "rift_tier": 100})
check("ranks v2: sheet rift sets best and last",
      [rift_rank["3:s"].get("rift_best"), rift_rank["3:s"].get("rift_last")], [100, 100])
update_rank_season(rift_rank, "3", {"v": 2, "hardcore": False, "rift_tier": 90})
check("ranks v2: lower sheet rift keeps best and moves last",
      [rift_rank["3:s"].get("rift_best"), rift_rank["3:s"].get("rift_last")], [100, 90])
update_rank_season(rift_rank, "3", {"v": 2, "hardcore": False, "rift_tier": 0,
                                     "rift_progress": 0})
check("ranks v2: zero sheet rift clears nothing",
      [rift_rank["3:s"].get("rift_best"), rift_rank["3:s"].get("rift_last")], [100, 90])
sheet_rift_ranks = {}
update_ranks(sheet_rift_ranks, "5", "Nova",
             card("New Tristram · Act 1", "Wizard · LVL 70 · Paragon 10"), now=100,
             sheet={"v": 2, "rift_tier": 55})
check("ranks v2: sheet rift fills a record without a card rift",
      [sheet_rift_ranks["5:s"].get("rift_best"), sheet_rift_ranks["5:s"].get("rift_last")],
      [55, 55])

reply = command_reply(board)
check("the command answers with a message", reply["type"], 4)
check("the answer is the board", reply["data"]["content"], board)
check("no private flag by default", "flags" in reply["data"], False)
check("a quiet answer is only for the caller", command_reply(board, private=True)["data"]["flags"], 64)
check("an embed answer carries no text and keeps the flags",
      command_reply("", True, {"title": "x"})["data"],
      {"allowed_mentions": {"parse": []}, "embeds": [{"title": "x"}], "flags": 64})
check("every answer disables mention parsing",
      command_reply("hello", False)["data"]["allowed_mentions"], {"parse": []})

print()
print("%d check(s) failed" % failed if failed else "board test: all checks passed")
sys.exit(1 if failed else 0)
