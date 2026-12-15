# D3RPC

A custom Discord Rich Presence for **Diablo III** on
**NSD3Recomp**.

It changes what Discord shows on your profile while the game runs. Nothing else: no
items, no cheats, no levels, no settings, no save files. With Discord closed, the game
plays as before.

In the story it shows the place you are in:

```
The Forsaken Nave · Act 1
Necro · LVL 16 · Paragon 12
[ 36 of 100 ]                 <- experience in this level

large picture  the game icon          hover: the mission here (bounty, or the quest)
small picture  the difficulty's art    hover: Torment VI
```

In a rift it shows the rift, because that is what you are doing:

```
Greater Rift 87
Necro · LVL 70 · Paragon 812 · HC
[ 63 of 100 ]                 <- the rift's progress; in a party, 2 of 4 players
```

The bar is one number: the players in a party, else the rift's progress, else this
level's experience. At 70 alone it is empty, because the Paragon bar barely moves.

All 20 difficulties have their own medallion, cut from the game's own screen.

## What you need

1. **NSD3Recomp**, from its
   release files, unpacked into a
   folder. Its zip holds the toolchain, so you need nothing else to build.
2. **Your own copy of the game**, which NSD3Recomp needs for setup and for play: the
   PS4 folder `CUSA00242` (or `CUSA00243`, `CUSA00433`, `CUSA00434`), or the Switch
   `.nup`. NSD3Recomp has no game files of its own.
3. **A finished NSD3Recomp setup**, so the folder `<data folder>/saves` exists. The
   data folder is `recompdata` beside the launcher (`NSD3Recomp.exe` or
   `NSD3Recomp.sh`), unless the setup was started with `--data=<folder>`.
4. **About 40 GB free** for the setup, plus the build.
5. **The Discord program** open and signed in
   on the same computer.

Start NSD3Recomp and load a hero before you add D3RPC. If that does not work, fix it
first: D3RPC cannot make a broken install work.

## Install

1. **Download the zip for your system**: [`D3RPC-linux.zip`](release/D3RPC-linux.zip)
   for Linux, or [`D3RPC-windows.zip`](release/D3RPC-windows.zip) for
   Windows. Each holds the Discord code for its own system; all other files are
   the same. They are also on the
   [releases page](https://github.com/AbyssalEntity/D3RPC/releases);
   [`SHA256SUMS.txt`](release/SHA256SUMS.txt) has the checksums.
2. **Unpack it.** You get one folder, `D3RPC`, with `README.txt`, `MANIFEST.txt`,
   `settings`, `src` and `tools`.
3. **Copy the `src` folder onto your NSD3Recomp folder.** Windows: "Replace the files
   in the destination". Linux: merge, then replace. If the zip also holds a
   `CMakeLists.txt` or a `cmake` folder, copy those too. The drop replaces the Discord
   files NSD3Recomp has and adds the new headers; nothing else in your NSD3Recomp
   folder is touched.
4. **Build NSD3Recomp again**, the way you built it before. If your setup is finished,
   this is only the build step.
5. **Add the four lines of `settings/mods.txt`** to `<data folder>/saves/mods.txt`.
   Keep the lines that are already there. The two sheet lines are optional; use
   them only with the D3RPC board bot.
6. **Start the game.** Load a hero, enter a world and pick a difficulty. Wait about
   15 seconds.
7. **Open your own profile in Discord.**

## Settings

| Line in `saves/mods.txt` | Meaning |
| --- | --- |
| `discord = 1` | on. `0`, `off` or `false` turn it off |
| `discord_app = 962491557716566056` | the Discord application the presence shows under |
| `discord_image = game` | the large picture's key |
| `discord_act_images = 0` | `1`: show the act's art (`act1`..`act5`) or `rift` instead |
| `discord_language = de` | the difficulty's name's language. Leave it out for English |
| `diff_name_torment6 = ...` | one difficulty's name, set by hand. It wins over the language |
| `sheet_url = https://.../sheet` | the D3RPC board bot's endpoint. Leave it out to send nothing |
| `sheet_key = ...` | the key the bot checks (`BOARD_SHEET_KEY`). Both sheet lines are needed |
| `discord_button2 = ...` | optional button on the profile card: the server invite. The useful one |
| `discord_button1 = ...` | optional second button |

The game reads the file again within about a second, so a new value needs no restart.

**The difficulty's name in your language.** Set `discord_language` to `de`, `fr`, `es`,
`it`, `pl`, `ru`, `ko`, `zh` or `zh-TW`. The small picture's hover then says `Qual VI`,
`Tourment VI` or `Мучение VI`, as the game's own difficulty picker says it there. To
change one name only, add `diff_name_` and the picture's key after it:
`diff_name_torment6 = Nightmare`. A name set there is used as it is.

**The sheet for the bot.** With `sheet_url` and `sheet_key` both set, the game posts the
loaded hero's name, the character screen's Damage, Toughness and Healing, the main stat,
and the names of the 13 equipped items to that endpoint, with the key in `X-Sheet-Key`.
Discord's `/info` then shows them. It posts when the sheet changes and again every 60
to 90 seconds; the bot keeps one for five minutes. With either line missing, nothing is
built and nothing leaves the computer for it. It needs `discord = 1` and the Discord
program running, because the sheet is keyed by the user id Discord gives the game. It
reads no save file, and sends no item stats or tooltips. Linux needs the system TLS
library at run time; Windows uses the system HTTP library.

**Buttons on the card.** `discord_button2` is the useful one: set it to `Label | https://url`
for your server invite (the label is 1 to 32 characters, the URL starts with `https://` and
is at most 512 characters). The board shows with `/board` once the bot is in the server, so
it needs no button. `discord_button1` takes a second link if you want one. A wrong line adds
no button, and the game log says so once. The buttons are links only: the card cannot run
anything on the computer.

## If it does not work

- **No presence at all.** Is Discord open and signed in? The game log
  (`<data folder>/logs/d3.log`) must say `discord: connected`. The line
  `Discord isn't running (or has no IPC socket)` means the game cannot reach Discord.
- **The Windows zip on Linux.** The game runs, but the presence cannot
  connect: a Windows named pipe and a Linux socket do not meet. Use the Linux zip.
- **The build fails.** The files must match your NSD3Recomp source. Take the zip
  from the newest release, or run `tools/sync.py` against the release you use.
- **`/info` shows no gear.** Are `sheet_url` and `sheet_key` both set in `mods.txt`?
  The game log must say `sheet: posted the sheet (HTTP 200)`. The line `the endpoint
  answered HTTP 403` means `sheet_key` is not the bot's `BOARD_SHEET_KEY`.
- **A quick check.** `./tools/check.sh` finds your data folder and prints your settings,
  the picture key each name needs, the last `discord:` lines of the log, and whether the
  Discord program is open. Give it the folder as a path if it picks the wrong one.
- **Changing the settings without the game.** `./tools/settings.sh` shows a menu;
  `./tools/settings.sh list`, `get discord`, `set discord_image=game` and
  `unset discord_image` do one thing each. It keeps every other line as it is.
- **Where is my data folder?** `./tools/find-data.sh` prints the one it found, and
  lists the others when there are several.

## More detail

[`docs/technical.md`](docs/technical.md) explains each file, the keys sent to
Discord, the mission-name guard, the pictures, and how the drop follows new
NSD3Recomp releases.

## Licence

D3RPC changes NSD3Recomp's source, so it is **GPL-3.0-or-later**, the same licence.
The pictures are cut from screens of the author's own copy of the game for their own
Discord profile. Do not sell them.
