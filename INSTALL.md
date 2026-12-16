# Installing D3RPC

D3RPC is a custom Discord Rich Presence drop-in for **Diablo III** on
**NSD3Recomp**. It changes what Discord
shows on your profile while the game runs. It does not change items, cheats, levels,
settings or save files. With Discord closed, the game plays as before.

For the project overview, see [README.md](README.md). For how it works, see
[docs/technical.md](docs/technical.md).

## What you need

1. **NSD3Recomp**, from its
   release files, unpacked into a
   folder. Its zip holds the toolchain, so you need nothing else to build.
2. **Your own copy of the game**, which NSD3Recomp needs for setup and play: the PS4
   folder `CUSA00242` (or `CUSA00243`, `CUSA00433`, `CUSA00434`), or the Switch `.nup`.
   NSD3Recomp has no game files of its own.
3. **A finished NSD3Recomp setup**, so the folder `<data folder>/saves` exists. The data
   folder is `recompdata` beside the launcher (`NSD3Recomp.exe` or `NSD3Recomp.sh`),
   unless the setup was started with `--data=<folder>`.
4. **About 40 GB free** for the setup, plus the build.
5. **Discord** open and signed in on the same computer.

Start NSD3Recomp and load a hero before you add D3RPC. If that does not work, fix it
first: D3RPC cannot make a broken install work.

## Download

