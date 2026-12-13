# D3RPC

A custom Discord Rich Presence for **Diablo III (PS4)** running on
**NSD3Recomp**.

D3RPC does one thing: it changes what Discord shows on your profile while the game
runs. It does not change the game. It adds no items, cheats, levels or settings, and
it writes no save data. With Discord closed, the game plays exactly as it did.

Plain NSD3Recomp already shows a small presence: class, level and players. D3RPC
turns it into this:

```
The Forsaken Nave · Act 1
Necro · LVL 16 · Paragon 12
[ 36 of 100 ]                 <- experience in this level, or 2 of 4 players in a party

large picture  the game icon          hover: the mission here (bounty, or the quest)
small picture  the difficulty's art    hover: Torment VI
```

All 20 difficulties have their own medallion, cut from the game's own screen. The
mission hover is guarded: a quest name that is empty, broken, or one of the game's
error texts is left out, so no error text can land on a profile.

## Download

| File | Use |
| --- | --- |
| [`D3RPC-linux-0.4.57-1.zip`](release/D3RPC-linux-0.4.57-1.zip) | NSD3Recomp that you build on Linux or macOS |
| [`D3RPC-windows-0.4.57-1.zip`](release/D3RPC-windows-0.4.57-1.zip) | NSD3Recomp that you build on Windows |
| [`D3RPC-assets.zip`](release/D3RPC-assets.zip) | the pictures only, for your own Discord application |

These links point at the `release/` folder of the `v0.4.57-1` tag. This first release has
no files attached to its page; use the links above. Every later release gets the same
three files attached by the workflow.

## Before you install: the game must work first

D3RPC is a small change to NSD3Recomp's source. It cannot make a broken install
work. Do this first, and check it:

1. **NSD3Recomp 0.4.57**, from its
   release files, unpacked into a
   folder. Its zip holds the toolchain, so you need nothing else to build.
2. **Your own copy of the game**, which NSD3Recomp needs for setup and for play:
   the PS4 folder `CUSA00242` (or `CUSA00243`, `CUSA00433`, `CUSA00434`), or the
   Switch `.nup`. NSD3Recomp has no game files of its own. D3RPC was tested with the
   PS4 copy.
3. **A finished NSD3Recomp setup**: the release's own setup must have run once, so the
   folder `<data folder>/saves` exists. That folder is where the game reads
   `mods.txt`. `<data folder>` is `recompdata` beside the launcher
   (`NSD3Recomp.exe` or `NSD3Recomp.sh`), unless you started the setup with
   `--data=<folder>`; it holds `saves/` and `logs/`.
4. **Free space**: about 40 GB for the setup, and the build on top of that.
5. **The Discord program** running on the same
   computer, signed in to your account.

Check before you start: start NSD3Recomp and load a hero. If that does not work,
D3RPC will not work either. Fix NSD3Recomp first.

The five files D3RPC replaces all exist in every NSD3Recomp 0.4.57 source tree:
`src/host/discord.cpp`, `src/host/presence_activity.h`, `src/host/mod_settings.cpp`,
`src/mods/presence.cpp` and `src/compat/d3_mod_settings.h`.

## Install

1. **Download the zip for your system** with the links in the `v0.4.57-1` release
   notes, or from the `release/` folder of this repository:
   `D3RPC-linux-0.4.57-1.zip` for Linux or macOS, `D3RPC-windows-0.4.57-1.zip` for
   Windows. Both hold the same files; the name only tells you which system it is for.
   `SHA256SUMS.txt` has their checksums.
2. **Unpack the zip.** You get one folder, `D3RPC`, with `README.txt`,
   `MANIFEST.txt`, `settings` and `src`.
3. **Copy the `src` folder onto your NSD3Recomp folder.** Windows: choose
   "Replace the files in the destination". Linux or macOS: merge, then replace.
   The layout is the same, so the folders join, and only the five files above change.
   Nothing else in your NSD3Recomp folder is touched.
4. **Build NSD3Recomp again**, the way you built it before. If your setup is already
   finished, this is only the build step, not the 40 GB setup again.
5. **Add the four lines of `settings/mods.txt`** to `<data folder>/saves/mods.txt`.
   Keep the lines that are already there.
6. **Start the game.** Load a hero, enter a world and pick a difficulty. Wait about
   15 seconds.
7. **Open your own profile in Discord.** It shows the area and act, your class, level
   and Paragon, the bar, the large picture and the difficulty medallion.

In the menus there is no difficulty, so the small picture is empty there. That is by
design; it appears in a world.

## Settings

Add these to `<data folder>/saves/mods.txt`:

| Line | Meaning |
| --- | --- |
| `discord = 1` | on. `0`, `off` or `false` turn it off |
| `discord_app = 962491557716566056` | the Discord application the presence shows under |
| `discord_image = game` | the large picture's key |
| `discord_act_images = 0` | `1`: show the act's art (`act1`..`act5`) or `rift` instead of the game icon |

The game reads the file again within about a second, so a new value needs no
restart. Spaces around a value are ignored, and `off`, `false`, `-`, `0` and an empty
value all mean off.

