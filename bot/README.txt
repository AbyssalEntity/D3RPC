D3RPC BOARD: A /board COMMAND THAT SAYS WHO IS PLAYING
======================================================

CONTENTS
  What it does
  Where the code and the deploy zip live
  What the commands show, and who sees it
  When people leave
  Add it to a server and use it
  Commands
  Run it on this computer
  Check it without Discord
  What the log prints
  Why a card can be missing
  It posts nothing on its own
  Keepalive, in case a host stops idle bots
  On a bot host
  Deploy checklist
  License

What it does
  A member types /board in your server. The bot answers with the list:

    🎲 Diablo III — who is playing

    🎲 Arno — New Tristram · Act 1 · Necro · LVL 61
    🎲 Tide — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC

    2 playing

  It reads the card the mod already sends. The card needs no mod change; the
  sheet for /player is optional, and needs sheet_url and sheet_key (below).
  It never posts on its own and never edits a message, so Discord's edit limit
  cannot touch it and the channel stays quiet until someone asks.
  /board private:true sends the answer only to the person who asked.

Where the code and the deploy zip live
  The bot source is in the bot/ folder of the D3RPC repository. The deploy file
  d3rpc-board.zip is not part of D3RPC releases; build it locally with
  ./build.sh. The zip holds the same bytes while the bot code and build tools
  are unchanged, so upload it again only when the bot code or a class picture
  changes. The bot reads sheet version 1, version 2 and later versions with the
  version 2 layout, so a D3RPC mod update does not need a new bot.

What the commands show, and who sees it
  The full list is below, next to the host steps: twenty-one commands, and every
  one has a page in /help. /presence, /diagnose, /privacy and /forget-me are
  always quiet; the boards, /lfg and /help show in the channel unless
  private:true is added (except /help with no option, which is always private), and
  the other commands are quiet unless public:true is added. "Quiet" means only
  the member who asked sees it. /help with no option is a private select menu;
  pick a command to open its page, and use the Back to list button to return.

  The bot's own Discord status shows the count, for example "3 playing D3RPC",
  so a member sees it in the member list without asking anything. A member in
  two servers counts once. It changes only when the number changes, and not more
  than once every 10 seconds; "no one playing D3RPC" is set at once.

When people leave
  A member who leaves the server, or is removed, is dropped with their last card
  at that moment. A server the bot is removed from is dropped whole: nothing from
  it stays in live memory, and the commands are added again if the bot is invited
  back. A member who stops playing keeps a last card only until Discord sends
  their next presence, which is the same moment their profile loses the card.
  Saved rank records (one per member and mode) stay until the state file is
  cleared (see below), or until the member uses /privacy action: hide or
  /forget-me. Those two commands add the member to a small privacy file beside
  the state file. A hidden member is left out of /board, /online, /top, /ranks,
  /who, /player, /session, /gear, /skills, /compare, /lfg and the bot's count;
  their live cards are dropped, the count updates, and their fresh sheet, weekly
  session totals and saved rank records are deleted. Sheet posts from a hidden
  member are accepted but not kept, so a deleted sheet cannot come back.
  /privacy action: hide scope: sheet hides sheet data only: the Discord card and
  saved ranks stay visible, while /player, /gear, /skills, /compare, /session and
  /diagnose stop showing sheet data and new sheets are ignored. Use
  /privacy action: show scope: sheet to return, or scope: all for everything.
  /privacy action: status checks both states. /forget-me without confirm: true
  only warns and changes nothing; with confirm: true it deletes your fresh
  sheet, weekly session totals and saved ranks, then hides you. All of these
  answers are only to you.

  The offline case is covered too. After a reconnect the bot builds each server
  again from the member list Discord sends, so a member who left while the bot
  was down is not listed. A server that is not in the connect list any more is
  dropped whole, and its players leave /online and the count with it.