Download the files from the
[D3RPC releases page](https://github.com/AbyssalEntity/D3RPC/releases). Pick the
release titled `D3RPC for NSD3Recomp <version>` for the NSD3Recomp version you have;
its notes link to that NSD3Recomp release. Older releases keep their older titles:

| File | Use |
| --- | --- |
| `D3RPC-linux.zip` | NSD3Recomp built on Linux |
| `D3RPC-windows.zip` | NSD3Recomp built on Windows |
| `D3RPC-assets.zip` | pictures and their notice; needed only for your own Discord application |
| `SHA256SUMS.txt` | checksums for the other files |

Both drop-in zips also hold `LICENSE`, `NOTICE.txt` and `VERSION`;
`D3RPC-assets.zip` holds `NOTICE.txt` with the pictures. Check the checksums if
you want to be sure the download is complete. On Linux, put the release files in one folder and run
`sha256sum -c SHA256SUMS.txt`. On Windows, you can compare the output of
`certutil -hashfile D3RPC-windows.zip SHA256` with the matching line in
`SHA256SUMS.txt`.

## Install

1. **Unpack the zip for your system.** You get one folder named `D3RPC`, with
   `README.txt`, `LICENSE`, `NOTICE.txt`, `MANIFEST.txt`, `VERSION`, `settings`,
   `src` and `tools`.
2. **Copy the `src` folder onto your NSD3Recomp folder.** If the zip also holds a
   `CMakeLists.txt` or a `cmake` folder, copy those too. On Windows, choose
   "Replace the files in the destination". On Linux, merge and replace.
   The drop replaces the Discord files NSD3Recomp has, adds the new headers and
   adds the **Mods > D3RPC** page to the two shared options files. Nothing else in
   your NSD3Recomp folder is touched. If another mod changes `src/mods/mod_rows.h`
   or `src/mods/options_page.inc`, use the installer below: it inserts only the
   D3RPC additions and keeps the other mod's changes.
3. **Build NSD3Recomp again**, the way you built it before. If your setup is already
   finished, this is only the build step.
4. **Add the settings lines** from `settings/mods.txt` to
   `<data folder>/saves/mods.txt`. Keep the lines that are already there. The two
   sheet lines are optional; use them only with the D3RPC board bot.
5. **Start the game.** Load a hero, enter a world and pick a difficulty. Wait about
   15 seconds, then open your own profile in Discord. The mod rechecks Discord every
   15 minutes, so a card that stops updating comes back by itself.

The Discord side is already done. The application `962491557716566056` holds every
picture, so you do not need to touch the Discord developer page unless you want to
use your own application.

### One-line installer

The one-line commands download the installer and the latest D3RPC release from
GitHub. They install D3RPC into your NSD3Recomp folder, back up the files they
replace, check the release checksums and add the missing settings lines to
`saves/mods.txt`. Run them from the NSD3Recomp folder or from the folder that
holds it. If the installer finds several NSD3Recomp or data folders, it stops and
says which folders it found.

On Linux:

```sh
curl -fsSL https://raw.githubusercontent.com/AbyssalEntity/D3RPC/main/tools/install.sh | bash -s -- install
```

On Windows, open Command Prompt or PowerShell and run:

```bat
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm 'https://raw.githubusercontent.com/AbyssalEntity/D3RPC/main/tools/install.ps1' | iex"
```

Add `--recomp /path/to/NSD3Recomp --data /path/to/data` on Linux, or `-Recomp
C:\path\to\NSD3Recomp -Data C:\path\to\data` on Windows, if the folders are not
found. To pass options on Windows, download `tools/install.ps1` and run it
directly. For `src/mods/mod_rows.h` and `src/mods/options_page.inc`, the installer
inserts only the D3RPC additions into your existing files, so another mod's
changes in them stay. If a hook point is missing, it stops with an error before
changing any file. Use `repair` to restore the drop files and `uninstall` to put
the original NSD3Recomp files back. The installer keeps its backup and the
release files in `<data>/d3rpc-installer/`. It never changes save files; it only
adds missing D3RPC lines to `saves/mods.txt`. Rebuild NSD3Recomp after installing
or uninstalling. Windows has `tools/install.ps1` with the same actions. Both
release zips include `tools/install.sh`; the Windows zip also includes
`tools/install.ps1`, so repair and uninstall work offline. Both one-line commands
need the repository and its releases to be public; until then use `--release-dir`
with the downloaded release files.

## Settings

The in-game **Mods > D3RPC** page changes Discord presence, ACT and Rift images,
Large picture and Difficulty language. The sheet, buttons and `discord_app` stay in
`saves/mods.txt`.

Add or change these lines in `<data folder>/saves/mods.txt`. Keep other lines in that
file as they are.

| Line | Meaning |
| --- | --- |
| `discord = 1` | Presence on. Empty, `0`, `-`, `off` or `false` turns it off (any letter case). |
| `discord_app = 962491557716566056` | The Discord application the presence shows under. |
| `discord_image = game` | The large picture's key. |
| `discord_act_images = 0` | `1` shows the act's art (`act1`..`act5`) or `rift` instead. |
| `discord_language = de` | The difficulty name's language. Leave it out for English. |
| `diff_name_torment6 = ...` | One difficulty's name set by hand. It wins over the language. |
| `sheet_url = https://.../sheet` | The D3RPC board bot's sheet endpoint. Leave it out to send nothing. |
| `sheet_key = ...` | The key the bot checks (`BOARD_SHEET_KEY`). Both sheet lines are needed. |
| `discord_button2 = Join \| https://...` | Optional card button: the server invite. This is the useful one. |
| `discord_button1 = ... \| https://...` | Optional second card button. |

The game reads `mods.txt` again within about a second, so a new value needs no
restart. Spaces around a value are ignored. For on/off settings, empty, `0`, `-`,
`off` and `false` mean off in any letter case; any other value means on.

### Difficulty name in your language

Set `discord_language` to `de`, `fr`, `es`, `it`, `pl`, `ru`, `ko`, `zh` or `zh-TW`.
The small picture's hover then says the difficulty name as the game's own picker
shows it, for example `Qual VI`, `Tourment VI` or `Мучение VI`. Leave it out for
English.

To change one name only, add `diff_name_` and the picture's key after it:
`diff_name_torment6 = Nightmare`. A name set there is used as it is.

### The sheet for the bot

With `sheet_url` and `sheet_key` both set, the game posts the loaded hero's name, the
character screen's Damage, Toughness and Healing, the main stat, and the names of
the 13 equipped items to your bot. It also sends optional sheet v2 data: class,
level, Paragon, Hardcore, season, play time, gold and blood shards, this session's
monster, elite and gold counts, party names (sent, but `/player` does not show
them), character-sheet stats, the six active skills with runes and four passives,
and each item's quality, ancient and primal flags. The request is
`POST <sheet_url>` with the key in the `X-Sheet-Key` header. Discord's `/player`
then shows the stats, skills, progress and gear marks.

The current bot reads sheet v1, v2 and later v2-compatible versions. A later
version keeps the v2 field names and meanings and adds optional fields, which
the bot ignores, so a future mod release does not need a new bot. An old bot
refuses v2; with an old bot, update the bot before this mod. The body is at most
16 KB. Hero deaths are not sent yet.

It posts when the sheet changes and again every 60 to 90 seconds. The bot keeps one
for five minutes. With either line missing, nothing is built and nothing leaves the
computer for it. It needs `discord = 1` and the Discord program running, because the
sheet is keyed by the user id Discord gives the game. It reads no save file and
sends no item stats or tooltips. Linux needs the system TLS library at run time;
Windows uses the system HTTP library.

### Buttons on the card

`discord_button1` and `discord_button2` add up to two buttons under the presence.
Each line is `Label | https://url`. The label is 1 to 32 characters. The URL must
start with `https://` and is at most 512 characters. An empty or wrong line adds no
button, and the game log says so once. The buttons are links only: the card cannot
run anything on the computer.

Button 2 is the useful one: put the server invite there. The board shows with
`/board` once the bot is in the server, so it needs no button.

## Will this get me banned?

No. D3RPC does not change saves, items, levels, game files or the game's network.
It adds the Discord code and the **Mods > D3RPC** page, with only small additions to
NSD3Recomp's options files, and changes only the Discord card. Discord controls
activity sharing; the mod cannot share a card for someone who has it off.

## Helper tools

The zip holds four helper tools in `tools/`. One shared Python 3 file,
`tools/d3rpc.py`, does the work; the `.sh` files are thin wrappers for Linux
and the `.cmd` files are thin wrappers for Windows. They need Python 3: on
Linux use `python3` (or set `D3RPC_PYTHON`), and on Windows the wrappers use
the NSD3Recomp toolchain's `toolchain\python\python.exe` (or `python` on
PATH). Run them from the unpacked D3RPC folder; give the data folder as a
path if they pick the wrong one.