## What D3RPC writes

| Path | What it is |
| --- | --- |
| `src/recomp/src/host/discord.cpp` | the Discord connection: named pipe on Windows, socket on Linux and macOS |
| `src/recomp/src/host/presence_activity.h` | the text rules, the difficulty names and keys, the mission-name guard |
| `src/recomp/src/mods/presence.cpp` | what the profile says, read from the game |
| `src/recomp/src/host/mod_settings.cpp` | one rule for reading on/off settings |
| `src/recomp/src/compat/d3_mod_settings.h` | that rule, in the header the game shares |

`MANIFEST.txt` in the zip gives each file's size and SHA-256. Nothing else in your
NSD3Recomp folder is written, and no save file is read or changed.

## About the files

The two drop-in zips hold the same five files, so they have the same checksum. The
code talks through a named pipe on Windows and through a socket on Linux, so one set
of files serves both. The names tell you which system each zip is for.

`D3RPC-assets.zip` is optional. The application `962491557716566056` already holds
every picture, so you do not need it to use D3RPC. The pictures sit at the top of
that zip, each under the key of its own file name.

## If it does not work

- **No presence at all.** Is the Discord program open and signed in? Look in
  `<data folder>/logs/d3.log` for the line `discord: connected`. The line
  `Discord isn't running (or has no IPC socket); trying again every 15 seconds` means
  the game cannot reach Discord.
- **The Windows zip on Linux.** The game runs, but the presence cannot
  connect: the Windows code opens a named pipe, and a Discord program on Linux listens
  on a socket. The two are not joined. Use the Linux zip instead, or add a bridge
  between the Windows pipe and the Linux Discord socket.
- **No small picture.** The key on the Discord application must be exactly the file
  name, for example `diff_torment6`. Press Ctrl+R in Discord to drop its picture cache.
- **No difficulty in the menus.** That is right. Be in a world.
- **The build fails after the drop.** The five files must match NSD3Recomp 0.4.57.
  Take the zip from this release, or run `tools/sync.py` against the release you use.
- **A quick check of the settings and the log.** `./tools/check.sh <data folder>`
  prints the settings it finds, the picture key each name needs, and the last
  `discord:` lines of the game log.

## The pictures, for your own Discord application

The pictures are in `D3RPC-assets.zip`, not in the drop-in zips. You only need them
if you make your own application in Discord: upload each file under the key of the
same name (`diff_normal`, `diff_torment1` .. `diff_torment16`, `game`, `act1` ..
`act5`), set `game-1024.jpg` as the App Icon, then put your application's id in
`discord_app`. The voice-channel icon beside your name is the application's icon; the
game cannot change it.

## How it follows NSD3Recomp

`tools/sync.py` builds the drop-in from an NSD3Recomp source tree:

* it puts our files over NSD3Recomp's copies;
* it makes the small edits an older tree still needs, and skips an edit the tree
  already has;
* it checks that every game function our files name is still in that tree, so a
  renamed or removed function fails here instead of in someone's build;
* it writes only the files that differ.

`.github/workflows/update.yml` runs every morning: it takes the newest NSD3Recomp
release tag, syncs against it, runs the tests, and publishes a new release with the
three zips when anything changed. Nothing is published when nothing changed.

Run the same steps yourself. First prepare clean NSD3Recomp and game decomp source
folders in `upstream/` and `decomp/`:

```sh
python3 tools/sync.py --tree upstream     # writes src/recomp/
./tests/run.sh ./src/recomp               # 142 checks
./tools/package.sh                        # dist/D3RPC-linux-<version>.zip and the rest
```

## Tests

`tests/run.sh` runs 142 checks: line length and cut points (including multi-byte
characters and text cut mid-character), the mission-name guard (30 cases), the
difficulty names and hovers for every number from -1 to 20, and the on/off rule
(`false`, `FALSE`, ` false `, `off`, `0`, `-`, empty, and near-misses such as
`falsey`).

**Proven on NSD3Recomp 0.4.57:**

* **Linux build:** the drop was put on a clean 0.4.57 release and built with the
  release's own toolchain (1864 targets, 14 minutes). The game started and connected
  to a stand-in for Discord's socket, shook hands as application
  `962491557716566056`, and sent
  `{"cmd":"SET_ACTIVITY","args":{"activity":{"details":"In the menus","assets":{"large_image":"game"}}}}`.
  In the menus there is no difficulty, so no small picture: that is by design. The
  in-world lines were checked by the author on their own build.
* **Windows build on Linux with a compatibility layer:** the setup, the build (51 minutes,
  `d3.exe` 258 MB) and the game all worked; the title screen was drawn. The presence
  could not connect, for the reason in "If it does not work". On a Windows system the
  same code reaches Discord through the named pipe.

## Licence

D3RPC changes NSD3Recomp's source, so it is **GPL-3.0-or-later**, the same licence.
The pictures are cut from screens of the author's own copy of the game for their own
Discord profile. Do not sell them.
