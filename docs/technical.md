# How D3RPC works

This page is for readers who want the detail. [INSTALL.md](../INSTALL.md) has the
player setup, settings and troubleshooting steps. The [README](../README.md) has the
short overview.

In short, D3RPC has four parts:

- The **add-only overlay** adds new source files and marked blocks to NSD3Recomp
  without replacing whole files.
- The **Discord presence** sends the player's area, class, level, difficulty and
  progress to the Discord program on the same computer.
- The **optional sheet and host join codes** send extra data over HTTPS to the
  D3RPC board bot, and only when the player sets the matching lines in `mods.txt`.
- The **updater** follows new NSD3Recomp releases, syncs the drop, runs the checks
  and publishes a new D3RPC release.

## On this page

- [The add-only overlay](#the-add-only-overlay)
- [What goes to Discord](#what-goes-to-discord)
- [Buttons on the card](#buttons-on-the-card)
- [The sheet for the bot](#the-sheet-for-the-bot)
- [Host join codes](#host-join-codes)
- [The mission-name guard](#the-mission-name-guard)
- [The difficulty medallions](#the-difficulty-medallions)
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
| `src/mods/d3rpc_options.h` | the rows on the in-game Mods > D3RPC page |
| `src/mods/d3rpc_presence.inc` | reads the area, act, class, level, Paragon, experience, party and difficulty from the game; builds the sheet |
| `src/mods/host_session.h` | the host-session client API: start, stop, heartbeat, join, configured, active and poll |
| `src/mods/host_session.cpp` | the host-session client: signs host routes with `host_key` and posts them through `sheet_post.h`; the server host and online menu call it |

### Shared files and marked blocks

| Shared file | Marked blocks |
| --- | --- |
| `src/host/discord.cpp` | disables the upstream code with `#if 0` and includes `d3rpc_discord.inc` |
| `src/host/mod_settings.cpp` | disables the upstream code with `#if 0` and includes `d3rpc_mod_settings.inc` |
| `src/mods/mod_rows.h` | includes `d3rpc_options.h` before the end of the namespace |
| `src/mods/options_page.inc` | adds the Mods: D3RPC page entry, page id, tooltip and Restart now skip |
| `src/mods/presence.cpp` | disables the upstream code with `#if 0` and includes `d3rpc_presence.inc`; `dev.cpp` calls `D3ModPresenceUpdate` and the build already compiles `presence.cpp` |
| `cmake/DecompSources.cmake` | adds `src/mods/host_session.cpp` to `D3_DECOMP_SOURCES` after `presence.cpp` |

The D3RPC page is appended after every NSD3Recomp page. Other pages, their rows and
their option ids stay as NSD3Recomp made them.

### The manifest and tool lists

`PATCHES.json` names the two parts: `parts.add-only` lists every file copied whole,
and `parts.glue` lists every marked block added to a shared file. `tools/overlay.py`
checks that both lists match the payload. `tools/sync.py` discovers add-only files from
`src/recomp/` automatically; blocks and their anchors come from `blocks/` and
`tools/make_manifest.py`. When you add a drop file or block, also update the built-in
`DROP_FILES` and `SHARED_BLOCKS` lists in `tools/d3rpc.py` for use when the tool is
copied alone (`tests/sync_test.py` requires them to match `PATCHES.json`). A new C++
file also needs a block in `cmake/DecompSources.cmake` so the build compiles it.
`tools/d3rpc.py` reads the manifest for its file checks when it sits next to it, and
uses its built-in lists when the tool is copied alone.

### Windows and Linux zips

The Windows zip holds a second copy of the Discord code as
`files/src/host/d3rpc_discord.inc`: it is `src/windows/host/discord.cpp` in this
repository, the same protocol with the Windows-only fixes (`src/windows/README.txt`
explains each one). `tools/package.sh` puts it in place of the Linux file when it
builds the Windows zip.

### Zip contents

`MANIFEST.txt` in each zip gives every other file's size and SHA-256, and names the
system the zip is for. Both drop-in zips also hold `LICENSE` and `NOTICE.txt`;
`D3RPC-assets.zip` holds `NOTICE.txt` with the pictures. The overlay writes only the
listed files and marked blocks, and it does not read or change a save file.

### The optional board bot

The optional board bot source is in `bot/`. Its local deploy zip is built by
`bot/package.py` or `bot/build.sh` with fixed entry order, timestamps and modes,
so the same bot files and Python/zlib build give the same bytes. The zip copies of
`bot.py` and `board.py` have comments and blank lines removed; the source files keep
them. PNG files are stored without deflate. It is not part of the release files.

### Release files and notes

The updater expects four release files (`D3RPC-linux.zip`, `D3RPC-windows.zip`,
`D3RPC-assets.zip` and `SHA256SUMS.txt`) and verifies them with the checksums in
`SHA256SUMS.txt`. Release notes are short: they give the D3RPC version, list the
changes and link to [INSTALL.md](../INSTALL.md), which explains the four files and
puts the one-line installer first and the manual files as the fallback.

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

A progress is rounded down to a step of three (`0`, `3`, `6` ... `99`, `100`), because
the host is told only when the activity changes and the bar would otherwise follow
every kill. A jump of more than three shows at once. A party count is exact.

`Idle in the menus` needs five minutes in the menus. A loaded hero never shows it,
however long the player stands still: there the first line stays the place it is in.

In the menus there is no difficulty, so `small_image` and `small_text` are left out.
They appear in a world. `discord_hide_menus = 1` clears the presence instead of
showing `In the menus`. `discord_private = 1` keeps the Discord card to
`Playing Diablo III` and sends no area, class, level, Paragon or progress. The
sheet is separate: it still sends its full fields when `sheet_url` and
`sheet_key` are set. Remove those two lines, or use the bot's privacy commands,
to stop or hide the sheet.

## Buttons on the card

The host checks each `Label | https://url` setting: the label must be 1 to 32 bytes
with no control bytes, and the URL must use HTTPS and be 9 to 512 bytes with no spaces,
control bytes, quotes or backslashes. It escapes both and puts up to two
`{"label":...,"url":...}` objects in `buttons`. An empty setting adds nothing. A wrong
setting adds no button and writes one `discord:` line to the log. The buttons are links:
the card cannot run anything on the computer.

## The sheet for the bot

A Discord presence has no field for gear or stats, so the mod can also post a sheet to
the D3RPC board bot.

### What the sheet sends

`src/mods/presence.cpp` builds it at most every ten seconds, only
while a hero is loaded, and only when `sheet_url` and `sheet_key` are both set. It holds
the Discord user id from the READY frame (`sheet_post.h` reads it from Discord's answer),
the hero's name (`PlayerGetHeroName`), the character screen's Damage, Toughness and
Healing (`GetDPSValue`, `GetEHPValue`, `GetHealingValue`), the hero's main attribute,
and the 13 equipped items with their slots (`cgtPlayerInventorySlotsEquippedOnly`, then
`ACDInventoryGetItemInSlot` and `ItemGetDisplayName`). No item stats, affixes or tooltips
are read; nothing comes from a save file.

### Sheet versions and the bot contract

Sheet v2 keeps every v1 field and adds optional fields: class (full name), level,
Paragon, Hardcore, season (`GameGetCurrentSeason`), play time
(`PlayerGetPlayedSeconds`), currency (`GetCurrencyAmount`: gold and blood shards),
session counts (`tConsoleCounters`: monsters, elites, gold picked up), party (other
local members from `PartyGetLocalMembers`; empty when alone), stats (attack speed,
critical hit chance and damage, cooldown reduction, area damage, life, armor, all
resistance), skills (up to six active skills with runes from
`tSavedData.tActiveSkills` and up to four passives from `snoTraits`, named by
`PowerGetNameLabel` / `PowerGetRuneName`) and item quality, ancient and primal flags
(`ItemGetQualityLevel`, `ItemGetAncientRank`). Every new field is optional; a missing
or unusable value is left out, and every text passes the same UTF-8 and game-error
guard as v1 names. The body limit is 16 KB (`D3_SHEET_MAX` 16384), matching the bot's
cap. All resistance is the average of the six damage types, the same average the
game's damage reduction uses. Hero deaths are not sent yet: the game's accessible
counters (`Player.nDeaths` and `STAT_COUNTER_PLAYER_DEATHS`) count PVP deaths only. A
new mod sends v2; an old bot refuses it, so with an old bot deploy the bot before
the mod; an old mod's v1 sheet still works with a new bot. The current bot's
`sheet_of()` also reads any later sheet version with the v2 layout: later sheets
keep the v2 field names and meanings and add optional fields, which are ignored.
`tests/bot_contract_test.py` reads the exact JSON fixtures from
`tests/sheet_json_test.cpp`, feeds them to `sheet_of()`, and checks that a newer
version with extra fields is read as v2; `tests/bot_test.sh` runs it with the
bot's own tests on every release check. A mod change that breaks the bot's parser
fails before a release is published, and a future sheet version needs no new bot.

### Settings and privacy

`sheet_enabled` defaults to on when left out. Setting `sheet_enabled = 0` stops
new sheet posts without removing `sheet_url` and `sheet_key`, and writes one log
line: `sheet: sheet is off (sheet_enabled is 0 in mods.txt)`. The
in-game Mods > D3RPC page has rows for Board sheet, Server invites and Send
passcode; Private presence hides only the Discord card, while the sheet is
separate.

### Posting, retrying and clearing

The host thread posts the JSON when it changes, and again every 60 to 90 seconds so the
bot, which keeps a sheet for five minutes, still has a live one. The request is
`POST <sheet_url>` with `X-Sheet-Key`, `X-Sheet-Time`, `X-Sheet-Signature` and
`Content-Type: application/json`; the response's status is all that is read.
`X-Sheet-Time` is the Unix time in seconds and `X-Sheet-Signature` is
lowercase hex HMAC-SHA256 with `sheet_key` over `<X-Sheet-Time>\n<raw-body>`.
The bot accepts the old key-only request when neither header is present and
requires a valid signature (within 300 seconds) when either header is present.
It also accepts comma-separated keys from `BOARD_SHEET_KEYS` so a key can be
rotated without a gap, and limits posts by IP (`BOARD_SHEET_RATE`, default 60 a
minute) and by user id (`BOARD_SHEET_USER_RATE`, default 30 a minute).
A failure or a 5xx gets one more try five seconds later, because a remote sheet
host can sleep when idle and its first request can be slow. The first success, and
the first failure, each write one `sheet:` line to the game log; a repeated
failure stays quiet until it works again.

With no `sheet_url` or no `sheet_key`, the sheet is off: one `sheet:` line says
`sheet: sheet is off (needs sheet_url and sheet_key in mods.txt)`, `d3_sheet(NULL)`
clears the sheet, and nothing is built or sent. With no Discord user id, one `sheet:`
line says the sheet waits. The user id comes from the Discord program, so the sheet
also needs `discord = 1` and Discord running. A menus screen, a hero change or a
lost Discord connection calls `d3_sheet(NULL)`; the host then sends a signed
`{"v":2,"user":"...","clear":true}` request so the bot drops the old sheet at
once instead of keeping it for five minutes.

### Network libraries and addresses

The network code adds no link library or build edit. On Linux, `sheet_post.h` loads
the system TLS library with `dlopen` and checks the certificate and the host name; a
system without it logs one line and sends nothing. On Windows it loads the system HTTP
library. The address must be `https://`; `http://` is accepted only for `localhost`
or `127.0.0.1`, for a local bot.

## Host join codes

The optional host-join path does not change NSD3Recomp's online protocol. It registers
an existing host server with the board bot and returns its address, port and passcode
to a guest. Deploy the bot before the mod that uses host join codes, and rebuild
`d3rpc-board.zip` with `bot/build.sh`.

The bot routes and the mod's host-session client (`src/mods/host_session.cpp`) are
ready and have tests (`bot/bot_wire_test.sh` and `tests/host_session_test.sh`).
`D3ModPresenceUpdate` calls `d3_host_session_poll()`. The game server host and online
menu call `d3_host_session_start` and `d3_host_session_join`. See
[INSTALL.md](../INSTALL.md#host-join-codes) for the player steps. The rest of this
section is the protocol.

### Session rules and request signing

The optional host join path is designed to let the game register its online server
with the board bot and let guests get a one-time game code with `/join`. It is off unless `host_url` and
`host_key` are set in `mods.txt`. `host_key` is a separate secret from `sheet_key`; the
bot reads it from `BOARD_HOST_KEY` (or `host_key` in `bot.txt`). The bot keeps host
sessions and codes in memory only, never in `board_state.json`; each session is sealed
with ChaCha20-Poly1305 under `host_key`. A session ends after `host_session` seconds
without a heartbeat (default 120, minimum 90). A host join code lasts 300 seconds. A guest game
code lasts 120 seconds and works once.

The game signs each host request with `X-Host-Key`, `X-Host-Time` and
`X-Host-Signature`. `X-Host-Time` is Unix seconds and `X-Host-Signature` is lowercase
hex HMAC-SHA256 with `host_key` over `<X-Host-Time>\n<raw-body>`. The bot rejects a
clock skew over 300 seconds. It never accepts `X-Sheet-Key` or `sheet_key` on a host
route, and never accepts `host_key` on `/sheet`. The routes are `POST /host/start`,
`POST /host/heartbeat`, `POST /host/stop` and `POST /host/join`. The first three need
the host key and signature. `/host/join` is the guest redeem route and needs no host
key; it is rate-limited by IP and owner tag. The mod sends `owner` = lowercase hex
SHA-256 of `d3rpc-owner-v1:<discord user id>` instead of the raw user id. The bot also
accepts the old numeric `user` field and maps it to the same tag, so an old mod still
works. It stores the owner tag only, never the raw id. Start and heartbeat send no
router or UPnP text. A guest code is bound to the owner tag of the Discord user who
ran `/join` and is marked used on the first redeem. Errors are 403 for a wrong key or
owner, 404 for an unknown session or code, 410 for an expired or used code, and 429 for
a rate limit. The bot logs host sessions by id and action only; it never logs names,
owner tags, raw user ids, passcodes, `host_key`, `sheet_key` or tokens.

### Passcode defaults

The passcode is off in both layers by default. With `host_invites = 0`, the server
sends no passcode and guest join is refused. With `host_passcode` left out (mod
default) or `BOARD_HOST_PASSCODE` off (bot default), the bot stores no passcode and
omits it from the `/host/join` reply. If a passcode is in the reply, the guest game
uses it. If it is absent, the guest menu asks for it. Set both `host_passcode = 1` and
`BOARD_HOST_PASSCODE = 1` to send and return the passcode.

### Saved bot state

Saved bot files (`board_state.json`, `board_state.privacy.json` and
`board_state.sessions.json`) are encrypted with
ChaCha20-Poly1305 and HKDF-SHA256 using a stdlib-only implementation. The data key comes
from `BOARD_DATA_KEY` (`data_key` in `bot.txt`), else the bot token. The bot never
writes plaintext state files. Old plaintext files still load; the next load or save
rewrites them encrypted. A missing or wrong key leaves the file unreadable; the bot
keeps it as `.bad` and starts empty for that data.

## The mission-name guard

The mission hover is text from the game, and the game sometimes has none, a broken
string, or one of its own error texts. D3RPC checks the name first and leaves it out
when it is empty, too long, not valid UTF-8, or a known game error text. No error text
can land on a profile.

## The difficulty medallions

All 20 difficulties have a picture cut from the game's own difficulty screen: the lit
panel, the skull and the game's own numeral. The picture keys are listed above. The
release pictures are WebP files in `assets/`; the default Discord application already
holds them. See [INSTALL.md](../INSTALL.md#pictures-for-your-own-discord-application)
for the file names and upload steps for your own application.

## Settings parsing

`mods.txt` is read again within about a second, so a new value needs no restart. Spaces
around a value are ignored. For on/off settings, empty, `0`, `-`, `off` and `false`
mean off in any letter case; any other value means on. A settings write goes to a
temporary file, checks every write, and replaces the old file in one step; a failed
write keeps the old settings. See [INSTALL.md](../INSTALL.md#settings) for the full
settings table, language codes, sheet lines and card buttons.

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

`tests/fake-discord.py` is a stand-in Discord. `--stall` accepts the connection and
never answers; with it, the game kept drawing 165 frames a second and its log said
`discord: cannot connect: the Discord socket gave no answer (empty reply); restart
Discord; trying again every 15 seconds`. Put its socket in a temporary folder.
`tests/wire_test.sh` points `XDG_RUNTIME_DIR` at the folder. For the game, set
`TMPDIR` to the folder instead: the game needs the real `XDG_RUNTIME_DIR` for its
display and looks in `TMPDIR` next.

`tests/wire_test.sh` sends one presence through the real host to that stand-in and reads
the JSON back, so a picture key or a language's words can be checked without the game.
It also checks the reconnect path: the stand-in closes the connection after one reply,
or sends a CLOSE frame and keeps it open, and the host must reconnect and send the same
presence again without a new one. A separate build with a 2-second recheck timer checks
that the Discord connection is closed and opened again, and the same presence is sent.

## Pictures for your own Discord application

The release pictures are in `D3RPC-assets.zip` as WebP files, named by their key plus
`.webp`. You need them only if you make your own application; follow
[INSTALL.md](../INSTALL.md#pictures-for-your-own-discord-application). The icon beside
your name in a voice channel is that application's icon; the game cannot change it.

## Following NSD3Recomp

### Syncing the drop

`tools/sync.py` builds the add-only drop from an NSD3Recomp source tree:

* it regenerates `src/host/d3rpc_mod_settings.inc` under `src/recomp/` from the
  upstream file, keeping or adding the secret redaction and safe settings writes
  (including upstream's `d3_replace_file` writer); it reads the other added files
  from `src/recomp/`, regenerates `PATCHES.json` from `src/recomp/`, `blocks/` and
  the fixed anchor list in `tools/make_manifest.py`, and removes stale files from
  `src/recomp/`;
* it checks every anchor against the upstream file before it writes, and fails if an
  anchor matches zero or several places;
* it checks for upstream conflicts: a file with the same name as an added file, an
  include of a D3RPC header, or a use of a D3RPC symbol outside the shared hooks;
* it checks that every game function our files name is still in that tree, so a
  renamed or removed function fails here instead of in someone's build;
* it writes only the files that differ, so the drop stays small.

### Automatic releases

`.github/workflows/update.yml` runs every 6 hours (`17 */6 * * *`), after a push
to `main` that changes release files or the workflow, and by hand from the Actions
tab. `tools/updater.py` does the work:

* It reads GitHub releases, not raw tags. Only published, non-draft, non-prerelease
  NSD3Recomp releases with a `vX.Y.Z` tag count. A newer stable release with an
  unknown tag format, a missing file list, or a lower version than `VERSION` stops
  and pauses auto updates instead of guessing.
* It waits 2 hours after an upstream release is published, then pins that release's
  tag commit and the decomp source commit at the release time. It syncs the drop
  against the previous NSD3Recomp release too, when there is one, and stops if the
  previous-release checks fail.
* D3RPC changes that are ready for release are bundled with the next upstream
  release, and the release notes list the mod changes. If no upstream pull has
  happened for 12 hours, the mod changes are published as the next revision for the
  current NSD3Recomp version. A manual run with `force` bypasses the waits.
* It runs `tools/sync.py` with the decomp source for symbol checks, then the unit,
  text, sheet-send, doctor, connect-failure, wire, Linux/Windows compile and package
  checks. The Windows cross compiler is required in Actions. Package checks require
  the pictures and verify that two builds give identical zips.
* Only after every check passes does it commit `VERSION` and the drop files and push
  to `main` (only if `main` is still the commit it started from; it never rebases).
  It then creates the lightweight tag at the tested commit, makes a hidden draft
  release, uploads the four files, and downloads and checks their names, sizes,
  SHA-256 values, sums, title and notes. Only then does it make the draft public.
* A release that fails a check or later verification is marked bad: it becomes a
  hidden draft again, its title starts with `HIDDEN: `, and its notes start with a
  warning. The updater also writes and commits `.github/updater-pause.txt`; while
  that file exists, scheduled and push runs stop quietly and manual runs fail with
  the reason. Delete the file after fixing or matching the change.
* To hide a published release and pause updates, run the workflow by hand with
  `hide_tag` (and `hide_reason`). Transient network or push failures fail the run
  without pausing, so the next run retries them.

### What the workflow builds

The workflow builds the zips in a temporary folder and attaches them to the GitHub
release. It does not commit the built zips to `main`; it commits only `VERSION` and
changed drop files. A change to Markdown docs alone does not start the workflow.
`README.txt` is in the trigger paths and counts as a mod change, so a change to it
starts a run; after the 12-hour wait it can publish a D3RPC-only release. Use
`force` to publish without a change. If a run commits the new files but the release is missing or incomplete, the
next run publishes those files again. The GitHub checks do not build a full game
(that needs the player's own game files); they check that the mod works against the
public source and headers and with a working NSD3Recomp install.

### Release title, notes and assets

Each new release is titled `D3RPC for NSD3Recomp <upstream tag>`. The notes are
short: they name the D3RPC build and NSD3Recomp version, list the changes
(including any mod changes), and end with a link to [INSTALL.md](../INSTALL.md).
The release assets hold the drop-in zips, the optional assets zip and
`SHA256SUMS.txt`; [INSTALL.md](../INSTALL.md) explains each file and gives the
one-line install commands.

### Run the release checks yourself

Run the same steps yourself. First prepare clean NSD3Recomp and game decomp source
folders in `upstream/` and `decomp/`:

```sh
python3 tools/sync.py --tree upstream --decomp decomp   # updates src/recomp/ and PATCHES.json
PYTHONDONTWRITEBYTECODE=1 python3 tests/sync_test.py
PYTHONDONTWRITEBYTECODE=1 python3 tests/overlay_test.py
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

`tools/package.sh` builds the two drop-in zips one at a time. They hold the same files
except one: the Discord code is `files/src/host/d3rpc_discord.inc` from
`src/recomp/src/host/d3rpc_discord.inc` for Linux (a socket) and from
`src/windows/host/discord.cpp` for Windows (the named pipe, with the Windows fixes
listed in `src/windows/README.txt`). So the two zips have different checksums and
manifests, and each one fits the system it names. The workflow attaches the files
from `dist/` to the GitHub release.

## Tests

Some checks need a prepared `upstream/` and `decomp/` folder. The commands are
listed under [Run the release checks yourself](#run-the-release-checks-yourself).

### Mod, wire and package tests

- `tests/run.sh` checks the presence text rules: line length and cut points
  (including multi-byte characters and text cut mid-character), the mission-name
  guard, the difficulty names and hovers, the language names, the on/off rule, and
  the sheet JSON builder (v1 and v2 fields, optional fields, decimal formatting,
  text guards, clamping and the 16 KB fit).
- `tests/sheet_send_test.sh` sends that JSON through the real host code to a local
  HTTPS server with a certificate for `localhost`: one request with the key and the
  13-item v2 body, and no request when only the address or only the key is set. It
  also checks the address parser, the status reader and the READY user id.
- `tests/host_session_test.sh` runs the host-session client against a local HTTPS
  stand-in for the board bot. It checks the signed host routes, the unsigned guest
  join route, the one-second heartbeat, error messages and stop/restart behavior.
- `tests/wire_test.sh` sends one presence through the real host to a stand-in
  Discord and reads the JSON back. It checks the user id from the stand-in's READY
  frame, both button settings in order, button 2 alone, and that a button URL that
  is not HTTPS adds no button.
- `tests/package_test.sh` builds the Linux and Windows zips twice in a temporary
  folder, checks that the two builds are byte-identical, and checks that each
  drop-in zip holds its own system's `d3rpc_discord.inc`, every file under `files/`
  and `blocks/`, `PATCHES.json`, the overlay tool, `LICENSE`, `NOTICE.txt`, correct
  manifests, and that `SHA256SUMS.txt` in `dist/` lists the zips with the right
  checksums. With `D3RPC_REQUIRE_ASSETS=1`, missing pictures
  are a failure instead of a skip.

### Bot, sync, updater and doctor tests

- `tests/bot_test.sh` runs `bot/board_test.py`, `bot/bot_wire_test.sh` and
  `tests/bot_contract_test.py`. The workflow installs `python3-aiohttp` and
  `python3-websockets` with the Windows cross compiler: the bot imports aiohttp,
  and the stand-in Discord in the tests imports websockets.
- `tests/bot_contract_test.py` reads the exact sheet JSON fixtures from
  `tests/sheet_json_test.cpp`, checks that the bot takes them and that a newer
  sheet version with extra fields is read as the v2 layout, and checks that
  `board_test.py` keeps the same v2 fixture.
- `tests/sync_test.py` covers comment/string-safe symbols, conflict scanning,
  manifest sources and stale drop files.
- `tests/updater_test.py` covers the updater's release selection, waits,
  downgrade guard, notes and release verification.
- `tests/updater_e2e_test.py` runs the updater off-line with a temporary git repo
  and a fake GitHub client: draft upload and verification, normal publish,
  publish response loss, auto-hide after a bad draft or public release, and saving
  the pause file when `main` moved.
- `tests/doctor_test.sh` checks the doctor report on temporary data folders:
  hidden `sheet_key` values, CRLF settings, the on/off rule and the `Fix:` line
  for each Discord log state.
- `tests/socket_fail_test.sh` checks the one-line `discord: cannot connect:`
  reasons (no socket, refused, empty, taken, handshake closed) against a stand-in.

### Helper tool tests

- `tools/d3rpc.py` is one shared Python 3 tool (standard library only) that does
  the work of all four helpers. `tools/check.sh`, `doctor.sh`, `settings.sh` and
  `find-data.sh` are thin Linux wrappers; the Windows zip also holds `tools/d3rpc.cmd`
  and `check.cmd`, `doctor.cmd`, `settings.cmd`, `find-data.cmd` wrappers. The
  wrappers find Python from `D3RPC_PYTHON`, PATH, or the NSD3Recomp toolchain
  (`toolchain/python/...`).
- `doctor` prints one support report: the data folder, settings with `sheet_key`
  hidden, recent log lines, the Discord socket state, the log's last `discord:`
  state with a `Fix:` line when connecting failed, and the drop file hashes. It
  only reads files and never changes them.
- `find-data` prints the data folder it found, so `check` and `settings` work with
  no path.
- `settings` changes the settings from a terminal, can switch the in-game menu
  items (Board sheet, Server invites, Send passcode), and keeps every other line
  of `mods.txt` as it is. `settings check` validates known keys, on/off values,
  pairs and paths, hides secrets, ignores other mods' keys, prints warnings and
  errors with line numbers, and exits 0 for warnings only or 1 for errors.
- `tests/tools_test.sh` checks the shared helper tool through the Linux wrappers:
  find-data, check, settings list/get/set/unset/menu/check, menu switches, CRLF
  and duplicate keys, hidden `sheet_key`/token values, and that only the
  temporary copy of `mods.txt` changes.

### Installer and overlay behavior

`tools/install.sh` (Linux), `tools/install.ps1` (Windows) and the
`tools/install.cmd` wrapper download and install the drop from a release zip: they check `SHA256SUMS.txt` and `MANIFEST.txt` (no unlisted files or
malformed lines), compare the drop `VERSION` base with `<recomp>/release.txt`, then
run `tools/overlay.py apply`. They prefer `<recomp>/toolchain` Python and CMake,
verify the zip with the system hash tool when `d3_data.py` is not beside the
installer, and take `tools/d3_data.py` from the verified release zip. Thus a piped
install does not need a repository checkout or a separate raw-file download. The overlay checks every anchor, block hash and file
conflict before it writes, writes with a temporary file and rename, records what it
added in `<data>/d3rpc-installer/state.json`, keeps the release files under
`<data>/d3rpc-installer/drop/`, and adds only missing settings lines to
`saves/mods.txt`. It never replaces a whole shared file. `repair` re-applies the saved
drop, putting back missing added files and settings. `uninstall` removes only added
files and marked blocks whose text still matches the recorded hash, removes only
settings whose value still matches, and leaves changed files and settings alone.
`--dry-run` prints the plan and writes nothing; `--no-build` skips the rebuild. After
an install, repair or uninstall, the installer runs `cmake --build <data>/build
--target d3` with the bundled NSD3Recomp toolchain when `<data>/build/CMakeCache.txt`
exists, so Ninja compiles only the changed translation units and links `d3` again.
No game launch is needed. The release launchers have no `--rebuild` option.

### Rebuild by hand

Rebuild by hand with the toolchain's CMake and the same `PATH` the installer sets.
On Linux, put `<recomp>/toolchain/cmake/bin`, `<recomp>/toolchain/ninja`,
`<recomp>/toolchain/llvm/bin` and the helper tool folders under
`<recomp>/toolchain` first on `PATH`, then run
`<recomp>/toolchain/cmake/bin/cmake --build <data>/build --target d3`. On Windows,
use the matching `cmake\bin`, `ninja`, `llvm-mingw\bin` and helper folders under
`<recomp>\toolchain`, then run
`<recomp>\toolchain\cmake\bin\cmake.exe --build <data>\build --target d3`.

### Setup build tree and saves folder

D3RPC needs the setup's build tree and cannot compile before setup makes it. Setup
builds the game into `<data>/build` before any play start. A fresh PS4 setup also
makes `<data>/saves` in its hidden data pass. A Switch setup may not make `<data>/saves`.
When the setup build exists (`<data>/build/CMakeCache.txt`, `<data>/build/d3` or
`<data>/build/d3.exe`) but `<data>/saves` does not, the installer accepts the folder
and makes `<data>/saves` during a successful install (a dry run writes nothing). The
game accepts a save folder that holds only settings files before its first start, so
the overlay and the incremental build can run before the first start on both copies.

### Install tests

Both release zips carry `tools/install.sh`; the Windows zip also carries
`tools/install.ps1` and `tools/install.cmd`. `tests/install_test.sh` runs install, idempotent re-run, upgrade,
repair, uninstall, wrong version, bad checksum, missing paths, `--zip`, piped
uninstall, `--system windows`, broken manifests, a missing NSD3Recomp folder on
uninstall, local mod lines kept, a missing anchor stopping before any file change,
data auto-find on temporary copies, a finished setup without saves getting a
saves folder (a dry run does not write it), a build-only setup found from its `d3`
file, and uninstall not making a missing saves folder. `tests/overlay_test.py` covers manifest
validation, dry-run, conflict-before-write, updates, hash-checked uninstall and the
real release manifest. The docs give a one-line command for each system that
downloads the installer from the repository raw URL and the release from the
GitHub releases URL.

## License

D3RPC is **GPL-3.0-or-later**. It includes modified NSD3Recomp source files under
the same license. See [LICENSE](../LICENSE) for the full text. Both drop-in zips
include it with [NOTICE.txt](../NOTICE.txt), which also gives the terms for the
pictures in `assets/`. The bot in `bot/` has its own `LICENSE` and `NOTICE.txt`.

## Windows builds on Linux

The Windows zip cannot connect from a compatibility layer on Linux. The Windows code
opens `\\.\pipe\discord-ipc-N`, and a Discord program on Linux listens on a socket in
`/run/user/<uid>`. The two are not joined. On Linux use `D3RPC-linux.zip`, or add a
bridge between the Windows pipe and the Linux Discord socket.