- **`tools/check.sh`** (Windows: `tools\check.cmd`) finds your data folder and
  prints your settings, the picture
  key each name needs, the last `discord:` and `sheet:` lines of the log, and whether
  the Discord program is open. Give it the data folder as a path if it picks the
  wrong one. You can also give the NSD3Recomp folder as a second path to list the
  ten drop files and their short checksums.
- **`tools/doctor.sh`** (Windows: `tools\doctor.cmd`) prints one support
  report: the data folder, settings with
  `sheet_key` hidden, the last log lines, the Discord socket state, a check of the
  log's last Discord state with a `Fix:` line when the game could not connect, and
  the drop files when you give the NSD3Recomp folder. Paste it in an issue; remove
  any bot token or secret first.
- **`tools/settings.sh`** (Windows: `tools\settings.cmd`) shows a menu when run
  with no arguments. It also takes
  `list`, `get <name>`, `set <name>=<value>` and `unset <name>`. It keeps every other
  line of `mods.txt` as it is.
- **`tools/find-data.sh`** (Windows: `tools\find-data.cmd`) prints the data
  folder it found and lists the others when there are several.

Examples (Linux):

```sh
./tools/check.sh
./tools/doctor.sh
./tools/doctor.sh /path/to/data /path/to/NSD3Recomp
./tools/find-data.sh
./tools/settings.sh list
./tools/settings.sh get discord
./tools/settings.sh set discord_image=game
./tools/settings.sh unset discord_image
```

Examples (Windows, in Command Prompt; run from the unpacked D3RPC folder, or
put the D3RPC folder inside the NSD3Recomp folder so the wrappers find
`toolchain\python\python.exe`):

```bat
tools\check.cmd
tools\doctor.cmd
tools\doctor.cmd C:\path\to\recompdata C:\path\to\NSD3Recomp
tools\find-data.cmd
tools\settings.cmd list
tools\settings.cmd get discord
tools\settings.cmd set discord_image=game
tools\settings.cmd unset discord_image
```

