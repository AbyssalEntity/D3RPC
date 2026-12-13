# How D3RPC works

This page is for readers who want the detail. The [README](../README.md) has what you
need to install it.

## The five files

D3RPC replaces five files that NSD3Recomp already has. The folder layout is the same,
so the zips merge into an NSD3Recomp source tree.

| Path | What it does |
| --- | --- |
| `src/host/discord.cpp` | the connection to Discord: a named pipe on Windows, a socket on Linux |
| `src/host/presence_activity.h` | the text rules, the difficulty names and their keys, the mission-name guard |
| `src/mods/presence.cpp` | reads the area, act, class, level, Paragon, experience, party and difficulty from the game |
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

* it puts our files over NSD3Recomp's copies;
* it makes the small edits an older tree still needs, and skips an edit the tree
  already has;
* it checks that every game function our files name is still in that tree, so a
  renamed or removed function fails here instead of in someone's build;
* it writes only the files that differ, so the drop stays small.

`.github/workflows/update.yml` runs every morning: it takes the newest NSD3Recomp
release tag, syncs against it, runs the tests, compiles the Discord code for Linux
and Windows, and publishes a new release when `src/recomp` changed. Nothing is
published when nothing changed, and a broken edit stops at the compile check.

Run the same steps yourself. First prepare clean NSD3Recomp and game decomp source
folders in `upstream/` and `decomp/`:

```sh
python3 tools/sync.py --tree upstream     # writes src/recomp/
./tests/run.sh ./src/recomp               # the text and settings tests
./tools/compile-check.sh                  # compiles the Discord code (needs a compiler)
./tools/package.sh                        # dist/D3RPC-linux.zip, -windows.zip, -assets.zip
```

`tools/package.sh` builds the two drop-in zips one at a time. They hold the same files
but one: the Discord code is `src/recomp/src/host/discord.cpp` for Linux (a socket)
and `src/windows/host/discord.cpp` for Windows (the named pipe, with the Windows
fixes `src/windows/README.txt` lists). So the two zips have different checksums, and
each one fits the system it names. The workflow then copies the new zips into
`release/` and attaches them to the release.

## Tests

`tests/run.sh` runs 210 checks: line length and cut points (including multi-byte
characters and text cut mid-character), the mission-name guard, the difficulty names
and hovers for every number from -1 to 20, those names in ten languages, and the on/off
rule.

`tools/find-data.sh` prints the data folder it found, so `tools/check.sh` and
`tools/settings.sh` work with no path. `tools/settings.sh` changes the settings from a
terminal and keeps every other line of `mods.txt` as it is.

## Windows builds on Linux

The Windows zip cannot connect from a compatibility layer on Linux. The Windows code
opens `\\.\pipe\discord-ipc-N`, and a Discord program on Linux listens on a socket in
`/run/user/<uid>`. The two are not joined. On Linux use `D3RPC-linux.zip`, or add
a bridge between the Windows pipe and the Linux Discord socket.
