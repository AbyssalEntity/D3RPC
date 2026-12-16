#!/usr/bin/env python3
"""A stand-in for Discord, for the board's test: a gateway and a REST server.

  python3 fake_discord.py

Gateway on ws://127.0.0.1:8765, in two sessions, which the bot sees as a
reconnect:

  session 1  two servers. Arno's card carries no application id, as the local
             Discord itself sends it; Tide's carries the mod's; Sam plays another
             game; Kit is in the second server. /board, then Arno leaves, /board,
             then the bot is removed from the first server, /board. The socket
             then closes.
  session 2  READY without the second server, and the first server without Arno
             and without Kit. /board, /online, /help, /presence, then who, /top
             with its filters and sort, ping, invite, one help page, me, a bad
             Paragon value and one more command, which must still answer, then
             /player for one member (version 1 sheet), ranks (hardcore and
             softcore), and /player again after a version 2 sheet arrives. Both
             stale entries must be gone from live answers; saved ranks keep the
             players seen in any server.

REST on http://127.0.0.1:8766: it takes the command list and every answer. Any
other call, and any message call, prints UNEXPECTED and answers 404: a bot that
posts in a channel must be loud in the test.
"""
import asyncio
import json

from aiohttp import web
import websockets

APP = "962491557716566056"
BOT_APP = "999"           # the bot's own application id, used to register commands
GUILD = "10"
OTHER = "20"
SERVER_NAME = "Test Server"
USE_BOARD_1 = "555"
USE_BOARD_2 = "556"
USE_BOARD_3 = "557"
USE_BOARD_4 = "558"
USE_ONLINE = "559"
USE_HELP = "560"
USE_PRESENCE = "561"
USE_WHO = "562"
USE_TOP = "563"
USE_TOP_CLASS = "564"
USE_TOP_MODE = "565"
USE_TOP_PARAGON = "566"
USE_TOP_RIFT = "567"
USE_TOP_SORT = "568"
USE_PING = "569"
USE_INVITE = "570"
USE_HELP_PAGE = "571"
USE_ME = "572"
USE_BAD = "573"
USE_AFTER = "574"
USE_PLAYER = "575"
USE_RANKS_HC = "576"
USE_RANKS_SC = "577"
USE_PLAYER_V2 = "578"

connections = 0


def card(details, state=None, assets=None, app=APP):
    activity = {"name": "Diablo III", "type": 0, "details": details}
    if app:
        activity["application_id"] = app
    if state:
        activity["state"] = state
    if assets:
        activity["assets"] = assets
    return activity


def presence(user_id, name, activities):
    return {"user": {"id": user_id, "username": name.lower(), "global_name": name},
            "status": "online", "activities": activities}


def member(user_id, name):
    return {"user": {"id": user_id, "username": name.lower(), "global_name": name}}


def use(interaction_id, command="board", options=None):
    return json.dumps({
        "op": 0, "t": "INTERACTION_CREATE", "s": 9,
        "d": {"id": interaction_id, "token": "tok", "type": 2, "channel_id": "1",
              "guild_id": GUILD,
              "data": {"name": command, "options": options or []},
              "member": {"user": {"id": "2", "username": "tide", "global_name": "Tide"}}},
    })


def ready(guilds):
    return json.dumps({"op": 0, "t": "READY", "s": 1,
                       "d": {"user": {"id": BOT_APP, "username": "testbot"},
                             "application": {"id": BOT_APP},
                             "guilds": [{"id": g} for g in guilds]}})


def guild_create(guild_id, members, presences, name=SERVER_NAME):
    return json.dumps({"op": 0, "t": "GUILD_CREATE", "s": 2,
                       "d": {"id": guild_id, "name": name,
                             "members": members, "presences": presences}})