If Python is not found, set `D3RPC_PYTHON` to a Python 3 executable, or run
the tool directly with the NSD3Recomp toolchain:
`toolchain\python\python.exe path\to\D3RPC\tools\d3rpc.py check`.

## If it does not work

First run `./tools/doctor.sh` (Windows: `tools\doctor.cmd`) and read its
`RESULT:` line. The report hides `sheet_key`; still remove any bot token or
secret before you post it in an issue.

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| No presence at all | Discord is closed, not signed in, or the game cannot reach its socket | Open Discord, sign in, then start the game. The log must say `discord: connected`. A `discord: cannot connect:` line says why (no socket, refused, taken, empty, or the handshake); run `./tools/doctor.sh` (Windows: `tools\doctor.cmd`) and read its `Fix:` line. |
| The card stops updating | Discord stayed open but stopped showing the card | Wait up to 15 minutes: the mod rechecks Discord and sends the card again. If it still does not show, check Activity Sharing below. |
| The Windows zip on Linux | A Windows named pipe cannot reach a Linux Discord socket | Use `D3RPC-linux.zip`. |
| The build fails | The drop files do not match your NSD3Recomp source | Use the zip from the newest release, copy its `src` folder again, and rebuild. |
| `/player` shows no gear | `sheet_url` or `sheet_key` is missing or wrong, or the mod has no Discord user id | Set both sheet lines in `mods.txt`. The log says `sheet: sheet is off` when either is missing and `sheet: posted the sheet (HTTP 200)` when it works. HTTP 403 means the key does not match the bot's `BOARD_SHEET_KEY`. |
| The bot cannot see a card | Discord activity sharing is off for the server | In Discord, open User Settings -> Activity Sharing, turn on "Share my activity", and use "Friends & All Servers". In a large server, also check the server's Privacy Settings -> Activity Status. |
| A button does not show | The line is not `Label \| https://url`, or the URL is not HTTPS | Fix the line in `mods.txt`; a wrong line adds no button and the log says so once. |
| Need a report for an issue | You need one file with the facts | Run `./tools/doctor.sh` (Windows: `tools\doctor.cmd`; add the data folder and NSD3Recomp folder when it cannot find them) and paste the report. Hide `sheet_key` and any bot token. |

## Pictures for your own Discord application

The default application `962491557716566056` already holds every picture. You need
`D3RPC-assets.zip` only if you make your own application in Discord. The optional board bot's source is
in `bot/` in the repository; build its deploy file locally with `bot/build.sh`.

The zip holds WebP pictures at the top level. Upload each file under the key that is
its file name without `.webp`:

- `game.webp` -> key `game`
- `diff_normal.webp`, `diff_hard.webp`, `diff_expert.webp`, `diff_master.webp`
  -> keys of the same names
- `diff_torment1.webp` .. `diff_torment16.webp` -> keys of the same names
- `act1.webp` .. `act5.webp` -> keys `act1` .. `act5` (only if
  `discord_act_images = 1`)
- `game-1024.webp` -> upload as the App Icon under General Information
- `difficulty-sheet.webp` -> reference sheet only; do not upload it

Then put your application's id in `discord_app` in `saves/mods.txt`. The icon beside
your name in a voice channel is that application's icon; the game cannot change it.
See also [`assets/README.txt`](assets/README.txt).

## License and more help

D3RPC changes NSD3Recomp's source, so it is **GPL-3.0-or-later**, the same
license. See [LICENSE](LICENSE) for the full text.

The pictures are cut from screens of the owner's own copy of the game for their
own Discord profile. They are not covered by the GPL; do not sell them. See
[NOTICE.txt](NOTICE.txt) for the picture terms. Both files are in the drop-in
zips; the assets zip includes NOTICE.txt. The bot source in `bot/` is
GPL-3.0-or-later too; its local deploy zip includes the bot's LICENSE and
NOTICE.txt.

- [Project overview](README.md)
- [Technical details](docs/technical.md)
- [Releases](https://github.com/AbyssalEntity/D3RPC/releases)
