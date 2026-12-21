#!/usr/bin/env python3
import asyncio
import json

from aiohttp import web
import websockets

APP = "962491557716566056"
BOT_APP = "999"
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
USE_GEAR = "579"
USE_SKILLS = "580"
USE_COMPARE = "581"
USE_BOARD_COMPACT = "582"
USE_PRIVACY_HIDE = "583"
USE_BOARD_HIDDEN = "584"
USE_PRIVACY_SHOW = "585"
USE_FORGET = "586"
USE_SESSION = "587"
USE_DIAGNOSE = "588"
USE_LFG_OPEN = "589"
USE_LFG_LIST = "590"
USE_LFG_CLOSE = "591"
USE_HELP_MENU = "592"
USE_PRIVACY_HIDE_SHEET = "594"
USE_BOARD_SHEET_HIDDEN = "595"
USE_PRIVACY_SHOW_SHEET = "596"
USE_FORGET_CONFIRM = "598"
USE_PRESENCE_OTHER = "599"
RESUME_URL = "ws://127.0.0.1:8765"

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

def use_component(interaction_id, custom_id, values=None):
    data = {"custom_id": custom_id}
    if values is not None:
        data["values"] = values
    return json.dumps({
        "op": 0, "t": "INTERACTION_CREATE", "s": 9,
        "d": {"id": interaction_id, "token": "tok", "type": 3, "channel_id": "1",
              "guild_id": GUILD, "data": data,
              "member": {"user": {"id": "2", "username": "tide", "global_name": "Tide"}}},
    })

def ready(guilds, session_id=None, resume_gateway_url=None):
    data = {"user": {"id": BOT_APP, "username": "testbot"},
            "application": {"id": BOT_APP},
            "guilds": [{"id": g} for g in guilds]}
    if session_id:
        data["session_id"] = session_id
    if resume_gateway_url:
        data["resume_gateway_url"] = resume_gateway_url
    return json.dumps({"op": 0, "t": "READY", "s": 1, "d": data})

def guild_create(guild_id, members, presences, name=SERVER_NAME):
    return json.dumps({"op": 0, "t": "GUILD_CREATE", "s": 2,
                       "d": {"id": guild_id, "name": name,
                             "members": members, "presences": presences}})

async def listen(websocket, seconds=None, session=0):
    end = None if seconds is None else asyncio.get_event_loop().time() + seconds
    told = False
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
                print("HEARTBEAT session %d seq=%s" % (session, frame.get("d")), flush=True)
            await websocket.send(json.dumps({"op": 11}))
        elif frame.get("op") == 3:
            activities = (frame.get("d") or {}).get("activities") or [{}]
            print("STATUS %s" % activities[0].get("name"), flush=True)

