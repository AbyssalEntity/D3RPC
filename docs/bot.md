D3RPC BOARD: A /board COMMAND THAT SAYS WHO IS PLAYING
======================================================

CONTENTS
  What it does
  Where the code and deploy zip live
  Command answers and who sees them
  When people leave
  Add it to a server
  Commands
  Run it on this computer
  Check it without Discord
  What the log prints
  Why a card can be missing
  Posts and keepalive
  On a bot host
  Deploy checklist
  License

What it does
  A member types /board in your server. The bot answers with the list:

    🎲 Diablo III — who is playing

    🎲 Arno — New Tristram · Act 1 · Necro · LVL 61
    🎲 Tide — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC

    2 playing

  It reads the card the mod already sends. The sheet for /player is optional
  and needs sheet_url and sheet_key (below). The bot never posts on its own and
  never edits a message. /board private:true answers only the person who asked.

Where the code and deploy zip live
  The source is in bot/ in the D3RPC repository. The deploy file
  d3rpc-board.zip is not part of D3RPC releases; build it with ./build.sh.
  Upload it again only when the bot code or a class picture changes. The bot
  reads sheet v1, v2 and later 2-compatible sheets, so a mod update needs no
  new bot.

Command answers and who sees them
  There are twenty-one commands, and each has a page in /help. /presence,
  /diagnose, /privacy, /forget-me, /me, /invite, /host and /join are always
  quiet. /board, /online, /lfg and /help show in the channel unless private:true
  is added, except /help with no option (always private). Other commands are
  quiet unless public:true is added. "Quiet" means only the member who asked
  sees the answer. /help with no option opens a private menu; pick a command for
  its page, and use Back to list to return.

  The bot's status shows the count, for example "3 playing D3RPC", so members
  see it without asking. A member in two servers counts once. It changes only
  when the number changes, at most once every 10 seconds; "no one playing
  D3RPC" is set at once.

When people leave
  A member who leaves or is removed is dropped at once. A server the bot is
  removed from is dropped whole. Saved rank records stay until the state file
  is cleared, /privacy action: hide, or /forget-me. A hidden member is left out
  of /board, /online, /top, /ranks, /who, /player, /session, /gear, /skills,
  /compare, /lfg and the count; their live cards are dropped, and their fresh
  sheet, weekly session totals and saved ranks are deleted. Sheet posts from a
  hidden member are accepted but not kept.

  /privacy action: hide scope: sheet hides sheet data only: your card and saved
  ranks stay visible, while /player, /gear, /skills, /compare, /session and
  /diagnose hide sheet data and new sheet posts are ignored. Use action: show
  scope: sheet to return, or scope: all for everything. /privacy action: status
  checks both states. /forget-me warns; with confirm: true it deletes your
  fresh sheet, weekly totals and ranks, closes your /lfg request and host
  share, then hides you. These answers are only to you. When the hidden or
  sheet-hidden list already holds 2000 members, /privacy hide refuses with a
  clear reply and changes nothing. After a reconnect the bot rebuilds each
  server from Discord's member list; a server missing from the connect list is
  dropped whole.

Add it to a server
  Nothing to set up per server. On first connection the bot adds its commands
  to every server it is in; each new server gets them when the bot joins.

  The invite link needs the bot and applications.commands scopes, with View
  Channels and Send Messages permissions. In the Discord developer portal:
  OAuth2 -> URL Generator -> tick bot and applications.commands, tick those
  permissions, and open the address. You need Manage Server to accept it. If
  the bot is already in the server, open the link again to repair the scopes.

  Turn on Presence Intent and Server Members Intent under Bot -> Privileged
  Gateway Intents. Both are free.

