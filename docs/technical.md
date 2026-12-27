# How D3RPC works

This page is for readers who want the detail. [install guide](install.md) has the
player setup, settings and troubleshooting steps. The [README](../README.md) has the
short overview.

In short, D3RPC has five parts:

- The **add-only overlay** adds new source files and marked blocks to NSD3Recomp
  without replacing whole files.
- The **Discord presence** sends the player's area, class, level, difficulty and
  progress to the Discord program on the same computer.
- The **optional sheet** sends extra data over HTTPS to the D3RPC board bot,
  and only when the player sets the matching lines in `mods.txt`.
- The **online server host/join** part adds the Network Settings host and join
  menus that connect players on the same version. It starts the headless server
  copy as a hidden child process and adds UPnP port mapping and protocol 4
  encryption/relay for the connection. All players need the same D3RPC and
  NSD3Recomp version and the same game data kind (PS4 or Switch); older
  versions do not get updates.
- The **updater** follows new NSD3Recomp releases, syncs the drop, runs the checks
  and publishes a new D3RPC release.

## On this page

- [The add-only overlay](#the-add-only-overlay)
- [What goes to Discord](#what-goes-to-discord)
- [Buttons on the card](#buttons-on-the-card)
- [The sheet for the bot](#the-sheet-for-the-bot)
- [Host join codes](#host-join-codes)
- [The mission-name guard](#the-mission-name-guard)
- [Settings parsing](#settings-parsing)
- [Never a hang](#never-a-hang)
- [Pictures for your own Discord application](#pictures-for-your-own-discord-application)
- [Following NSD3Recomp](#following-nsd3recomp)
- [Tests](#tests)
- [Windows builds on Linux](#windows-builds-on-linux)
- [License](#license)

## The add-only overlay

In this repository, the added source files are under `src/recomp/` and
`PATCHES.json` in the root points there and to `blocks/`. The overlay can use the
checkout directly with `--drop .`. A release zip copies the added files to `files/`
and has its own `PATCHES.json` that points there. D3RPC adds marked blocks from
`blocks/` to shared NSD3Recomp files. It does not replace whole existing files.
It writes only listed files and marked blocks and never reads or changes a save
file.
Every block starts with `// D3RPC-BEGIN:<id>` and ends with `// D3RPC-END:<id>`, and
its SHA-256 is in `PATCHES.json`. The manifest also holds an anchor for each block:
the lines in the original file that show where the block goes. `tools/overlay.py`
checks all anchors, blocks and hashes before it writes. If two blocks or another
mod's edit conflict with an anchor or a recorded hash, it stops and changes no file.

### Files D3RPC adds

| Added file | What it does |
| --- | --- |
| `src/host/d3rpc_discord.inc` | the connection to Discord: a named pipe on Windows, a socket on Linux; it also starts the sheet's send |
| `src/host/d3rpc_mod_settings.inc` | the settings reader: one rule for on and off |
| `src/host/d3rpc_settings.h` | the shared on/off rule for settings text (add-only; upstream `d3_mod_settings.h` stays unchanged) |
| `src/host/presence_activity.h` | the text rules, the difficulty names and their keys, the mission-name guard |
| `src/host/sheet_json.h` | the sheet the bot's endpoint takes: v1 fields plus optional v2 fields (stats, skills, progress, item quality), with its own test |
| `src/host/sheet_post.h` | the sheet's send: Discord's user id, the newest sheet, the HTTPS POST with the key |
| `src/mods/d3rpc_options.h` | the rows on the in-game Mods > D3RPC page and the version line |
| `src/mods/d3rpc_presence.inc` | reads the area, act, class, level, Paragon, experience, party and difficulty from the game; builds the sheet |
| `src/mods/d3rpc_version.h` | generated from `VERSION`; the D3RPC version shown at the top of Mods > D3RPC |
| `src/host/server_control.cpp`, `.h` | starts the headless server source in the platform build |
| `src/host/server_host.cpp`, `.h` | host/join child process control, server details and join check on this PC |
| `src/mods/online_menu_host.inc` | Network Settings rows for hosting, server details, stopping and joining |
| `src/mods/host_session.h` | the host-session client API: start, stop, heartbeat, join, configured, active and poll |
| `src/mods/host_session.cpp` | the host-session client: signs host routes with `host_key` and posts them through `sheet_post.h` |
| `src/nn/ldn/portmap.cpp`, `.h` | UPnP port mapping for the host server |
| `src/nn/ldn/ldn_portmap.inc` | hooks the port mapping into the online server lifecycle |
| `src/nn/ldn/upnp_network.inc`, `upnp_network_api.inc` | protocol 4 passcode encryption and relay network code |

### Shared files and marked blocks

| Shared file | Marked blocks |
| --- | --- |
| `src/host/discord.cpp` | disables the upstream code with `#if 0` and includes `d3rpc_discord.inc` |
| `src/host/mod_settings.cpp` | disables the upstream code with `#if 0` and includes `d3rpc_mod_settings.inc` |
| `src/mods/mod_rows.h` | includes `d3rpc_options.h` before the end of the namespace |
| `src/mods/options_page.inc` | adds the Mods: D3RPC page entry, page id, tooltip and Restart now skip |
| `src/mods/presence.cpp` | disables the upstream code with `#if 0` and includes `d3rpc_presence.inc`; `dev.cpp` calls `D3ModPresenceUpdate` and the build already compiles `presence.cpp` |
| `cmake/DecompSources.cmake` | adds `host_session.cpp`, `server_host.cpp` and the server host option |
| `CMakeLists.txt` | adds the headless server source, `D3_HEADLESS_HOST` define and `D3RPC_RECOMP_VERSION` for the version line |
| `src/mods/online_menu.cpp` | adds host/join items and the host poll to Network Settings |
| `src/nn/ldn/ldn.cpp` | enables protocol 4, passcode encryption/relay and the router hooks |
| `src/nn/ldn/upnp.cpp`, `.h` | disables the old UPnP copy with `#if 0` and includes the network API |
| `src/host/main.cpp` | starts and stops `server_control` around the platform build |
| `tools/release.py` | keeps D3RPC's added files when setup moves old files to `src/old-files` |

The D3RPC page is appended after every NSD3Recomp page and starts with the
version line. Other pages, their rows and their option ids stay as NSD3Recomp made them.

### The manifest and tool lists

`PATCHES.json` names the two parts: `parts.add-only` lists files copied whole, and
`parts.glue` lists marked blocks. `tools/overlay.py` checks both lists match the
payload. `tools/sync.py` finds add-only files under `src/recomp/`, regenerates
`d3rpc_version.h` from `VERSION`, and takes blocks and anchors from `blocks/`,
`tools/make_manifest.py` and `tools/network_manifest.py`. When you add a drop file
or block, update `DROP_FILES` and `SHARED_BLOCKS` in `tools/d3rpc.py` too
(`tests/sync_test.py` checks them against `PATCHES.json`); `d3rpc.py` uses the
manifest when beside it and its built-in lists when copied alone. A new C++ file
also needs a block in `cmake/DecompSources.cmake`. The updater's `set_version()`
updates `VERSION`, the version header and its `PATCHES.json` hash.

### The optional board bot

The optional board bot is in `bot/`. `bot/package.py` or `bot/build.sh` builds
`d3rpc-board.zip` reproducibly: fixed entry order, timestamps and modes, so the
same files and Python/zlib build give the same bytes. Zip copies of `bot.py` and
`board.py` omit comments and blank lines (sources keep them); PNGs are stored
without deflate. It is not part of the release files; see the [bot guide](bot.md).

## What goes to Discord

D3RPC sets the activity of the application in `discord_app`:

| Field | Value |
| --- | --- |
| `details` | where the player is: the area and its act, for example `The Forsaken Nave · Act 1`; in a rift `Greater Rift 87`, `Nephalem Rift` or `Challenge Rift`; in the menus `In the menus`, and `Idle in the menus` after five minutes there |
| `state` | class, level, Paragon and the Hardcore mark, for example `Necro · LVL 16 · Paragon 12 · HC` |
| `assets.large_image` | `game`, or `act1`..`act5` or `rift` when `discord_act_images = 1` |
| `assets.large_text` | the mission here: the bounty, or the quest |
| `assets.small_image` | `diff_normal`, `diff_hard`, `diff_expert`, `diff_master`, `diff_torment1` .. `diff_torment16` |
| `assets.small_text` | the difficulty's name, for example `Torment VI`, in `discord_language`'s words, or `diff_name_<key>` when the player set one |
| `timestamps.start` | the time the game started |
| `buttons` | up to two links under the activity, from `discord_button1` and `discord_button2` |

The bar is one number, and the first of these that fits wins:

| In the game | The bar |
| --- | --- |
| a party of two or more | the players, `2 of 4` |
| in a rift, alone | the rift's progress, `63 of 100` |
| below 70, alone | this level's experience, `36 of 100` |
| at 70, alone | nothing: the Paragon bar moves too slowly to see |

Progress rounds down to a step of three (`0`, `3`, `6` ... `99`, `100`), because
the host is told only when the activity changes; a jump over three shows at once.
A party count is exact. `Idle in the menus` needs five minutes in the menus; a
loaded hero keeps its place.

In the menus there is no difficulty, so `small_image` and `small_text` are left
out. `discord_hide_menus = 1` clears the presence instead of showing `In the
menus` and wins when both settings are on. `discord_private = 1` keeps the
Discord card to `Playing Diablo III` and sends no area, class, level, Paragon or
progress, also in the menus. The sheet is separate: remove the two sheet lines,
or use the bot's privacy commands, to stop or hide it.

## Buttons on the card

The host validates `Label | https://url` as in the
[install guide](install.md#buttons-on-the-card): no control bytes in the label,
and no spaces, quotes or backslashes in the HTTPS URL. It escapes both and puts
up to two `{"label":...,"url":...}` objects in `buttons`. A wrong setting adds
no button and writes one `discord:` line.

## The sheet for the bot

A Discord presence has no field for gear or stats, so the mod can also post a sheet to
the D3RPC board bot.

### What the sheet sends

`src/mods/presence.cpp` builds it at most every ten seconds, only while a hero is
loaded and `sheet_url` and `sheet_key` are set. It holds the Discord user id from
the READY frame (`sheet_post.h`), hero name, character Damage, Toughness and
Healing, main attribute, and the 13 equipped items with slots. It reads no item
stats, affixes, tooltips or save files.

### Sheet versions and the bot contract

Sheet v2 keeps every v1 field and adds optional fields: class, level, Paragon,
Hardcore, season, Greater Rift tier and progress (`rift_tier` 0 to 150,
`rift_progress` 0 to 100), play time, currency (gold and blood shards), session
counts (monsters, elites, gold picked up), stats (attack speed, crit chance and
damage, cooldown reduction, area damage, life, armor, all resistance), skills (up
to six active skills with runes and four passives), and item quality, ancient and
primal flags. Missing or unusable values are left out; every text passes the same
UTF-8 and game-error guard as v1 names. The body limit is 16 KB (`D3_SHEET_MAX`
16384), matching the bot's cap. All resistance is the average of the six damage
types. Hero deaths are not sent: `Player.nDeaths` and
`STAT_COUNTER_PLAYER_DEATHS` count PVP deaths only. Party names are not sent. A
new mod sends v2 and an old bot refuses it, so deploy the bot first; a new bot
also reads later
2-compatible sheet versions and ignores extra fields. `tests/bot_contract_test.py`
checks the bot's `sheet_of()` against the fixtures in `tests/sheet_json_test.cpp`
before release.

### Settings and privacy

`sheet_enabled` defaults to on when left out. Setting `sheet_enabled = 0` stops
posts without removing `sheet_url` or `sheet_key` and logs
`sheet: sheet is off (sheet_enabled is 0 in mods.txt)`. Private presence hides
only the Discord card; see the [install guide](install.md#settings) for all
lines.

### Posting, retrying and clearing

The host thread posts the JSON on change and every 60 to 90 seconds so the bot
keeps a live sheet. The request is `POST <sheet_url>` with `X-Sheet-Key`,
`X-Sheet-Time`, `X-Sheet-Signature` and `Content-Type: application/json`. Time is
Unix seconds; the signature is lowercase hex HMAC-SHA256 with `sheet_key` over
`<X-Sheet-Time>\n<raw-body>`. A failure or 5xx gets one more try after five
seconds. The first success and first failure each write one `sheet:` log line;
repeats stay quiet until it works again.

With no `sheet_url` or `sheet_key`, one `sheet:` line says `sheet: sheet is off
(needs sheet_url and sheet_key in mods.txt)` and nothing is built or sent. With
no Discord user id, one line says the sheet waits; it needs `discord = 1` and
Discord running. Menus, a hero change or a lost Discord connection calls
`d3_sheet(NULL)`; the host sends a signed
`{"v":2,"user":"...","clear":true}` request so the bot drops the old sheet at
once.

### Network libraries and addresses

The presence code adds no link library. The host/join part adds the headless
server source and version mark through CMake blocks; UPnP port mapping uses
the system socket library, with no extra link library. On Linux, `sheet_post.h`
loads the system TLS library with `dlopen` and checks the certificate and host
name; without it one log line appears and nothing is sent. Windows uses the
system HTTP library. The address must be `https://`, except `http://` for
`localhost` or `127.0.0.1`.

## Host join codes

The host/join part is wired into NSD3Recomp v0.4.77 Network Settings
(`D3_MOD_ONLINE_MENU` and `D3_MOD_HOST_SERVER`, on by default) and connects
players on the same version. **Host online server** checks
`<data>/build-server/d3`, `<data>/built-server.txt` and `<data>/server-save`,
then starts the headless server as a hidden child with
`D3_HEADLESS_HOST=ON`, `D3_SAVE_DIR=<data>/server-save`, protocol 4 and the
server name and passcode. It reads the child's `ldn:` lines for the join port,
key, fingerprint and router result. **Server details**, **Edit server**,
**Stop online server**, **Join this server on this PC** and **Join with bot code**
use those details. **Edit server** saves a new server name or passcode and
restarts the live server so it and the bot session use them.
The server requests UPnP mappings for TCP 41750 and UDP 41758 (UPnP, then PCP
and NAT-PMP) and closes them when it stops. When the router refuses, **Server
details** shows the router's error and the computer's local address so the ports
can be forwarded by hand. Traffic is encrypted and relayed through the server. The server setup is
`NSD3Recomp.sh --prepare --server --data=<data>` after a hero save. The D3RPC
installer runs that setup when `<data>/build-server` or `<data>/server-save` is
missing and a hero save exists; without one it explains that a hero is needed.
It also rebuilds `<data>/build-server` when its `build.ninja` file is present,
and skips a half-made server build so the setup can remake it. Joining does not need the
server setup: use **Add online server** with the host's address and passcode, or
**Join with bot code**.

All players must use the same D3RPC and NSD3Recomp version and the same game
data kind (PS4 or Switch); older versions do not get updates. The bot's `/host`
and `/join` routes register a host session and return its address, port and one
passcode policy to a guest. The client functions (`d3_host_session_start`,
`d3_host_session_join` in `src/mods/host_session.cpp`) and the bot routes have
tests (`bot/bot_wire_test.sh`, `tests/host_session_test.sh`). See
[install guide](install.md#host-join-codes).

### Session rules and request signing

This path is off unless `host_url` and `host_key` are set in `mods.txt`.
`host_key` is a separate secret from `sheet_key`; the bot reads it from
`BOARD_HOST_KEY` (or `host_key` in `bot.txt`). Sessions and codes stay in memory
only, never in `board_state.json`; each session is sealed with ChaCha20-Poly1305
under `host_key`. A session ends after `host_session` seconds without a
heartbeat (default 120, minimum 90). A host code lasts 300 seconds; a guest code
lasts 120 seconds and works once.

The game signs each request with `X-Host-Key`, `X-Host-Time` and
`X-Host-Signature`: Unix seconds and lowercase hex HMAC-SHA256 with `host_key`
over `<X-Host-Time>\n<raw-body>`. The bot rejects clock skew over 300 seconds and
never accepts sheet credentials on host routes or host credentials on `/sheet`.
Routes: `POST /host/start`, `POST /host/heartbeat`, `POST /host/stop` (host key
and signature) and `POST /host/join` (guest redeem, rate-limited by IP and owner
tag). The mod sends `owner` = lowercase hex SHA-256 of
`d3rpc-owner-v1:<discord user id>`, not the raw id; the bot also maps the old
numeric `user` field to that tag. Start and heartbeat send no router or UPnP
text. A guest code binds to the owner tag of the user who ran `/join` and is
marked used on the first redeem. Errors are 403 (wrong key or owner), 404
(unknown session or code), 410 (expired or used code) and 429 (rate limit). The
bot logs host sessions by id and action only, never names, owner tags, raw ids,
passcodes, keys or tokens.

### Passcode defaults

The passcode is off in both layers by default. With `host_invites = 0`, the
server sends no passcode and guest join is refused. With `host_passcode` off (mod
default) or `BOARD_HOST_PASSCODE` off (bot default), the bot stores no passcode
and omits it from `/host/join`. The guest game asks for the passcode when it is
absent. Set both `host_passcode = 1` and `BOARD_HOST_PASSCODE = 1` to send and
return it.

### Saved bot state

Bot state files (`board_state.*`) are encrypted with ChaCha20-Poly1305 and
HKDF-SHA256 using a stdlib-only implementation; the bot never writes plaintext.
The key is `BOARD_DATA_KEY` (`data_key` in `bot.txt`) or the token, and a wrong
key or broken file is kept as `.bad`. Changing the key later also resets saved
ranks and privacy opt-outs. See the [bot guide](bot.md) for file names,
plaintext migration and operator details.

## The mission-name guard

The mission hover is text from the game, and the game sometimes has none, a broken
string, or one of its own error texts. D3RPC checks the name first and leaves it out
when it is empty, too long, not valid UTF-8, or a known game error text. No error text
can land on a profile.

## Settings parsing

`mods.txt` is read again within about a second, so no restart is needed. Settings
writes use a temporary file, check each write, and replace the old file in one
step; a failed write keeps the old settings. See
[install guide](install.md#settings) for value rules and the full settings table.

## Never a hang

The game's thread only hands the text to the presence thread: it takes a mutex for a
few instructions and never waits for Discord. The presence thread has its own limits,
so a Discord program that stops answering cannot hold it:

* a connect waits 2 seconds, then gives up and tries again on the next round;
* a send and a read each wait 5 seconds (Windows: `PeekNamedPipe` with the same limit);
* a failed or late update is dropped, never queued, and the loop connects again after
  15 seconds;
* an idle connection is checked every 15 seconds: EOF, an error, or a CLOSE frame
  closes it and connects again without waiting for a new presence; a PING gets a PONG;
* every 15 minutes the Discord connection is closed and opened again, and the same presence
  is sent; a card that stops showing while Discord stays open, or Discord opened later,
  is picked up;
* at most one `SET_ACTIVITY` goes every 15 seconds, well inside Discord's limit.

`tests/fake-discord.py` is a stand-in Discord. `--stall` accepts the connection
and never answers; with it, the game kept drawing 165 frames a second and logged
`discord: cannot connect: the Discord socket gave no answer (empty reply);
restart Discord; trying again every 15 seconds`. Put its socket in a temporary
folder: `tests/wire_test.sh` points `XDG_RUNTIME_DIR` there; for the game set
`TMPDIR` (it needs the real `XDG_RUNTIME_DIR` for display and looks in `TMPDIR`
next).

`tests/wire_test.sh` sends one presence through the real host and reads the JSON
back. It also checks reconnect after a closed connection or CLOSE frame, and a
separate build with a 2-second timer checks the 15-minute reconnect path.

## Pictures for your own Discord application

All 20 difficulty pictures are cut from the game's difficulty screen (lit panel,
skull and numeral) and keyed as listed above. The release pictures are WebP files
in `assets/`; see the [install guide](install.md#pictures-for-your-own-discord-application)
for `D3RPC-assets.zip`, file names and upload steps.

## Following NSD3Recomp

### Syncing the drop

`tools/sync.py` builds the add-only drop from an NSD3Recomp source tree:

* it regenerates `src/host/d3rpc_mod_settings.inc` from upstream with secret
  redaction and safe settings writes and `src/mods/d3rpc_version.h` from
  `VERSION`, reads the other add-only files from `src/recomp/`, regenerates
  `PATCHES.json` from `src/recomp/`, `blocks/` and the anchors in
  `tools/make_manifest.py` and `tools/network_manifest.py`, and removes stale
  files;
* it checks every anchor before writing and fails on zero or several matches;
* it checks for upstream conflicts: a file with the same name as an added file,
  an include of a D3RPC header, or a D3RPC symbol outside shared hooks;
* it checks that every game function our files name still exists;
* it writes only files that differ.

### Automatic releases

`.github/workflows/update.yml` runs every 6 hours (`17 */6 * * *`), after a push
to `main` that changes release files or the workflow, and by hand from Actions.
`tools/updater.py` does the work:

* It reads GitHub releases, not raw tags: only published, non-draft,
  non-prerelease NSD3Recomp releases with a `vX.Y.Z` tag count. An unknown tag
  format, missing file list or lower version than `VERSION` stops and pauses
  auto updates.
* It waits 2 hours after release, pins the release's tag commit and decomp
  commit at release time, syncs against the previous release when there is one,
  and stops if previous-release checks fail.
* Ready D3RPC changes bundle with the next upstream release, and notes list the
  mod changes. After 12 hours with no upstream pull, mod changes publish as the
  next revision for the current NSD3Recomp version. `force` bypasses the waits.
* It runs `tools/sync.py` with decomp source for symbol checks, then unit, text,
  sheet-send, doctor, connect-failure, wire, Linux/Windows compile and package
  checks. Windows cross compile is required in Actions. Package checks require
  the pictures and verify two builds give identical zips.
* Only after all checks pass does it commit `VERSION` and drop files and push to
  `main` (only if `main` is unchanged; it never rebases). It tags the tested
  commit, makes a hidden draft release, uploads the four files, downloads and
  checks names, sizes, SHA-256 values, sums, title and notes, then publishes it.
* After publishing, and on no-build runs where the current release is complete,
  it deletes all other D3RPC releases and old version tags. Only the newest
  release stays published.
* A failed check or verification marks the release bad: it becomes a hidden draft
  titled `HIDDEN: ` with a warning in its notes, and the updater commits
  `.github/updater-pause.txt`. While that file exists, scheduled and push runs
  stop quietly and manual runs fail with the reason. Delete it after fixing.
* To hide a published release and pause updates, run the workflow with `hide_tag`
  (and `hide_reason`). Transient network or push failures fail without pausing,
  so the next run retries.

### Other checks

`.github/workflows/checks.yml` runs other checks on pull requests and pushes to
`main` that touch code, tools, settings, tests or docs. It runs the bot, docs
link, helper tool, doctor, installer, package, manifest sync and overlay tests.
It does not publish a release.

### What the workflow builds

The workflow builds zips in a temporary folder and attaches them to the GitHub
release. It commits only `VERSION` and changed drop files, not zips. Markdown
docs alone do not start it; `docs/quick-start.md` (packaged as `README.txt`) and
`docs/assets.md` (packaged into the assets zip) count as mod changes. If a run
commits files but the release is missing or incomplete, the next run publishes
them again. GitHub checks do not build a full game (game files are needed); they
check the mod against public source and headers and a working NSD3Recomp install.

### Release title, notes and assets

Each release is titled `D3RPC for NSD3Recomp <upstream tag>`. Short notes give
the D3RPC build, NSD3Recomp version and changes, and link to
[install guide](install.md). Assets hold the drop-in zips, optional assets zip
and `SHA256SUMS.txt`. The releases page keeps only the newest release and tag;
older D3RPC versions are deleted.

### Run the release checks yourself

Run the same steps yourself. First prepare clean NSD3Recomp and game decomp source
folders in `upstream/` and `decomp/`:

```sh
python3 tools/sync.py --tree upstream --decomp decomp   # updates src/recomp/ and PATCHES.json
PYTHONDONTWRITEBYTECODE=1 python3 tests/sync_test.py
PYTHONDONTWRITEBYTECODE=1 python3 tests/overlay_test.py
PYTHONDONTWRITEBYTECODE=1 python3 tests/docs_test.py
PYTHONDONTWRITEBYTECODE=1 python3 tests/updater_test.py
PYTHONDONTWRITEBYTECODE=1 python3 tests/updater_e2e_test.py
export D3RPC_UPSTREAM=$PWD/upstream   # upstream NSD3Recomp source, for its compat header
./tests/run.sh ./src/recomp               # the text, settings and sheet tests
./tests/sheet_send_test.sh ./src/recomp   # the sheet's HTTPS send, with no bot needed
./tests/host_session_test.sh ./src/recomp # the host-session client, with a stand-in bot
./tests/doctor_test.sh
./tests/socket_fail_test.sh
./tests/tools_test.sh                     # the shared helper tool and its wrappers
./tests/bot_test.sh                       # the board bot tests and sheet contract (needs aiohttp, websockets)
./tests/wire_test.sh                      # sends a presence to a stand-in Discord
./tools/compile-check.sh                  # Linux, Windows if compiler
./tests/package_test.sh                   # builds both zips twice and checks them
./tests/install_test.sh                   # install, repair, uninstall on copies
./tools/package.sh                        # dist/D3RPC-linux.zip, -windows.zip, -assets.zip
```

Repeat the same steps in a separate checkout with the previous NSD3Recomp release to
run the compatibility check by hand.

### Package layout

`tools/package.sh` builds the two drop-in zips one at a time. They differ only in
`files/src/host/d3rpc_discord.inc`: from `src/recomp/src/host/d3rpc_discord.inc`
for Linux (a socket) and `src/windows/host/discord.cpp` for Windows (named pipe,
with fixes listed in [Windows notes](windows.md)). Each has its own checksum and
`MANIFEST.txt` (size and SHA-256 of every other file, and the target system). Both hold
`LICENSE` and `NOTICE.txt`; `D3RPC-assets.zip` holds `NOTICE.txt` with the
pictures. The workflow attaches files from `dist/` to the GitHub release.

## Tests

Some checks need a prepared `upstream/` and `decomp/` folder. The commands are
listed under [Run the release checks yourself](#run-the-release-checks-yourself).

### Mod, wire and package tests

- `tests/run.sh` checks presence text rules and sheet JSON (v1/v2, optional
  fields, decimals, text guards, clamping, 16 KB fit).
- `tests/sheet_send_test.sh` sends a keyed v2 JSON request to a local HTTPS
  server and checks address parsing, status reading and READY user id.
  `tests/host_session_test.sh` checks signed host routes, guest join, heartbeat,
  errors and stop/restart. `tests/wire_test.sh` sends a presence through the host
  to a stand-in Discord and checks READY user id, buttons and non-HTTPS rejection.
- `tests/package_test.sh` builds both zips twice, checks they match, and verifies
  files, per-system Discord code, manifest, overlay tool, notices and
  `SHA256SUMS.txt` (`D3RPC_REQUIRE_ASSETS=1` makes missing pictures fail).

### Bot, sync, updater and doctor tests

- `tests/bot_test.sh` runs `bot/board_test.py`, `bot/bot_wire_test.sh` and
  `tests/bot_contract_test.py` (needs `python3-aiohttp` and
  `python3-websockets`); the contract test feeds `tests/sheet_json_test.cpp`
  fixtures to the bot's `sheet_of()` and checks later 2-compatible versions.
  `tests/sync_test.py`, `updater_test.py`, `updater_e2e_test.py`,
  `doctor_test.sh` and `socket_fail_test.sh` cover sync, releases, doctor and
  connect errors. `tests/tools_test.sh` checks helper tools through Linux
  wrappers: settings, secrets, CRLF, duplicate keys, the settings check rules,
  version and hash reports, and installer release matching.
- `tests/docs_test.py` checks local Markdown links and heading anchors in
  `README.md` and `docs/*.md`.

### Installer and overlay behavior

`tools/install.sh` (Linux), `tools/install.ps1` and `tools/install.cmd` (Windows)
check `SHA256SUMS.txt` and `MANIFEST.txt`, compare the drop `VERSION` base with
`<recomp>/release.txt` (with `latest`, a mismatch downloads the newest released
D3RPC tag for the local NSD3Recomp version; `--version` / `-Version` pins one),
then run `tools/overlay.py apply`. They use
`<recomp>/toolchain` Python and CMake, verify the zip with the system hash tool
when `d3_data.py` is absent, and take `tools/d3_data.py` from the verified zip,
so a piped install needs no checkout. The overlay checks every anchor, block
hash and conflict before writing, writes atomically, records added items in
`<data>/d3rpc-installer/state.json`, keeps release files under
`<data>/d3rpc-installer/drop/`, adds only missing settings lines to the game's
`mods.txt` (`saves/mods.txt`, or `<recompdata>/mods.txt` with RecompLauncher),
and never replaces a whole shared file. `repair` re-applies the
saved drop; `uninstall` removes only unchanged added files, blocks and settings;
`--dry-run` writes nothing; `--no-build` skips the rebuild. After install,
repair or uninstall, the installer runs
`cmake --build <build> --target d3` for each build with the bundled toolchain
(the game's `build`, or both `ps4/build` and `switch/build` with
RecompLauncher) when its `CMakeCache.txt` exists. Release launchers have no
`--rebuild` option.

### Rebuild by hand

Rebuild by hand with the toolchain's CMake and the same `PATH` the installer sets.
On Linux, put `<recomp>/toolchain/cmake/bin`, `<recomp>/toolchain/ninja`,
`<recomp>/toolchain/llvm/bin` and the helper tool folders under
`<recomp>/toolchain` first on `PATH`, then run
`<recomp>/toolchain/cmake/bin/cmake --build <data>/build --target d3`. On Windows,
use the matching `cmake\bin`, `ninja`, `llvm-mingw\bin` and helper folders under
`<recomp>\toolchain`, then run
`<recomp>\toolchain\cmake\bin\cmake.exe --build <data>\build --target d3`.

### Install tests

Both release zips carry `tools/install.sh`; the Windows zip also carries
`tools/install.ps1` and `tools/install.cmd`. `tests/install_test.sh` covers install,
idempotent rerun, upgrade, repair, uninstall, wrong version, bad checksum, missing
paths, `--zip`, piped uninstall, broken manifests, kept local settings, a missing
anchor stopping before changes, auto-find, saves-folder creation, dry-run
safety and matching release selection with a pinned version. `tests/overlay_test.py`
covers manifest validation, dry-run,
conflict-before-write, updates, hash-checked uninstall and the release manifest.

## License

D3RPC is **GPL-3.0-or-later**. It includes modified NSD3Recomp source files under
the same license. See [LICENSE](../LICENSE) for the full text. Both drop-in zips
include it with [NOTICE.txt](../NOTICE.txt), which also gives the terms for the
pictures in `assets/`. The bot in `bot/` has its own `LICENSE` and `NOTICE.txt`.

## Windows builds on Linux

The Windows zip cannot connect from a compatibility layer on Linux: the Windows
code opens `\\.\pipe\discord-ipc-N`, while Linux Discord listens on
`/run/user/<uid>`. Use `D3RPC-linux.zip`, or bridge the two.