async def gateway(websocket):
    global connections
    connections += 1
    session = connections
    print("SESSION %d" % session, flush=True)
    interval = 400 if session <= 2 else 60000
    await websocket.send(json.dumps({"op": 10, "d": {"heartbeat_interval": interval}}))
    first = json.loads(await websocket.recv())
    if first.get("op") == 2:
        print("IDENTIFY intents=%d session=%d"
              % ((first.get("d") or {}).get("intents", 0), session), flush=True)
    elif first.get("op") == 6:
        resume = first.get("d") or {}
        print("RESUME conn=%d session_id=%s seq=%s token=%s"
              % (session, resume.get("session_id"), resume.get("seq"),
                 resume.get("token")), flush=True)
    else:
        print("FIRST OP %s session=%d" % (first.get("op"), session), flush=True)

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
        websocket.transport.abort()
        return

    if session == 2:
        reader = asyncio.create_task(listen(websocket, session=session))
    elif session == 3:
        await websocket.send(ready([], session_id="sess-3", resume_gateway_url=RESUME_URL))
        await asyncio.sleep(0.2)
        await websocket.send(json.dumps({"op": 0, "t": "TYPING_START", "s": 7, "d": {}}))
        await websocket.send(json.dumps({"op": 1, "d": None}))
        frame = {}
        try:
            frame = json.loads(await asyncio.wait_for(websocket.recv(), timeout=2))
        except (asyncio.TimeoutError, websockets.ConnectionClosed, json.JSONDecodeError):
            frame = {}
        if frame.get("op") == 1:
            print("OP1 HEARTBEAT d=%s" % frame.get("d"), flush=True)
            await websocket.send(json.dumps({"op": 11}))
        await asyncio.sleep(0.3)
        await websocket.send(json.dumps({"op": 7, "d": None}))
        await asyncio.sleep(0.5)
        return
    elif session == 4:
        await websocket.send(json.dumps({"op": 0, "t": "RESUMED", "s": 8, "d": {}}))
        await asyncio.sleep(0.3)
        await websocket.send(json.dumps({"op": 9, "d": True}))
        await asyncio.sleep(0.5)
        return
    elif session == 5:
        await websocket.send(json.dumps({"op": 0, "t": "RESUMED", "s": 9, "d": {}}))
        await asyncio.sleep(0.3)
        await websocket.send(json.dumps({"op": 9, "d": False}))
        await asyncio.sleep(0.5)
        return
    elif session >= 6:
        await websocket.send(ready([], session_id="sess-%d" % session,
                                   resume_gateway_url=RESUME_URL))
        await listen(websocket, session=session)
        return

    await websocket.send(ready([GUILD]))
    await websocket.send(guild_create(
        GUILD, [member("2", "Tide"), member("1", "Arno"), member("3", "Sam")],
        [presence("2", "Tide", [card("Greater Rift 87", "Barb · LVL 70 · Paragon 812 · HC",
                                     assets={"large_image": "game",
                                             "small_image": "diff_torment13"})]),
         presence("3", "Sam", [{"name": "Overwatch", "type": 0, "details": "In a match",
                                "application_id": "356875570916753438"}])]))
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
    await asyncio.sleep(4.5)
    await websocket.send(use(USE_PLAYER_V2, "player", [{"name": "member", "value": "2"}]))
    await asyncio.sleep(0.4)
    for interaction_id, name, options in (
            (USE_GEAR, "gear", [{"name": "member", "value": "2"}]),
            (USE_SKILLS, "skills", [{"name": "member", "value": "2"}]),
            (USE_COMPARE, "compare", [{"name": "member", "value": "2"},
                                        {"name": "other", "value": "1"}]),
            (USE_BOARD_COMPACT, "board", [{"name": "compact", "value": True}]),
            (USE_SESSION, "session", [{"name": "member", "value": "2"}]),
            (USE_DIAGNOSE, "diagnose", []),
            (USE_PRESENCE_OTHER, "presence", [{"name": "member", "value": "3"}]),
            (USE_LFG_OPEN, "lfg", [{"name": "action", "value": "open"},
                                    {"name": "class", "value": "Barbarian"},
                                    {"name": "mode", "value": "hardcore"},
                                    {"name": "tier", "value": 90},
                                    {"name": "note", "value": "Push"}]),
            (USE_LFG_LIST, "lfg", [{"name": "action", "value": "list"}]),
            (USE_LFG_CLOSE, "lfg", [{"name": "action", "value": "close"}]),
            (USE_HELP_MENU, "help", []),
            (USE_PRIVACY_HIDE_SHEET, "privacy", [{"name": "action", "value": "hide"},
                                                   {"name": "scope", "value": "sheet"}]),
            (USE_BOARD_SHEET_HIDDEN, "board", []),
            (USE_PRIVACY_SHOW_SHEET, "privacy", [{"name": "action", "value": "show"},
                                                   {"name": "scope", "value": "sheet"}]),
            (USE_PRIVACY_HIDE, "privacy", [{"name": "action", "value": "hide"}]),
            (USE_BOARD_HIDDEN, "board", []),
            (USE_PRIVACY_SHOW, "privacy", [{"name": "action", "value": "show"}]),
            (USE_FORGET, "forget-me", []),
            (USE_FORGET_CONFIRM, "forget-me", [{"name": "confirm", "value": True}])):
        await websocket.send(use(interaction_id, name, options))
        await asyncio.sleep(0.3)
    await websocket.send(use_component("593", "d3rpc:help:menu", ["ranks"]))
    await asyncio.sleep(0.3)
    await websocket.send(use_component("597", "d3rpc:help:list"))
    await asyncio.sleep(0.4)
    await websocket.send(json.dumps({"op": 0, "t": "GUILD_DELETE", "s": 10,
                                     "d": {"id": GUILD}}))
    await asyncio.sleep(0.4)
    await websocket.send(json.dumps({"op": 9, "d": False}))
    await asyncio.sleep(0.5)
    reader.cancel()
    try:
        await reader
    except asyncio.CancelledError:
        pass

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
    allowed = ((body.get("data") or {}).get("allowed_mentions") or {}).get("parse")
    print("CALLBACK %s type=%s flags=%s allowed=%s %s" % (
        request.match_info.get("id"), body.get("type"), flags, allowed,
        content.replace("\n", " | ")), flush=True)
    custom_ids = []
    for row in (body.get("data") or {}).get("components") or []:
        for comp in row.get("components") or []:
            custom_ids.append(str(comp.get("custom_id") or ""))
    if custom_ids:
        print("COMPONENTS %s %s" % (request.match_info.get("id"), ",".join(custom_ids)), flush=True)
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
    print("UNEXPECTED %s %s" % (request.method, request.path), flush=True)
    return web.Response(status=404)

async def main():
    app = web.Application()
    app.router.add_put("/applications/{app}/guilds/{guild}/commands", commands)
    app.router.add_post("/interactions/{id}/{token}/callback", callback)
    app.router.add_get("/users/@me", me)
    app.router.add_route("*", "/{path:.*}", unexpected)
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
