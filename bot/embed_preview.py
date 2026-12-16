#!/usr/bin/env python3
"""What each command would look like as a Discord embed.

  python3 embed_preview.py

This is a preview of the embed shape for every command. Only /player sends an embed
today (player_embed in board.py); the other commands still send plain text. Every
card below is built from the bot's own answer functions, so the rows, the order
and the count are the real ones. The colour bar on the left takes the place of
the repeated character in a plain-text list, so a row does not carry it twice.
"""

import asyncio
import json

from board import (MARK, board_text, help_page, help_text, player_text,
                   invite_text, online_text, ping_text, presence_text,
                   ranks_text, top_text, update_ranks, who_text)

APP = "962491557716566056"
GUILD = "10"

# One colour for each command: gold for the boards, a dim grey for the debug page,
# red for hardcore, steel for softcore.
COLOR = {"board": 0xC7A252, "online": 0x2E7D8F, "presence": 0x95A5A6, "who": 0x4F8EF7,
         "player": 0x2C3E50,
         "me": 0x9B59B6, "top": 0xD4AF37, "ranks": 0xB8860B, "ping": 0x3498DB,
         "invite": 0x7289DA, "help": 0xA0785A, "page": 0x8D6E63}


def presence(user_id, username, activities=None, status="online"):
    return {"user": {"id": user_id, "username": username, "global_name": username.capitalize()},
            "status": status, "activities": activities or []}


def card(details, state=None, assets=None):
    activity = {"name": "Diablo III", "application_id": APP, "details": details}
    if state:
        activity["state"] = state
    activity["assets"] = assets or {"large_image": "game"}
    return activity


# Three players, the same shapes as the README samples: one in the story, one in
# a rift on hardcore, one in the menus on high Paragon. One member has no card.
players = {
    "1": ("Arno", presence("1", "arno", [card("New Tristram · Act 1", "Necro · LVL 61")])),
    "2": ("Tide", presence("2", "tide", [
        dict(card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC",
                  {"large_image": "rift", "small_image": "diff_torment13",
                   "large_text": "The Fallen Star", "small_text": "Torment XIII"}),
             party={"id": "d3", "size": [2, 4]})])),
    "3": ("Kit", presence("3", "kit", [card("In the menus", "Monk · LVL 70 · Paragon 1200")])),
    "4": ("Sam", presence("4", "sam", [])),
}
members = {GUILD: {user_id: name for user_id, (name, _) in players.items()}}

# The sheet the mod posts to the endpoint: the gear and the numbers a card has no
# room for. /player adds this when it is fresh.
sheet = {"user": "2", "hero": "Kadala", "damage": 4270000, "toughness": 31000000,
         "healing": 120000, "mainstat": 21400,
         "items": [{"slot": "Head", "name": "Mask of the Searing Sky"},
                   {"slot": "Torso", "name": "Cindercoat"},
                   {"slot": "Right Hand", "name": "The Furnace"},
                   {"slot": "Neck", "name": "The Traveler's Pledge"}]}


def parts_of(text, mark):
    """The current answer as an embed: title, rows, note.

    The first line holds the character and the bold title. A line in italics at
    the end is the count. Every other line is a row, and its own character is
    dropped: in an embed the colour bar shows it once.
    """
    lines = text.splitlines()
    title = lines[0].strip()
    if title.startswith(mark):
        title = title[len(mark):].strip()
    title = title.replace("**", "")      # an embed title has no bold
    rows, note = [], ""
    for line in lines[1:]:
        if not line.strip():
            continue
        if line.startswith("_") and line.endswith("_") and len(line) > 2:
            note = line[1:-1]
            continue
        if line.startswith(mark + " "):
            line = line[len(mark) + 1:]
        rows.append(line)
    return title, rows, note


def embed(name, mark, text, color):
    """One card: the command on the small top line, the title, the rows, the count."""
    title, rows, note = parts_of(text, mark)
    data = {"author": {"name": "%s /%s" % (mark, name)}, "title": title, "color": color}
    if rows:
        data["description"] = "\n".join(rows)[:4096]
    if note:
        data["footer"] = {"text": note}
    return data


def show(name, data):
    """A card the way Discord draws it: a colour bar on the left, then the lines."""
    print("  #%06X  %s" % (data["color"], "═" * 46))
    print("  ▌ %s" % data["author"]["name"])
    print("  ▌ %s" % data["title"])
    if data.get("description"):
        print("  ▌")
        for line in data["description"].splitlines():
            print("  ▌ %s" % line)
    if data.get("footer"):
        print("  ▌")
        print("  ▌ %s" % data["footer"]["text"])
    print()


async def main():
    here = {GUILD: players}          # the bot holds players per server
    saved_ranks = {}
    for user_id, (name, presence_data) in players.items():
        for activity in presence_data.get("activities") or []:
            if activity.get("application_id") == APP:
                update_ranks(saved_ranks, user_id, name, activity)

    class Fake:
        async def ping(self):
            return None

    cards = [
        ("board", MARK["board"], board_text(players, APP), COLOR["board"]),
        ("online", MARK["online"], online_text(here, APP), COLOR["online"]),
        ("presence", MARK["presence"], presence_text(players, APP), COLOR["presence"]),
        ("who", MARK["who"], who_text(here, members, GUILD, "2", APP), COLOR["who"]),
        ("player", MARK["player"], player_text(here, members, GUILD, "2", APP, sheet), COLOR["player"]),
        ("me", MARK["me"], who_text(here, members, GUILD, "1", APP, MARK["me"]), COLOR["me"]),
        ("top", MARK["top"], top_text(players, "paragon", APP), COLOR["top"]),
        ("top", MARK["top"], top_text(players, "paragon", APP, hardcore=True), COLOR["top"]),
        ("top", MARK["top"], top_text(players, "paragon", APP, wanted_class="Necromancer"),
         COLOR["top"]),
        ("top", MARK["top"], top_text(players, "paragon", APP, rift_only=True), COLOR["top"]),
        ("ranks", MARK["ranks"], ranks_text(saved_ranks, False), COLOR["ranks"]),
        ("ranks", "🏅", ranks_text(saved_ranks, True), COLOR["ranks"]),
        ("ping", MARK["ping"], await ping_text(Fake()), COLOR["ping"]),
        ("invite", MARK["invite"], invite_text("999"), COLOR["invite"]),
        ("help", MARK["help"], help_text(), COLOR["help"]),
        ("help", "📖", help_page("board"), COLOR["page"]),
    ]
    print("D3RPC embeds: one card for each command\n")
    for name, mark, text, color in cards:
        data = embed(name, mark, text, color)
        show(name, data)
        if name == "board":
            print("  as JSON:")
            print("  " + json.dumps({"type": 4, "data": {"embeds": [data]}}, ensure_ascii=False))
            print()


if __name__ == "__main__":
    asyncio.run(main())