async def listen(websocket, seconds=None, session=0):
    """Answer heartbeats, print the bot's own status, and stop after `seconds`."""
    end = None if seconds is None else asyncio.get_event_loop().time() + seconds
    told = False                   # one line per session is enough to see the heartbeat
    while True:
        if end is not None and asyncio.get_event_loop().time() >= end:
            return
        try:
            frame = json.loads(await asyncio.wait_for(websocket.recv(), timeout=0.2))
        except asyncio.TimeoutError:
            continue
        except websockets.ConnectionClosed:
            return
        if frame.get("op") == 1:
            if not told:
                told = True
                print("HEARTBEAT session %d" % session, flush=True)
            await websocket.send(json.dumps({"op": 11}))
        elif frame.get("op") == 3:
            activities = (frame.get("d") or {}).get("activities") or [{}]
            print("STATUS %s" % activities[0].get("name"), flush=True)


async def gateway(websocket):
    global connections
    connections += 1
    session = connections
    print("SESSION %d" % session, flush=True)
    # A short interval, so a heartbeat is alive when session 1 closes. A closed
    # connection must cancel its beat task without an unhandled error.
    await websocket.send(json.dumps({"op": 10, "d": {"heartbeat_interval": 400}}))
    identify = json.loads(await websocket.recv())
    print("IDENTIFY intents=%d" % (identify.get("d") or {}).get("intents", 0), flush=True)

    if session == 1:
        await websocket.send(ready([GUILD, OTHER]))
        await websocket.send(guild_create(
            GUILD,
            [member("1", "Arno"), member("2", "Tide"), member("3", "Sam")],
            [presence("1", "Arno", [card("New Tristram · Act 1", "Necro · LVL 61",
                                         {"large_image": "game", "small_image": "diff_torment6"},
                                         app=None)]),
             presence("3", "Sam", [{"name": "Overwatch", "type": 0, "details": "In a match",
                                    "application_id": "356875570916753438"}])]))
        await websocket.send(guild_create(
            OTHER, [member("4", "Kit")],
            [presence("4", "Kit", [card("Old Ruins", "Crusader · LVL 70")])],
            name="Second Server"))
        await asyncio.sleep(0.8)
        await websocket.send(json.dumps({
            "op": 0, "t": "PRESENCE_UPDATE", "s": 3,
            "d": {"guild_id": GUILD,
                  "user": {"id": "2", "username": "tide", "global_name": "Tide"},
                  "status": "online",
                  "activities": [card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC",
                                      assets={"large_image": "game",
                                              "small_image": "diff_torment13"})]},
        }))
        await asyncio.sleep(0.8)
        await websocket.send(use(USE_BOARD_1))
        await asyncio.sleep(0.8)
        await websocket.send(json.dumps({"op": 0, "t": "GUILD_MEMBER_REMOVE", "s": 5,
                                         "d": {"guild_id": GUILD, "user": {"id": "1"}}}))
        await asyncio.sleep(0.3)
        await websocket.send(use(USE_BOARD_2))
        await asyncio.sleep(0.8)
        await websocket.send(json.dumps({"op": 0, "t": "GUILD_DELETE", "s": 6,
                                         "d": {"id": GUILD}}))
        await asyncio.sleep(0.3)
        await websocket.send(use(USE_BOARD_3))
        await listen(websocket, seconds=0.5, session=session)
        # Drop the TCP connection with no close frame, as a lost network does.
        # The bot must see code 1006, then reconnect; its old heartbeat must
        # stop without a task error.
        websocket.transport.abort()
        return

    # Session 2: the second server is gone, and Arno and Kit left while we were away.
    await websocket.send(ready([GUILD]))
    await websocket.send(guild_create(
        GUILD, [member("2", "Tide")],
        [presence("2", "Tide", [card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC",
                                     assets={"large_image": "game",
                                             "small_image": "diff_torment13"})])]))
    await asyncio.sleep(0.5)
    await websocket.send(use(USE_BOARD_4))
    await asyncio.sleep(0.3)
    await websocket.send(use(USE_ONLINE, "online"))
    await asyncio.sleep(0.3)
    await websocket.send(use(USE_HELP, "help"))
    await asyncio.sleep(0.3)
    await websocket.send(use(USE_PRESENCE, "presence"))
    await asyncio.sleep(0.6)
    for interaction_id, name, options in (
            (USE_WHO, "who", [{"name": "member", "value": "2"}]),
            (USE_TOP, "top", [{"name": "sort", "value": "paragon"}]),
            (USE_TOP_CLASS, "top", [{"name": "class", "value": "Barbarian"}]),
            (USE_TOP_MODE, "top", [{"name": "mode", "value": "hardcore"}]),
            (USE_TOP_PARAGON, "top", [{"name": "paragon", "value": 800}]),
            (USE_TOP_RIFT, "top", [{"name": "rift", "value": True},
                                    {"name": "public", "value": True}]),
            (USE_TOP_SORT, "top", [{"name": "sort", "value": "name"}]),
            (USE_PING, "ping", []),
            (USE_INVITE, "invite", []),
            (USE_HELP_PAGE, "help", [{"name": "command", "value": "top"}]),
            (USE_ME, "me", []),
            (USE_BAD, "top", [{"name": "paragon", "value": "abc"}]),
            (USE_AFTER, "top", []),
            (USE_PLAYER, "player", [{"name": "member", "value": "2"}]),
            (USE_RANKS_HC, "ranks", [{"name": "mode", "value": "hardcore"}]),
            (USE_RANKS_SC, "ranks", [{"name": "mode", "value": "softcore"}])):
        await websocket.send(use(interaction_id, name, options))
        await asyncio.sleep(0.35)
    # Leave a clear gap after the version 1 answer, then wait for the version 2
    # sheet and ask for /player again.
    await asyncio.sleep(4.5)
    await websocket.send(use(USE_PLAYER_V2, "player", [{"name": "member", "value": "2"}]))
    await asyncio.sleep(0.4)
    # The last server goes too: the count must fall back to zero.
    await websocket.send(json.dumps({"op": 0, "t": "GUILD_DELETE", "s": 10,
                                     "d": {"id": GUILD}}))
    await listen(websocket, session=session)


