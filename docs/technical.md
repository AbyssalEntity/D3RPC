# How D3RPC works

This page is for readers who want the detail. The [README](../README.md) has what you
need to install it.

## The seven files

D3RPC replaces four files that NSD3Recomp already has, and adds three headers. The
folder layout is the same, so the zips merge into an NSD3Recomp source tree. On an older
NSD3Recomp without the Discord hooks, `tools/sync.py` also writes the small build-file
edits (`CMakeLists.txt`, `cmake/DecompSources.cmake`, `src/mods/dev.cpp`), and the zip
holds those too.

| Path | What it does |
| --- | --- |
| `src/host/discord.cpp` | the connection to Discord: a named pipe on Windows, a socket on Linux; it also starts the sheet's send |
| `src/host/presence_activity.h` | the text rules, the difficulty names and their keys, the mission-name guard |
| `src/mods/presence.cpp` | reads the area, act, class, level, Paragon, experience, party and difficulty from the game; builds the sheet |
| `src/host/sheet_json.h` | the sheet the bot's endpoint takes: the hero, four numbers and the 13 items, with its own test |
| `src/host/sheet_post.h` | the sheet's send: Discord's user id, the newest sheet, the HTTPS POST with the key |
| `src/host/mod_settings.cpp` | the settings reader: one rule for on and off |
| `src/compat/d3_mod_settings.h` | that rule in the header the game shares |

The Windows zip holds a second copy of `src/host/discord.cpp`: it is
`src/windows/host/discord.cpp` in this repository, the same protocol with the Windows-only
fixes (`src/windows/README.txt` explains each one). `tools/package.sh` puts it in place of
the first one when it builds the Windows zip.

`MANIFEST.txt` in each zip gives every file's size and SHA-256, and names the system the
zip is for. No other file in your NSD3Recomp folder is written, and no save file is read
or changed.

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
They appear in a world.

## Buttons on the card

`discord_button1` and `discord_button2` each read `Label | https://url`. The
host checks the label (1 to 32 bytes, no control bytes) and the URL (https
only, 9 to 512 bytes, no spaces, control bytes, quotes or backslashes), escapes
both, and puts up to two `{"label":...,"url":...}` objects in `buttons`. An
empty setting adds nothing. A wrong setting adds no button and writes one
`discord:` line to the log. The buttons are links: the card cannot run
anything on the computer.

Button 2 is the useful one: put the server invite there. The board shows with
`/board` once the bot is in the server, so it needs no button. Button 1 takes
a second link when there is one.

## The sheet for the bot