Commands
  /board            who is playing in this server (private:true keeps it; compact:true is one line per player)
  /online           who is playing in every server, no server names (private:true; compact:true)
  /diagnose         check your card, sheet, privacy, build and endpoint status
  /who member:@x    one member's card
  /player member:@x that member's player information
  /session [member] current session counts and weekly totals
  /gear member:@x   one member's gear list from the sheet
  /skills member:@x one member's active skills and passives
  /compare member:@a other:@b  compare two members
  /privacy [action] [scope] hide, show or check privacy; scope all or sheet
  /forget-me [confirm] warn, or with confirm: true delete your sheet, session totals and ranks
  /me               your own card
  /top              current players, filtered and sorted
  /ranks mode:x     saved ranks across servers; class, season and sort paragon/rift
  /lfg [action]     list, open or close a group request; class, mode, tier, note (private:true keeps it)
  /ping             build stamp, up time and Discord's answer time
  /invite           the link that adds the bot to another server
  /host [share]     show your online server; share: on/off shows name and join code in /lfg here
  /join code:x      get a one-time game code for a host's server
  /presence [member] your card and sheet status, or one member's summary
  /help [command]   the list with a command menu (private), or one full page

  /top takes sort (paragon, level, name, damage, toughness, playtime or rift),
  class, mode (hardcore or softcore), paragon (a minimum) and rift: true, in
  any combination, for example `/top class: Necromancer mode: hardcore
  paragon: 800`. Sheet sorts read the newest fresh sheet; a member with no
  sheet sorts as 0. /ranks also takes class, season and sort (paragon or rift).

  Most commands read this server only. /online and /ranks use every server the
  bot is in and never show server names. No answer leaves the server it was
  asked in.

  A list answer has the command's character and bold title, a blank line, one
  marked line per member, and a count after a blank line when it helps. A
  ranked answer uses numbers, and each number is on its own line:

    🏆 Diablo III — by Paragon

    🏆 1. Tide — Greater Rift 87 · Barb · LVL 70 · Paragon 812 · HC
    🏆 2. Arno — New Tristram · Act 1 · Necro · LVL 61

  When a long list is cut by Discord's 2000-character limit, the note under
  it says "showing N of M". A one-line answer keeps its command's character,
  so each answer names itself
  before you read a word. /help shows every character next to its command.
  Filters read line 2 of the card: class (full or short name), LVL 70,
  Paragon 812, HC for hardcore. An unusual second line stays on /board but does
  not match a filter.

  /player shows the where, hero line, difficulty, mission and group or
  progress when present. In Discord it is an embed in the class colour with
  the class icon as thumbnail and the card lines as fields. With a sheet it
  adds the hero name in the title, the four numbers and inline gear fields (up
  to three to a row on a wide window). A version 2 sheet also adds Offence,
  Defence and Skills fields, gear marks (`Head · Ancient`, `Right Hand · Primal`,
  `Head · Legendary`), and a footer with played time, season, gold, blood
  shards and session counts. The deaths footer shows only when a sheet carries
  deaths; the current mod does not send it (its counters count PVP deaths only).
  The embed stays inside Discord's limits (25 fields, 1024 characters per
  value, 6000 in the whole embed); the least useful extras are dropped first.
  Sheet class, level, Paragon and hardcore fill the Hero line, colour and
  thumbnail when the card has no line of its own. Without a sheet the card says
  no gear and no stats yet.

  The bot serves class thumbnails at /class/<key>.png (barbarian, crusader,
  demon_hunter, monk, witch_doctor, wizard, necromancer) with ?v=<rev>, made at
  startup from a hash of classes/*.png so changed pictures get a new URL. It
  takes its public address from the first sheet POST (Host, plus
  X-Forwarded-Host and X-Forwarded-Proto only from a trusted proxy), or from
  public_url in bot.txt or BOARD_PUBLIC_URL. An explicit address stays fixed,
  and a public address must use https. With no address it sends no thumbnail.
  The plain-text form stays in player_text for tests and fallback.

Saved ranks, sessions and state
  /ranks mode:softcore (default) and mode:hardcore show saved ranks from every
  server, with no server names. One record per user id and mode holds display
  name, class, level, Paragon, hardcore flag, last-seen time, and optional
  season, best and last Greater Rift tier (best never falls; last follows the
  newest card or sheet tier). Rift tiers come from the card and from optional
  sheet v2 rift_tier, so saved ranks still update when the card is hidden. A
  fresh sheet can also create a record when no card facts exist, if the bot
  knows that member's server display name; season comes from the newest sheet.
  Rows show how long ago each member was last seen. With no live card, /who,
  /player and /compare fall back to the saved rank record and last-seen age,
  while hidden members stay private. It stores no hero name, gear, sheet stats,
  server name or key. Offline players stay on the board; hardcore and softcore
  keep separate cards.

  /session [member] shows the newest fresh sheet's session counts (monsters,
  elites, gold), currency, hero play time and details, plus how long the bot
  has watched. Positive deltas add to a weekly total per member; a new session starts when
  counts drop, the hero changes, or a sheet expires and returns; totals reset
  Monday 00:00 UTC. Party names are never kept. Totals sit in an encrypted file
  beside the state file (same data key, at most 2000 records): state name
  without extension plus `.sessions` plus the same extension, default
  board_state.sessions.json. /privacy action: hide and /forget-me delete it;
  scope: sheet stops updates.

  State is board_state.json beside board.py by default, encrypted with
  ChaCha20-Poly1305; the bot never writes plaintext state. Set state_file in
  bot.txt or BOARD_STATE_FILE to move it. The data key is BOARD_DATA_KEY
  (data_key in bot.txt), else the token; keep it stable. Set BOARD_DATA_KEY
  before the first save: changing the key later makes saved files unreadable
  and resets saved ranks and privacy opt-outs. A wrong key or broken file is
  kept as .bad and the bot starts empty. Old v1 plaintext and encrypted files
  load and are next written as v2 encrypted; writes use an atomic replace and
  keep at most 2000 records (oldest last-seen dropped first). Delete the state
  file and restart to clear ranks; a redeploy can also clear it if the host
  keeps no files. Privacy choices sit in the matching `.privacy` file (same
  naming rule; default board_state.privacy.json) with encrypted hidden and
  sheet_hidden lists. Repeated save failures log one line per file a minute.

  /lfg action: open adds or replaces your request in this server for 30
  minutes (class, mode, Greater Rift target, short note). When class or mode is
  omitted, the bot fills it from your live D3RPC card. action: list (default)
  shows open requests and shared hosts with optional class, mode and minimum
  tier filters; a member with a live card is marked "in game now", and shared
  host lines include a `/join code: <code>` hint. action: close removes it.
  Requests stay in memory and clear on restart. A host adds share: on to /host
  to show the server name and join code in /lfg until the code or session ends;
  share: off stops it. The host address, fingerprint and passcode never show in
  /lfg; /join gives the address and game code only to the guest. The bot never
  posts on its own.

  /presence shows your card and sheet status (item count and age, or
  "sheet: none") and never the sheet key. Add member:@name for another member's
  card and sheet summary without their other activity details. /diagnose
  reports your own card state, sheet age and version, privacy, build and
  configured endpoints, without keys, tokens or another member's data.

The sheet endpoint: how gear reaches the bot
  A Discord card has no field for gear or stats, so the game posts them:

    POST https://<bot-host>/sheet
    X-Sheet-Key: the key you set
    X-Sheet-Time: Unix time in seconds
    X-Sheet-Signature: HMAC-SHA256 hex of "<time>\n<exact body>"
    {"v":2,"user":"<discord id>","hero":"Kadala","damage":4270000,
     "class":"Barbarian","level":70,"paragon":812,"hardcore":true,
     "items":[{"slot":"Head","name":"Mask of the Searing Sky",
               "quality":9,"ancient":true,"primal":false}]}

  The bot accepts v1, v2 and later 2-compatible sheets, ignoring unknown
  optional fields; see docs/technical.md for the full v1/v2 field list and
  signing format. Missing or wrong fields are left out; text is cut short and
  numbers are bounded. Version 2 sheets may also carry optional rift_tier (0 to
  150) and rift_progress (0 to 100), used for saved ranks and the progress line
  when the card is hidden. Party names are not sent; an older mod's party field
  is ignored.
  An old mod works with the new bot; an old bot refuses v2 (HTTP 400), so update
  the bot first.

  The bot keeps one sheet per Discord user id for five minutes; /player, /gear
  and /skills show it, and a signed clear request drops it at once. With no
  BOARD_SHEET_KEY set, the endpoint refuses every POST. Signatures are valid
  within 300 seconds; the old key-only request is accepted only when neither
  signature header is present. Bodies over 16 KB are refused. BOARD_SHEET_KEYS
  rotates keys; BOARD_SHEET_RATE (default 60/min per IP) and
  BOARD_SHEET_USER_RATE (30/min per user id) limit posts. Behind a reverse
  proxy, set BOARD_TRUST_PROXY (1 for a loopback proxy, or a comma list of
  proxy IPs/CIDRs) so per-IP limits use the forwarded client address, read
  from right to left across trusted proxies. Answers set allowed_mentions to
  an empty list, so no name can ping a member or role.
  sheet_url ends in /sheet, must use https:// (http:// only for localhost or
  127.0.0.1), and sheet_key equals BOARD_SHEET_KEY. With either sheet line
  empty, the mod builds and sends nothing; it also needs discord = 1 and
  Discord running for the user id.

Host join codes: /host and /join
  The bot includes the /host and /join commands and the host routes, but
  NSD3Recomp v0.4.74 has no Host online server or Join with bot code menu and
  no host-session call sites. A game on that release cannot start a host
  session, so host_url, host_key, host_invites and host_passcode have no
  effect until a game build wires those menus. The rules below apply when a
  game build has those hooks: host_key matches BOARD_HOST_KEY and differs from
  sheet_key. Sessions and codes stay in memory only, never in board_state.json;
  each session is sealed with ChaCha20-Poly1305 under host_key. A session ends
  after 120 seconds without a heartbeat (host_session in bot.txt or
  BOARD_HOST_SESSION on the host; minimum 90). A host join code lasts 300
  seconds; a guest game code lasts 120 seconds and works once. Host join
  replies include Cache-Control: no-store. See docs/technical.md for owner
  tags, signing and routes.

  /join code:<host code> is private to the person who asked. It shows the
  server name, fingerprint and one-time game code, never the passcode, and
  never posts in a channel or sends a DM. With host_invites = 0, the server
  sends no passcode and guest join is refused. The passcode is off by default:
  set both host_passcode = 1 and BOARD_HOST_PASSCODE = 1 to send and return it;
  otherwise the bot stores none, omits it from /host/join, and the guest game
  asks for it. The current game cannot open the Join with bot code menu yet;
  /join says so in its reply. The bot logs host sessions by id and action only,
  never names, owner tags, raw ids, passcodes, keys or tokens.

Run it on this computer
  1  Applications -> your app -> Bot -> Reset Token -> Copy. Keep it private.
  2  Fill bot.txt next to this file:
        token = the token from step 1
        app = 962491557716566056
  3  python3 board.py

  It prints the build stamp, one line per server, then waits:

    board: build <12 hex characters>
    board: connected as <name>
    board: 21 commands are ready in server <server id>

  Type /board in that server; Discord shows the command at once. The bot needs
  the Python module aiohttp.

Check it without Discord
  These tests need the modules aiohttp and websockets; the bot itself needs
  only aiohttp.

    python3 board_test.py        text and answer shape, no token needed
    ./bot_wire_test.sh           the whole way through a stand-in Discord
    ./build.sh                   runs both tests, checks zip files, rebuilds
                                 d3rpc-board.zip with build stamp and SHA-256
    python3 ../tests/bot_contract_test.py
                                 checks the bot against the mod's sheet JSON

What the log prints
  At startup it prints the build stamp, a short SHA-256 of board.py in the zip.
  The host log shows which build is live:

    board: build <12 hex characters>

  Without BOARD_DATA_KEY, startup also logs a warning that saved files use the
  Discord token as their key. Set BOARD_DATA_KEY before the first save;
  changing the key later makes saved files unreadable and resets saved ranks
  and privacy opt-outs.

  One line appears for each member's first presence with an activity:

    board: first presence in server 854388388370710549: online · 1 activity · card found

  That line says a presence arrived, how many activities it has, and whether
  one is the mod's card. For the fields, run /presence: for yourself it shows
  the two card lines, or every activity kept when there is no card. For another
  member it shows only the card and sheet summary. If a playing member's
  line is missing, the bot never got their presence. If it says "no card",
  check the app id and pictures: the mod uses app id 962491557716566056 and
  picture keys game, act1..act5, diff_* or an uploaded asset id. If a card does
  not show, /who and /me say whether the member is here but not playing.

Why a card can be missing
  Discord hides an activity from non-friends when the account does not share
  it with that server. The player fixes it in User Settings -> Activity
  Sharing: turn on "Share my activity" and pick "Friends & All Servers". In a
  server with more than 200 members the default is smaller, and Discord turns
  sharing off there by itself. The server menu has the same switch: right-click
  the server -> Privacy Settings -> Activity Status. Bot permissions cannot
  change this: View Channels, Send Messages and the two intents decide what
  the bot may read, not what Discord shares.

  The bot sees the card of each member who runs the mod in a server it is in:
  the two lines, the two hover texts and the bar. It keeps live cards in memory
  only and only the fields an answer shows. /ranks also saves the small card
  record above, with nothing from the sheet. A card does not carry the hero's
  name, gear, stats, damage or season; those come from the sheet. A member who
  is invisible or plays with the card off is not listed. Tell members about
  this before they join.

Posts and keepalive
  The bot never starts a message. Its automatic steps go to the host log and
  its own profile, never to a channel. Its three Discord calls are the command
  list once per server, the answer when someone uses a command, and one read
  of its own profile every 10 minutes. Its status ("N playing D3RPC") is part
  of its profile, not a post.

  Every 10 minutes it logs one line and reads its own profile:

    board: keepalive, up 3h 12m, 1 playing in 1 server(s)

  Set keepalive = 300 in bot.txt or BOARD_KEEPALIVE on the host. A value below
  one minute is for tests only and the bot logs that. Discord's gateway
  heartbeat continues about every 41 seconds; a closed connection cancels it
  at once. Discord can ask for an immediate heartbeat (OP 1), a reconnect
  (OP 7) or an invalid session (OP 9). The bot answers OP 1 with the last
  sequence number (null before the first event). After OP 7, or after OP 9
  when Discord says the session can resume, it reconnects to the resume
  address, sends RESUME (OP 6) with the session id and last sequence number,
  and keeps its member state. OP 7 and OP 9 reconnects wait at most one second.
  After OP 9 with no resume, it starts a new session with IDENTIFY. After a
  lost connection, it waits the reconnect setting, then starts a new session.
  Fatal gateway close codes 4004, 4010, 4011, 4012, 4013 and 4014 log a clear
  hint (for example a bad token) and stop retrying. SIGTERM or SIGINT closes
  the websocket, cancels the background tasks and logs "board: shutting down".

On a bot host
  A bot host runs the program, so your computer can stay off.

  1  Run ./build.sh to make d3rpc-board.zip, then upload it. Never put bot.txt
     in the zip: it holds the token. The checklist below lists the zip files.
  2  Set the bot token as DISCORD_TOKEN. BOARD_KEEPALIVE is optional, in
     seconds. Start command: python bot.py (leave empty if that is the
     default).
  3  For the sheet endpoint, turn on the host's web address and set
     BOARD_SHEET_KEY to a long word. The endpoint refuses every POST until that
     key is set. The host gives the port as PORT. For thumbnails, the bot uses
     the sheet POST address; it keeps the first address it learns, and a public
     address must use https. If the host does not forward its host, set
     BOARD_PUBLIC_URL to https://<bot-host> (or public_url in bot.txt); an
     explicit address stays fixed. Behind a reverse proxy, set
     BOARD_TRUST_PROXY to 1 for a loopback proxy or to a comma list of proxy
     IPs/CIDRs so per-IP limits read X-Forwarded-For right to left and the
     public address reads X-Forwarded-Host and X-Forwarded-Proto.
  4  Saved ranks use board_state.json beside board.py; set BOARD_STATE_FILE if
     files must last across deploys. Privacy opt-outs use the matching
     `.privacy` file beside it (state name with `.privacy` before its
     extension; default board_state.privacy.json). BOARD_DATA_KEY sets the
     encryption key for saved files; without it the bot uses the token and logs
     one startup warning, because a token reset makes saved files unreadable.
     Set BOARD_DATA_KEY before the first save: changing the key later makes
     saved files unreadable and resets saved ranks and privacy opt-outs. Saved
     files are always encrypted, and old plaintext files become encrypted on
     load or save; a broken or wrong-key file is kept as .bad and starts empty.
  5  BOARD_SHEET_KEYS rotates keys; BOARD_SHEET_RATE and BOARD_SHEET_USER_RATE
     set post limits. A hidden member's sheet POST returns 200 but is not
     stored; a clear request is accepted. For host join codes set
     BOARD_HOST_KEY to a different long word from BOARD_SHEET_KEY; optional
     BOARD_HOST_SESSION (120 seconds, minimum 90), BOARD_HOST_INVITES (0
     refuses guest joins) and BOARD_HOST_PASSCODE (1 sends the passcode;
     default off).

  The bot answers when asked and keeps its status. A redeploy is safe: there
  is no post to keep; if the host keeps no files, saved ranks and privacy
  opt-outs reset.

Deploy checklist
  The zip is about 0.5 MB; check the host upload limit if a future picture is
  larger.

  Before upload
    1  ./build.sh runs both tests and rebuilds d3rpc-board.zip. It passes only
       when the tests pass, the seven class pictures are present, and the zip
       holds        exactly bot.py, board.py, requirements.txt, LICENSE, NOTICE.txt
       and 7 classes/*.png files. It prints the build stamp and zip SHA-256.
    2  d3rpc-board.zip never holds bot.txt, tests or extra files.

  Upload and first log lines
    3  Upload the zip. Start command: empty (default python bot.py). Paste the
       token when asked.
    4  board: build <12 hex characters>   (must match the build stamp)
   4a  board: saved files use the Discord token as their key; ...  (only
       without BOARD_DATA_KEY; set it before the first save, because changing
       the key later resets saved files)
   4b  board: connected as <name>
    5  board: 21 commands are ready in server <server id>   (one per server)
    6  board: keepalive, up 10m 0s, N playing in M server(s)   (after 10 minutes)
   6b  board: sheet endpoint on 0.0.0.0:<port>   (with the web address on; it
       must not end "no sheet_key: every POST is refused")
   6c  board: the first sheet: N items   (once per player)
   6d  With the web address on, set sheet_url to https://<bot-host>/sheet and
       sheet_key to BOARD_SHEET_KEY on each player's computer. The game log
       must say "sheet: posted the sheet (HTTP 200)" after a hero loads and
       "sheet: cleared the sheet (HTTP 200)" in the menus.
    A wrong token logs "Discord rejected the bot token (close code 4004)" and
    stops retrying. Another fatal close code also logs its hint and stops. A
    server that refuses commands shows "cannot add the commands". No line at
    all: check the upload, start command and host start log.

  In Discord
    7  /help lists 21 commands with a menu; /ping shows build and up time.
    8  /presence shows "✔ card", the real line 2 of a player and, with a sheet,
       "sheet: N items · ... old".
    9  /who, /me, /player, /board, /top and /ranks answer with the right
       colour, thumbnail, gear fields, filters and sorts.
   10  /session, /gear, /skills, /compare, /privacy action: status, /forget-me,
       /diagnose, /lfg, /host and /join work as listed above. /forget-me warns;
       confirm: true deletes sheet, totals, ranks, /lfg request and host share,
       then hides you. /join answers privately with server name, fingerprint and
       game code, no passcode, and says the game menu is not in this release yet.

  If something is wrong
   11  A filter misses a player: run /presence and read the card line under
       "✔ card". That exact text is what the filter reads. If it says "no
       card", send the activity lines under the name, and the test can widen.
   12  The count stays 0 while /presence shows a card: check the app id
       962491557716566056 and the picture keys.
   13  To remove a command: delete its entry in HELP and its branch in dispatch
       in board.py. NAMES, MENU, HELP_O and COMMANDS build from HELP, so they
       need no edit. Run the tests and rebuild; servers keep the old menu until
       the next deploy.

License
  The bot code is GPL-3.0-or-later, like the D3RPC mod. See LICENSE and
  NOTICE.txt next to this file for the full terms. The seven class pictures
  are official Diablo III class icons and are not covered by the GPL; do not
  sell them. The deploy zip holds LICENSE and NOTICE.txt with the source; keep
  both files with any copy of the bot you share.