Add it to a server and use it
  Nothing to set up per server. On its first connection the bot puts the commands
  in every server it is in, and each new server gets them at the moment the bot
  joins.

  The invite link must carry the commands scope, or Discord does not let the bot
  add the command:

    scope: bot applications.commands
    permissions: View Channels, Send Messages

  In Discord's developer settings: OAuth2 -> URL Generator -> tick bot and
  applications.commands, then the two permissions, and open the address it shows.
  You need the Manage Server permission on the server to accept it.
  If the bot is already in a server, open the new link again: it repairs the
  scopes and changes nothing else.

  The bot needs two toggles in Discord's developer settings, under Bot ->
  Privileged Gateway Intents: Presence Intent and Server Members Intent. Both are
  free.

Commands
  /board            who is playing in this server (in the channel; private:true keeps it; compact:true is one short line per player)
  /online           who is playing in every server, no server names (same switch)
  /diagnose         check your card, sheet, privacy, build and endpoint status (always quiet)
  /who member:@x    one member's card (quiet; public:true shows it)
  /player member:@x that member's player information (quiet; public:true shows it)
  /session [member] current session counts and weekly totals (quiet; public:true shows it)
  /gear member:@x   one member's gear list from the sheet (quiet; public:true shows it)
  /skills member:@x one member's active skills and passives (quiet; public:true shows it)
  /compare member:@a other:@b  compare two members (quiet; public:true shows it)
  /privacy [action] [scope] hide, show or check privacy; scope all or sheet (always quiet)
  /forget-me [confirm] warn, or with confirm: true delete your sheet, session totals and ranks (always quiet)
  /me               your own card (always quiet)
  /top              current players, filtered and sorted (quiet; public:true shows it)
  /ranks mode:x     saved ranks across servers; class, season and sort paragon/rift (quiet; public:true shows it)
  /lfg [action]     list, open or close a looking-for-group request; class, mode, tier, note (in the channel; private:true keeps it)
  /ping             the build stamp, up time and Discord's answer time (quiet; public:true shows it)
  /invite           the link that adds the bot to another server (always quiet)
  /host [share]     show your online server session; share: on/off shows its name and join code to /lfg here (always quiet)
  /join code:x      get a one-time game code for a host's server (always quiet)
  /presence         what the bot and sheet endpoint see (always quiet)
  /help [command]   the list with a command menu (private), or one full page

  /top replaces the old separate filter commands. It takes `sort` (paragon,
  level, name, damage, toughness, playtime or rift), `class`, `mode` (hardcore
  or softcore), `paragon` (a minimum) and `rift: true` (in a Greater Rift now),
  in any combination. For example:
  `/top class: Necromancer mode: hardcore paragon: 800`. Sheet sorts read the
  newest fresh sheet; a member with no sheet sorts as 0.

  /ranks also takes `class`, `season` and `sort` (`paragon` or `rift`).

  "quiet" means only the member who asked sees the answer. The boards and /lfg
  show in the channel, because they are worth sharing; add private:true to keep
  one to yourself (except /help with no option, which is always private). Not
  one command posts a message on its own.

  Most commands read this server only. /online and /ranks also use every server
  the bot is in, and they never show a server name. No answer leaves the server
  it was asked in.

  The look: a list answer has one shape. The command's character and a bold
  title, a blank line, one marked line per member, and the count after a blank
  line when a count helps. A ranked answer keeps the character and uses numbers.
  Every number gets its own line, never one long line:

    🏆 Diablo III — by Paragon

    🏆 1. Tide — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC
    🏆 2. Arno — New Tristram · Act 1 · Necro · LVL 61

  A one-line answer keeps the character too. Each command has its own character,
  so the answer names itself before you read a word (🎲 the board, 🌐 every
  server, 🔍 /presence, 🩺 /diagnose, 🏆 top, 🏅 ranks, 🤝 /lfg, 👤 /who,
  📋 /player, ⏱️ /session, 🛡️ /gear, ✨ /skills, ⚖️ /compare, 🔒 /privacy,
  🧹 /forget-me, 🪪 /me, 📡 /ping, 🔗 /invite, 🖥️ /host, 🎟️ /join, 🧾 /help,
  📖 one help page). /help shows every character next to its command, so the
  list is easy to scan.

  The filters read line 2 of the card: the class (full or short name), LVL 70,
  Paragon 812, HC for hardcore. A card with an unusual second line is still on
  /board; it just does not match a filter.

  /player shows one member's player information: the where, the hero's line, and
  then the difficulty, the mission and the group or the progress bar when the mod
  fills them:

    📋 Diablo III — Tide

    📋 Where — Greater Rift 87
    📋 Hero — Barb · LVL 70 · Paragon 812 · HC
    📋 Difficulty — Torment XIII
    📋 Mission — The Fallen Star
    📋 Group — 2 of 4 players

    No gear and no stats yet: the mod has not sent a sheet. A Discord card has
    no room for them.

  In Discord, /player is an embed. It has a colour bar in the class colour
  (Barbarian red, Crusader gold, Demon Hunter violet, Monk amber, Witch Doctor
  green, Wizard blue, Necromancer teal), the class icon as the thumbnail, the
  card's lines as fields, and with a sheet from the mod the hero's name in the
  title, the four numbers and each gear item as inline fields, so the items sit
  in columns (three to a row on a wide window):

    [class icon]    📋 /player
    Diablo III — Tide (Kadala)
    Where: Greater Rift 87    Hero: Barb · LVL 70 · Paragon 812 · HC
    Damage: 4.27M            Toughness: 31.00M    Healing: 120.0k
    Main stat: 21.4k         Head: Mask of the Searing Sky
    Right Hand: The Furnace

  With a version 2 or newer sheet it also shows an Offence field (attack speed, crit
  chance, crit damage, cooldown reduction, area damage), a Defence field (life,
  armor, all resist), a Skills field (up to 6 active skills with runes and 4
  passives), quality marks on gear (`Head · Ancient`, `Right Hand · Primal`, or
  `Head · Legendary`), and a footer with played time, deaths, season, gold,
  blood shards and session counts. The deaths footer is shown only when a sheet
  carries `deaths`: the bot accepts the field, but the current mod does not send
  it yet (the game's accessible counters count PVP deaths only). The embed stays inside Discord's limits (25
  fields, 1024 characters per value, 6000 characters in the whole embed); the
  least useful extra sections are dropped first. The class, level, Paragon and
  hardcore flag in the sheet also fill the Hero line, colour and thumbnail when
  the card has no line of its own.

  The thumbnail is served by the bot itself at /class/<key>.png (barbarian,
  crusader, demon_hunter, monk, witch_doctor, wizard, necromancer), with a
  version tag ?v=<rev> on the URL. The bot makes <rev> at startup from a hash
  of the classes/*.png files, so a changed picture gets a new URL and Discord
  fetches the new file instead of its cached one.
  The bot learns its public address from the sheet POST (Host and
  X-Forwarded-Proto), or from public_url = https://<bot-host> in
  bot.txt, or from BOARD_PUBLIC_URL on the host. With no address it sends no
  thumbnail, and the rest of the card still shows. Without a sheet the card
  says so.
  The plain-text form is still in player_text for tests and as a fallback.

  Saved ranks across servers: /ranks
    /ranks mode:softcore (the default) and /ranks mode:hardcore show saved
    ranks from every server the bot is in, with no server names. The bot keeps
    one small record per Discord user id and mode: display name, class, level,
    Paragon, hardcore flag, last-seen time, and optional season, best Greater
    Rift tier and last Greater Rift tier. Rift tiers come from the card; season
    comes from the newest sheet. Best never falls; last follows the newest card
    with a tier. Add `class` to filter, `season` for one season, and `sort`
    (`paragon`, the default, or `rift`). It stores no hero name, gear, sheet
    stats, server name or key. A saved record updates whenever a valid card is
    seen in any server, and offline players stay on the saved board. If a member
    plays both hardcore and softcore, each board keeps its own last card.

    /session [member] shows the newest fresh sheet's session counts (monsters,
    elites, gold), currency, hero play time and hero details, plus the time the
    bot has watched this session. The bot adds positive count deltas to a small
    weekly total per member, starts a new session when counts drop, the hero
    changes or a sheet expires and returns, and resets the weekly total Monday
    00:00 UTC. Party names are never kept. A separate encrypted file at
    board_state.sessions.json sits beside the state file, with the same data key
    and at most 2000 records. /privacy action: hide and /forget-me delete it;
    scope: sheet stops new updates.

  Looking for group: /lfg
    /lfg action: open adds or replaces your request in this server for 30
    minutes (class, mode, Greater Rift target, short note). /lfg action: list
    (the default) shows open requests and hosts that shared their join code,
    with optional class, mode and minimum tier filters. /lfg action: close
    removes your request. Requests are kept in memory only and clear on a
    restart. A host adds `share: on` to /host to show the server name and join
    code in /lfg for the same server until the code or session ends; `share:
    off` stops it. The host address, fingerprint and passcode never show in
    /lfg; /join still gives the address and one-time game code only to the
    guest. The bot never posts on its own.

    The state is a small JSON file at board_state.json beside board.py by
    default. It is encrypted with ChaCha20-Poly1305, and the bot never writes
    plaintext state. Set state_file in bot.txt or BOARD_STATE_FILE on the host
    to use another path. The data key comes from BOARD_DATA_KEY (data_key in
    bot.txt), else the bot token. Keep that key stable: a different key makes
    the old file unreadable; the bot keeps it as .bad and starts with empty
    ranks. Old version 1 plaintext and encrypted state files still load, and
    the next load or save writes version 2 encrypted. It is written with an
    atomic replace when a record or its last-seen time changes, loads safely
    after a missing or broken file, and keeps at most 2000 records (the oldest
    last-seen records are dropped first). Delete the state file and restart the
    bot to clear all saved ranks. A host redeploy can also clear it if the host
    does not keep files between deploys.

    The privacy file beside it (board_state.privacy.json) has two encrypted
    lists: hidden and sheet_hidden. /diagnose reports your own card state,
    sheet age and version, privacy, build and which endpoints are configured,
    without keys, tokens or another member's data.

    /presence also shows this member's sheet status: item count and age, or
    "sheet: none". It never shows the sheet key.

  The sheet endpoint: how the gear reaches the bot
    A Discord card has no field for gear or stats, so the game posts them. The
    mod sends one short JSON for each player to the bot's own address:

      POST https://<bot-host>/sheet
      X-Sheet-Key: the key you set
      X-Sheet-Time: Unix time in seconds
      X-Sheet-Signature: HMAC-SHA256 hex of "<time>\n<exact body>"
      {"v":2,"user":"<discord id>","hero":"Kadala","damage":4270000,
       "toughness":31000000,"healing":120000,"mainstat":21400,
       "class":"Barbarian","level":70,"paragon":812,"hardcore":true,
       "season":34,"played_seconds":3661,"deaths":42,
       "currency":{"gold":123456789,"blood_shards":1200},
       "session":{"monsters":100,"elites":5,"gold":50000},
       "stats":{"attack_speed":1.8,"crit_chance":55.0,"crit_damage":480.0,
                "cooldown_reduction":35.0,"area_damage":80.0,"life":650000,
                "armor":9000,"all_resist":1200},
       "skills":{"active":[{"name":"Bone Spear","rune":"Blood Spear"}],
                 "passive":["Stand Alone"]},
       "items":[{"slot":"Head","name":"Mask of the Searing Sky",
                 "quality":9,"ancient":true,"primal":false}]}

    The bot accepts version 1, version 2 and later sheets. Version 1 is
    unchanged. Version 2 adds optional fields: class, level, paragon, hardcore,
    season, played time, deaths, currency, session counts, stats, skills, and
    quality/ancient/primal on items. A missing or wrong field is left out
    without breaking the card; unknown fields are dropped, every text is cut
    short and every number is bounded. Party names are not kept, because no
    answer shows them. The mod does not send deaths yet, so the bot shows that
    footer line only for a sheet that has it. A newer version is read with the
    version 2 fields: later sheets keep these names and meanings and add
    optional fields, which are ignored. One bot zip therefore works for future
    mod releases. An old mod with the new bot still works. With an old bot, a
    mod that sends version 2 is refused (HTTP 400), so update the bot before
    that mod.

    The bot keeps one sheet per Discord user id, and /player, /gear and /skills
    show it. A sheet is used for 5 minutes after it arrives, so a closed game
    stops showing gear. The mod also sends a signed clear request when you go to
    the menus, change hero or lose Discord, so the old sheet is dropped at once.
    With no BOARD_SHEET_KEY set, the endpoint refuses every POST: the address
    is public, and a sheet with no key would take any fake. The mod signs each
    post with X-Sheet-Time and X-Sheet-Signature (lowercase hex HMAC-SHA256 with
    the key over "<time>\n<exact body>"). The bot accepts the old key-only
    request when neither header is present and requires a valid signature, within
    300 seconds, when either header is present. A body over 16 KB is refused.
    BOARD_SHEET_KEYS takes a comma-separated list of keys so a key can be rotated
    without downtime; BOARD_SHEET_RATE (default 60 a minute) limits posts per IP
    and BOARD_SHEET_USER_RATE (default 30 a minute) limits posts per user id.
    Every answer sets allowed_mentions to an empty list, so no name can ping a
    member or a role. Nothing in this path writes to Discord: the endpoint
    answers the mod, and that is all.
    The mod makes this JSON with src/host/sheet_json.h, and sends it from
    src/host/sheet_post.h when both sheet_url and sheet_key are set in the
    game's mods.txt. sheet_url is this bot's web address with /sheet at the
    end, and it must use https:// (http:// only for localhost or 127.0.0.1);
    sheet_key is the same long word as BOARD_SHEET_KEY on the host. With either
    line empty, the game builds no sheet and sends nothing. It also needs
    discord = 1 and the Discord program running: the user id comes from Discord.
    Linux loads the system TLS library at run time; Windows uses the system HTTP
    library. Both have their own test.
    /who and /me say when a member is here but not playing, which is the first
    thing to check when a card does not show.

  Host join codes: /host and /join
    Host join codes use Host online server and Join with bot code in the game
    menu. The game registers its online server with the bot when host_url and
    host_key are set in mods.txt. host_key is the same long word as
    BOARD_HOST_KEY on the bot; it is not sheet_key. The bot keeps host sessions
    and codes in memory only, never in board_state.json; each session is sealed
    there. A session ends after 120 seconds without a heartbeat (host_session in
    bot.txt or BOARD_HOST_SESSION on the host; the minimum is 90 seconds). A host join code lasts 300
    seconds. A guest game code lasts 120 seconds and works once. The game sends
    owner = SHA-256 of "d3rpc-owner-v1:<discord user id>" instead of the raw
    user id, and sends no router or UPnP text. The bot also accepts the old
    numeric user field and maps it to the same owner tag.

    The game signs each host request with X-Host-Key, X-Host-Time and
    X-Host-Signature (lowercase hex HMAC-SHA256 with host_key over
    "<time>\n<exact body>"). The bot rejects a clock skew over 300 seconds. It
    never accepts X-Sheet-Key or sheet_key on a host route, and never accepts
    host_key on /sheet. The routes are:

      POST /host/start      register a server; reply has session, code and code_expires
      POST /host/heartbeat  keep a session alive; unknown or wrong owner gives 404
      POST /host/stop       stop a session; safe to repeat
      POST /host/join       guest redeem with a game code; no host key

    /join code:<host code> answers only to the person who asked. It creates a
    one-time game code bound to that Discord user and shows the server name,
    fingerprint and game code. It never shows the passcode in Discord and never
    posts in a channel or sends a DM. With host_invites = 0, the server sends
    no passcode and guest join is refused. With host_passcode left out (mod
    default) or BOARD_HOST_PASSCODE off (bot default), the bot stores no
    passcode and leaves it out of the /host/join reply; the guest game then asks
    for the passcode. Set both host_passcode = 1 and BOARD_HOST_PASSCODE = 1 to
    send and return it. The bot logs host sessions by id and action only; it
    never logs names, owner tags, raw user ids, passcodes, host_key, sheet_key
    or tokens.

Run it on this computer
  1  Applications -> your app -> Bot -> Reset Token -> Copy. Keep it private.
  2  Fill bot.txt next to this file:
        token = the token from step 1
        app = 962491557716566056
  3  python3 board.py

  It prints the build stamp first, one line per server, then waits:

    board: build <12 hex characters>
    board: connected as <name>
    board: 21 commands are ready in server <server id>

  Type /board in that server. Discord shows the command at once.
  The bot needs the Python module aiohttp.

Check it without Discord
  These tests need the Python modules aiohttp and websockets; the bot itself
  needs only aiohttp.
  python3 board_test.py        the text and the answer shape, no token needed
  ./bot_wire_test.sh           the whole way through a stand-in Discord
  ./build.sh                   runs both tests, checks the zip files, and rebuilds
                               d3rpc-board.zip with the build stamp and SHA-256
  python3 ../tests/bot_contract_test.py
                               checks the bot against the mod's exact sheet JSON

What the log prints
  At startup it prints the build stamp: a short SHA-256 of the board.py in the
  zip. The host log then shows which code is live:

    board: build <12 hex characters>

  One line for the first presence of each member who has an activity:

    board: first presence in server 854388388370710549: online · 1 activity · card found

  That line is a summary: a presence arrived, it has this many activities, and
  whether one of them is the mod's card. For the fields themselves, run
  /presence: it shows the two lines of a found card, or every activity it kept
  when there is no card. If a member is playing and the line is missing, the bot
  never got their presence. If the line says "no card", look at the app id and
  the pictures: the mod's app id is 962491557716566056, and its pictures are
  'game' or 'act1' to 'act5' as the large one, 'diff_...' as the small one, or the
  asset id of an image added to the application, which is a long number.

Why a card can be missing
  Seen on a real account on 13 December 2026: the card showed on the player's own
  profile and to their friends, and the bot saw only 'Custom Status'. Discord
  hides an activity from everyone who is not a friend when the account does not
  share it with that server. The fix is on the player's side:
    User Settings -> Activity Sharing -> "Share my activity" ON, and
    "Friends & All Servers" as the default sharing.
  In a server with more than 200 members the default is smaller than that, and
  Discord turns sharing off there by itself. The server's own menu has the same
  switch: right-click the server -> Privacy Settings -> Activity Status.
  Bot permissions cannot change this: View Channels, Send Messages and the two
  intents decide what the bot may read, not what Discord shares.

  What the bot can and cannot see
    It sees the card of each member who runs the mod, in a server it is in:
    the two lines, the two hover texts and the bar. Nothing else. It keeps the
    live cards in memory only, and only the fields an answer shows: for each
    member, the name, the status, those parts of the card and the size of the
    bar. `/ranks` also saves the small card record described above; nothing from
    the sheet is saved in that record.
    A Discord card does not carry: the hero's name, the gear, the stats, the
    damage, the season. Discord has no field for them. They come from the sheet
    the mod posts to the endpoint; without that sheet, /player shows the card and
    says why the rest is missing.
  A member who is invisible, or who plays with the card off, is not listed.
  A member must know this before joining. Put one line about it in the server.

It posts nothing on its own
  The bot never starts a message. Every automatic step it takes goes to the host
  log and to its own profile, never to a channel. Three Discord calls exist, and
  none of them starts a post:
    1  the command list, once per server: it fills every command in the menu
       (for example /board, /online, /presence, /ranks and /help). This is not
       a post.
    2  the answer to a command, when someone uses one. /presence is only for the
       person who asked. The other answers are in the channel, because Discord
       shows a command response there.
    3  one read of the bot's own profile, in the keepalive below.
  Its own status, "N playing D3RPC", is part of its profile. It is not a post,
  and no member gets a notice. A member sees it in the member list.

Keepalive, in case a host stops idle bots
  Every 10 minutes the bot writes one line to the log and reads its own profile
  with one small request:

    board: keepalive, up 3h 12m, 1 playing in 1 server(s)

  The line gives the time the bot has been up, so a long run can be checked from
  the log alone. The request is one in 10 minutes; Discord allows 50 a second.
  Change the time in bot.txt with `keepalive = 300`, or on the host with the
  environment variable BOARD_KEEPALIVE. A value below one minute is for a test
  only, and the bot says so in the log.

  The bot was never idle on the network: the connection to Discord sends a
  heartbeat about every 41 seconds. A closed connection cancels its heartbeat
  at once, so a reconnect starts with a clean log and no task error. A host
  that stops a program for an empty log is the case this covers. It cannot
  prove the rule of a host. Only a long run on the host can.

On a bot host
  A bot host runs the program, so this computer can stay off.
  1  Run ./build.sh to make d3rpc-board.zip, then upload it. Do not put
     bot.txt in the zip: it holds the token. The zip holds bot.py, board.py,
     requirements.txt, LICENSE, NOTICE.txt and classes/ (7 png files).
  2  Set the bot token as DISCORD_TOKEN. BOARD_KEEPALIVE is optional, in seconds.
  3  For the sheet endpoint, turn on the host's web address and set
     BOARD_SHEET_KEY to a long word of your own. The endpoint refuses every POST
     until that key is set. The host gives the port as PORT. For the class
     thumbnails the bot uses the address of the sheet POST; if the host does not
     forward its host, set BOARD_PUBLIC_URL to https://<bot-host> (or public_url
     in bot.txt). Saved ranks use board_state.json beside board.py; set
     BOARD_STATE_FILE if the host needs another path that lasts across deploys.
     The privacy opt-outs are kept in board_state.privacy.json beside it (the
     state file name with .privacy before .json). Set BOARD_SHEET_KEYS to rotate
     keys, and optionally BOARD_SHEET_RATE and BOARD_SHEET_USER_RATE for the post
     limits. A hidden member's sheet POST returns 200 but is not stored; a clear
     request is still accepted. For host join codes set BOARD_HOST_KEY to a
     different long word from BOARD_SHEET_KEY; optionally set BOARD_HOST_SESSION
     (default 120 seconds, minimum 90), BOARD_HOST_INVITES (0 refuses guest joins) and
     BOARD_HOST_PASSCODE = 1 (default off: keep the passcode off the bot).
     BOARD_DATA_KEY sets the encryption key for saved ranks and privacy files;
     without it the bot uses the token. Saved files are always encrypted, and
     old plaintext files become encrypted on load or save.

  4  Start command: python bot.py (leave it empty if the host uses that default).
  The bot answers when asked, keeps its status, and reads its profile once in
  10 minutes. It sends no message, so a small plan is enough. A redeploy is safe:
  there is no message or channel post to keep. The saved ranks file and privacy
  file can be reset if the host does not keep files; that clears /ranks history
  and privacy opt-outs too.

Deploy checklist
  Upload a new zip only when the bot code changes. Build it locally, then check
  in this order. The zip is about 0.5 MB; check the host upload limit if a
  future picture is larger.

  Before the upload
    1  ./build.sh                 runs both tests and rebuilds d3rpc-board.zip.
       It passes only when the tests pass, the seven class pictures are there,
       and the zip holds exactly bot.py, board.py, requirements.txt, LICENSE,
       NOTICE.txt and 7 classes/*.png files. The zip copies of bot.py and board.py
       have comments and blank lines removed; the source files keep them. It prints
       the build stamp and the zip SHA-256.
    2  d3rpc-board.zip never holds bot.txt, tests or extra files.

  Upload
    3  Upload the zip to your bot host. Start command: empty
       (the default is python bot.py). Paste the token when asked.

  The first minutes in the log
    4  board: build <12 hex characters>   (must match the build stamp)
   4b  board: connected as <name>
    5  board: 21 commands are ready in server <server id>   (one line per server)
    6  board: keepalive, up 10m 0s, N playing in M server(s)   (after 10 minutes)
   6b  board: sheet endpoint on 0.0.0.0:<port>   (only with the web address on;
       it must not end "no sheet_key: every POST is refused")
   6c  board: the first sheet: N items   (once per player)
   6d  On each player's computer, when the web address is on: in mods.txt, set
       sheet_url to https://<bot-host>/sheet and sheet_key to the same
       word as BOARD_SHEET_KEY. The game log must say
       "sheet: posted the sheet (HTTP 200)" after a hero is loaded, and
       "sheet: cleared the sheet (HTTP 200)" when you return to the menus.
    A wrong token shows "the connection closed (code 4004)" and a wait of 15
    seconds. A server that refuses the commands shows "cannot add the commands".
    No line at all: the host is not running the program. Check the upload, the
    start command (empty), and the host's own start log.

  In Discord, in this order
    7  /help                  must list 21 commands with a command menu
    8  /presence              must show "✔ card" and the real line 2 of a player;
       write that line down. With a sheet it also shows "sheet: N items · ... old"
    9  /who member:@that      must show that player's card
   9b  /player member:@that   the embed card: class colour, class thumbnail,
       gear in inline columns. Without a posted sheet it says so; with one it
       must show the hero's name in the title, the four numbers and the gear;
       with a version 2 or newer sheet also Offence, Defence, Skills, gear marks and the
       progress footer
   9c  /ranks                 mode:softcore and mode:hardcore must show saved
       cross-server ranks; a member in another server stays after they leave
   10  /top                   the numbered list; try class, mode, paragon,
       rift:true and sort; public:true shows it in the channel
   10b /gear, /skills, /compare  gear, skills and a two-member comparison
   10c /privacy action:status  card and sheet states; try hide/show and scope: sheet
   10d /forget-me             warns; confirm: true deletes your sheet, session totals and ranks, then hides you
   10e /session member:@that  current session counts, currency, play time and weekly total
   10f /diagnose              build, card, sheet, privacy and endpoint states, only to you
   10g /lfg                   action: open/list/close; /host share: on and off
   11  /ping                  build stamp, up time, and Discord's answer time
   12  /me                    your own card, only to you
   13  /board                 the list; private:true keeps it to you
   13b /host                  with a live server session: name, address, fingerprint and join code
   13c /join code:<code>      private reply with server name, fingerprint and one-time game code; no passcode

  If something is wrong
   14  A filter misses a player: run /presence and read the card line under
       "✔ card". That exact text is what the filter reads. If it says "no card",
       send the activity lines under the name instead, and the card test can be
       widened.
   15  The count stays 0 while /presence shows a card: the app id and the picture
       keys are the test. The mod's app id is 962491557716566056.
   16  To remove a command: delete its entry in HELP and its branch in dispatch,
       both in board.py. NAMES, MENU, HELP_O and COMMANDS are built from HELP, so
       they need no edit. Run the two tests and rebuild the zip. The servers keep
       the old menu until the next deploy.

License
  The bot code is GPL-3.0-or-later, like the D3RPC mod. See LICENSE and
  NOTICE.txt next to this file for the full terms. The seven class pictures are
  official Diablo III class icons and are not covered by the GPL; do not sell
  them. The deploy zip holds LICENSE and NOTICE.txt with the source; keep both
  files with any copy of the bot you share.