A Discord presence has no field for gear or stats, so the mod can also post a sheet to
the D3RPC board bot. `src/mods/presence.cpp` builds it at most every ten seconds, only
while a hero is loaded, and only when `sheet_url` and `sheet_key` are both set. It holds
the Discord user id from the READY frame (`sheet_post.h` reads it from Discord's answer),
the hero's name (`PlayerGetHeroName`), the character screen's Damage, Toughness and
Healing (`GetDPSValue`, `GetEHPValue`, `GetHealingValue`), the hero's main attribute,
and the 13 equipped items with their slots (`cgtPlayerInventorySlotsEquippedOnly`, then
`ACDInventoryGetItemInSlot` and `ItemGetDisplayName`). No item stats, affixes or tooltips
are read; nothing comes from a save file.

The host thread posts the JSON when it changes, and again every 60 to 90 seconds so the
bot, which keeps a sheet for five minutes, still has a live one. The request is `POST <sheet_url>`
with `X-Sheet-Key` and `Content-Type: application/json`; the response's status is all
that is read. A failure or a 5xx gets one more try five seconds later, because a free
FadeHost address sleeps when idle and its first request can be slow. The first success,
and the first failure, each write one `sheet:` line to the game log; a repeated failure
stays quiet until it works again.

With no `sheet_url`, no `sheet_key` or no Discord user id, `d3_sheet(NULL)` clears the
sheet and nothing is built or sent. The user id comes from the Discord program, so the
sheet also needs `discord = 1` and Discord running; without it, one `sheet:` line says
the sheet waits. A menus screen clears it too, so `/info` does not show the gear of a
hero that is no longer loaded.

The network code adds no link library or build edit. On Linux, `sheet_post.h` loads
the system TLS library with `dlopen` and checks the certificate and the host name; a
system without it logs one line and sends nothing. On Windows it loads the system HTTP
library. The address must be `https://` or `http://`; the public bot is HTTPS.

## The mission-name guard

The mission hover is text from the game, and the game sometimes has none, a broken
string, or one of its own error texts. D3RPC checks the name first and leaves it out
when it is empty, too long, not valid UTF-8, or a known game error text. No error text
can land on a profile.

## The difficulty medallions

All 20 difficulties have a picture cut from the game's own difficulty screen: the lit
panel, the skull and the game's own numeral. The file names are the keys above. The
application `962491557716566056` already holds them all.

## Settings

`saves/mods.txt` is read again within about a second, so a new value needs no restart.
Spaces around a value are ignored. A value of `1` means on; `0`, `off`, `false`, `-`
and an empty value mean off, in any letter case.

`discord_language` picks the difficulty's words: `de`, `fr`, `es`, `it`, `pl`, `ru`,
`ko`, `zh` (simplified) or `zh-TW`/`zh-Hant` (traditional). The words are the ones the
game's own picker shows; `en` or nothing is English, and a language with no words here
is English too. `diff_name_` and the picture's key set one name by hand and win over
the language: `diff_name_torment6`. So a wrong word costs one line, not a release.

## Never a hang

The game's thread only hands the text to the presence thread: it takes a mutex for a
few instructions and never waits for Discord. The presence thread has its own limits,
so a Discord program that stops answering cannot hold it:

* a connect waits 2 seconds, then gives up and tries again on the next round;
* a send and a read each wait 5 seconds (Windows: `PeekNamedPipe` with the same limit);
* a failed or late update is dropped, never queued, and the loop connects again after
  15 seconds;
* at most one `SET_ACTIVITY` goes every 15 seconds, well inside Discord's limit.

`tests/fake-discord.py` is a stand-in Discord. `--stall` accepts the connection and
never answers; with it, the game kept drawing 165 frames a second and its log said the
handshake got no answer, one try every 15 seconds. Put its socket in `/tmp`: the game
looks in `XDG_RUNTIME_DIR` first, then `TMPDIR`, `TMP`, `TEMP` and `/tmp`. Do not point
`XDG_RUNTIME_DIR` at a test folder; the game needs the real one for its display.

`tests/wire_test.sh` sends one presence through the real host to that stand-in and reads
the JSON back, so a picture key or a language's words can be checked without the game.

## Pictures for your own Discord application

The pictures are in `D3RPC-assets.zip`, at the top of the zip, each under the key of
its own file name. You need them only if you make your own application in Discord: upload each file under its key, set
`game-1024.jpg` as the App Icon, then put your application's id in `discord_app`.
The icon beside your name in a voice channel is that application's icon; the game
cannot change it.

## Following NSD3Recomp

`tools/sync.py` builds the drop from an NSD3Recomp source tree:

* it puts our seven files over NSD3Recomp's copies;
* it makes the small edits an older tree still needs, and skips an edit the tree
  already has;
* it checks that every game function our files name is still in that tree, so a
  renamed or removed function fails here instead of in someone's build;
* it writes only the files that differ, so the drop stays small.

`.github/workflows/update.yml` runs every morning: it takes the newest NSD3Recomp
release tag, syncs against it, runs the tests, compiles the Discord code for Linux
and Windows (the Windows compiler is required there), checks both release zips, and
publishes a new release when NSD3Recomp is new or `src/recomp` / `src/windows`
changed. A new NSD3Recomp release starts at `<version>-1`; another release for the
same NSD3Recomp adds one to the last number. Nothing is published when nothing
changed, and a broken edit stops at the compile or package check. A change to the
docs, settings or tools alone does not start a release; run the workflow by hand
with force for that. If a run commits the new files but the release is missing or
incomplete, the next run publishes those files again.

Each release is titled `D3RPC build <version> for NSD3Recomp <tag>`. Its notes say
which NSD3Recomp version it goes with, how to use the zip, and a short changes list.
The full install steps stay in `README.txt` and `README.md`.

Run the same steps yourself. First prepare clean NSD3Recomp and game decomp source
folders in `upstream/` and `decomp/`:

```sh
python3 tools/sync.py --tree upstream     # writes src/recomp/
./tests/run.sh ./src/recomp               # the text, settings and sheet tests
./tests/sheet_send_test.sh                # the sheet's HTTPS send, with no bot needed
./tools/compile-check.sh                  # compiles the Discord code (needs a compiler)
./tests/package_test.sh                   # builds both zips and checks them
./tools/package.sh                        # dist/D3RPC-linux.zip, -windows.zip, -assets.zip
```

`tools/package.sh` builds the two drop-in zips one at a time. They hold the same files
but one: the Discord code is `src/recomp/src/host/discord.cpp` for Linux (a socket)
and `src/windows/host/discord.cpp` for Windows (the named pipe, with the Windows
fixes `src/windows/README.txt` lists). So the two zips have different checksums, and
each one fits the system it names. The workflow then copies the new zips into
`release/` and attaches them to the release.

## Tests

`tests/run.sh` runs 249 checks: line length and cut points (including multi-byte
characters and text cut mid-character), the mission-name guard, the difficulty names
and hovers for every number from -1 to 20, those names in ten languages, and the on/off
rule. The sheet test builds the exact JSON the bot's endpoint takes, a full set of
thirteen items, escaped and broken names, numbers over the bot's limit, and the end of
the buffer.

`tests/sheet_send_test.sh` sends that sheet through the real host code to a local HTTPS
server with a certificate for `localhost`: one request, with the key and the 13-item
body; then the same client with only the address, and with only the key, sends nothing.
It also checks the address parser, the status reader and the READY user id. The wire
test (`tests/wire_test.sh`) also checks that the user id from the stand-in Discord's
READY frame reaches the sheet code, that both button settings arrive as `buttons` in
order, that button 2 alone arrives as one button, and that a button URL that is not
https adds no button.

`tests/package_test.sh` builds the Linux and Windows zips in a temporary folder and
checks that each holds its own system's `discord.cpp` and every file of the drop, with
correct manifests and `SHA256SUMS.txt`.

`tools/find-data.sh` prints the data folder it found, so `tools/check.sh` and
`tools/settings.sh` work with no path. `tools/settings.sh` changes the settings from a
terminal and keeps every other line of `mods.txt` as it is.

## Windows builds on Linux

The Windows zip cannot connect from a compatibility layer on Linux. The Windows code
opens `\\.\pipe\discord-ipc-N`, and a Discord program on Linux listens on a socket in
`/run/user/<uid>`. The two are not joined. On Linux use `D3RPC-linux.zip`, or add
a bridge between the Windows pipe and the Linux Discord socket.