async def commands(request):
    body = await request.json()
    names = ",".join(c.get("name") for c in body)
    print("COMMANDS %s in guild %s" % (names, request.match_info.get("guild", "-")), flush=True)
    return web.json_response(body)


async def me(request):
    header = request.headers.get("Authorization", "")
    print("KEEPALIVE %s" % ("token" if header.startswith("Bot ") else "no token"), flush=True)
    return web.json_response({"id": "999", "username": "testbot"})


async def callback(request):
    body = await request.json()
    content = (body.get("data") or {}).get("content", "")
    flags = (body.get("data") or {}).get("flags", 0)
    # One log line per answer, so the test can read one CALLBACK line at a time.
    # " | " is only the test's separator; Discord gets the real newlines.
    print("CALLBACK %s type=%s flags=%s %s" % (
        request.match_info.get("id"), body.get("type"), flags, content.replace("\n", " | ")),
        flush=True)
    def flat(text):
        return str(text or "").replace("\n", " / ")

    for embed in (body.get("data") or {}).get("embeds") or []:
        fields = embed.get("fields") or []
        print("EMBED %s title=%s color=%s thumb=%s fields=%s footer=%s" % (
            request.match_info.get("id"), flat(embed.get("title", "")), embed.get("color", ""),
            (embed.get("thumbnail") or {}).get("url", ""),
            " ; ".join("%s=%s%s" % (flat(f.get("name", "")), flat(f.get("value", "")),
                                    "[inline]" if f.get("inline") else "") for f in fields),
            flat((embed.get("footer") or {}).get("text", ""))), flush=True)
    return web.Response(status=204)


async def unexpected(request):
    """Any call the bot should never make, and any message call, lands here."""
    print("UNEXPECTED %s %s" % (request.method, request.path), flush=True)
    return web.Response(status=404)


async def main():
    app = web.Application()
    app.router.add_put("/applications/{app}/guilds/{guild}/commands", commands)
    app.router.add_post("/interactions/{id}/{token}/callback", callback)
    app.router.add_get("/users/@me", me)
    app.router.add_route("*", "/{path:.*}", unexpected)   # last: a message call must be loud
    runner = web.AppRunner(app)
    await runner.setup()
    await web.TCPSite(runner, "127.0.0.1", 8766).start()
    async with websockets.serve(gateway, "127.0.0.1", 8765):
        print("listening on 8765 (gateway) and 8766 (rest)", flush=True)
        await asyncio.Future()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
