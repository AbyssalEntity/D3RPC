# Installing D3RPC

D3RPC is a custom Discord Rich Presence drop-in for **Diablo III** on
**NSD3Recomp**. It changes what Discord shows on your profile while the game
runs. It does not change items, cheats, levels, settings or save files. With
Discord closed, the game plays as before.

- [Project overview](README.md)
- [How D3RPC works](docs/technical.md)
- [Troubleshooting](#if-it-does-not-work)

## On this page

- [What you need](#what-you-need)
- [Install](#install)
  - [One-line installer (recommended)](#one-line-installer)
  - [Manual install (fallback)](#manual-install)
    - [Overlay by hand](#overlay-by-hand)
- [Settings](#settings)
  - [Main settings](#main-settings)
  - [Difficulty name in your language](#difficulty-name-in-your-language)
  - [The sheet for the bot](#the-sheet-for-the-bot)
  - [Host join codes](#host-join-codes)
  - [Buttons on the card](#buttons-on-the-card)
- [Helper tools](#helper-tools)
- [If it does not work](#if-it-does-not-work)
- [Pictures for your own Discord application](#pictures-for-your-own-discord-application)
- [License and more help](#license-and-more-help)

## What you need

1. **NSD3Recomp**, unpacked into a folder. Its release zip holds the toolchain,
   so you need nothing else to build.
2. **Your own copy of the game**, which NSD3Recomp needs for setup and play: the
   PS4 folder `CUSA00242` (or `CUSA00243`, `CUSA00433`, `CUSA00434`), or the
   Switch `.nup`. NSD3Recomp has no game files of its own.
3. **A finished NSD3Recomp setup.** Setup makes the build tree
   `<data folder>/build`. On a PS4 copy it also makes `<data folder>/saves`; on
   a Switch copy the installer makes that folder if it is missing. The data
   folder is `recompdata` beside the launcher (`NSD3Recomp.exe` or
   `NSD3Recomp.sh`), unless the setup was started with `--data=<folder>`.
4. **About 40 GB free** for the setup, plus the build.
5. **Discord** open and signed in on the same computer.

Finish the NSD3Recomp setup before you add D3RPC. You do not need to start the
game or load a hero first. D3RPC cannot compile before setup has built
NSD3Recomp. If setup does not work, fix it first: D3RPC cannot make a broken
install work.

The installer makes `<data folder>/saves` when a finished setup has the build
tree but no saves folder, so you do not need to create it by hand.

## Install

Use the first method that fits your computer. Most players should use the
one-line installer.

| Order | Method | Use when |
| --- | --- | --- |
| 1 | [One-line installer](#one-line-installer) (recommended) | You can download from GitHub and want the installer to find folders, check the release and rebuild changed files for you. |
| 2 | [Manual install](#manual-install) (fallback) | The one-line installer does not work, or you want to download and unpack the release files yourself. |
| 3 | [Overlay by hand](#overlay-by-hand) (advanced) | You want to run `tools/overlay.py` and rebuild the changed files yourself. |

D3RPC uses an add-only overlay. It adds new files and adds marked blocks to
shared files. It does not replace whole existing files, so changes from another
mod stay.

### One-line installer

**Recommended first.** The one-line commands download the installer and the
latest D3RPC release from GitHub. They check the release checksums, use the
release's own tools, put the new files in place, add the marked blocks to your
shared files and add the missing settings lines to `saves/mods.txt`. They use
the Python and CMake from the NSD3Recomp folder when those are present, then
rebuild the changed files automatically, so you do not need to run setup again.

**Linux.** Run this from the NSD3Recomp folder, or from the folder that holds
it:

```sh
curl -fsSL https://raw.githubusercontent.com/AbyssalEntity/D3RPC/main/tools/install.sh | bash -s -- install
```

**Windows, PowerShell.** Open PowerShell in any folder and run:

```powershell
irm 'https://raw.githubusercontent.com/AbyssalEntity/D3RPC/main/tools/install.ps1' | iex
```

**Windows, Command Prompt.** Run this in any folder:

```bat
curl.exe -fsSL https://raw.githubusercontent.com/AbyssalEntity/D3RPC/main/tools/install.cmd -o install.cmd && install.cmd
```

`curl.exe` is built into Windows 10 and 11. If it is not available, use the
PowerShell command above.

On Windows, the installer looks in the current folder, parent folders, common
game folders and Steam library folders. On Linux, it looks near the current
folder. If it finds zero or several NSD3Recomp or data folders, it stops and
prints the exact command to use.

**If the folders are not found**, add these options:

- Linux: `--recomp /path/to/NSD3Recomp --data /path/to/data`
- Windows: `-Recomp C:\path\to\NSD3Recomp -Data C:\path\to\data`

Give the direct NSD3Recomp folder to `-Recomp` too. To pass options on Windows,
download `tools/install.ps1` and run it directly, or download
`tools/install.cmd` beside it and run `install.cmd -Recomp ...`.

**Common options.** The installer keeps its state and the release files in
`<data>/d3rpc-installer/` and never changes save files.

- `install --dry-run` / `-DryRun`: show what would change, without writing files.
- `--no-build` / `-NoBuild`: skip the rebuild. Rebuild target `d3` yourself
  before you start the game.
- `repair`: put back missing added files and settings from the saved release.
- `uninstall`: remove the added files and marked blocks. Uninstall removes a
  file or block only when its text still matches what D3RPC added; changed
  files and settings stay.
- If a hook point is missing, the installer stops with an error before changing
  any file.
- If a one-line download fails, use the [Manual install](#manual-install)
  files. Both release zips include `tools/install.sh`; the Windows zip also
  includes `tools/install.ps1` and `tools/install.cmd` with the same actions,
  so repair and uninstall work offline.

### Manual install

**Fallback.** Use this if the one-line installer does not work, or if you want
to check the files and install them yourself.

The manual files are on the
[D3RPC releases page](https://github.com/AbyssalEntity/D3RPC/releases). Pick the
release titled `D3RPC for NSD3Recomp <version>` for the NSD3Recomp version you
have.

#### Step 1: Download the release files

| Manual file | Use |
| --- | --- |
| `D3RPC-linux.zip` | NSD3Recomp built on Linux |
| `D3RPC-windows.zip` | NSD3Recomp built on Windows |
| `D3RPC-assets.zip` (optional) | pictures and their notice; needed only for your own Discord application |
| `SHA256SUMS.txt` | checksums for the manual files |

Both drop-in zips also hold `LICENSE`, `NOTICE.txt`, `VERSION` and the add-only
overlay files. `D3RPC-assets.zip` holds `NOTICE.txt` with the pictures.

Check the checksums if you want to be sure the download is complete:

- On Linux, put the release files in one folder and run
  `sha256sum -c SHA256SUMS.txt`.
- On Windows, compare the output of
  `certutil -hashfile D3RPC-windows.zip SHA256` with the matching line in
  `SHA256SUMS.txt`.

#### Step 2: Unpack the zip

Unpack `D3RPC-linux.zip` or `D3RPC-windows.zip`. You get one folder named
`D3RPC`, with `README.txt`, `LICENSE`, `NOTICE.txt`, `MANIFEST.txt`, `VERSION`,
`settings`, `files`, `blocks`, `PATCHES.json` and `tools`.

#### Step 3: Install into NSD3Recomp

Open a terminal in the unpacked `D3RPC` folder. Point the bundled installer at
the folder that holds the downloaded zip and `SHA256SUMS.txt`:

**Linux:**

```sh
./tools/install.sh install --recomp /path/to/NSD3Recomp --data /path/to/data --release-dir /path/to/downloads
```

**Windows, PowerShell:**

```powershell
.\tools\install.ps1 install -Recomp C:\path\to\NSD3Recomp -Data C:\path\to\data -ReleaseDir C:\path\to\downloads
```

**Windows, Command Prompt:**

```bat
tools\install.cmd install -Recomp C:\path\to\NSD3Recomp -Data C:\path\to\data -ReleaseDir C:\path\to\downloads
```

The installer adds the new files from `files` and the marked blocks from
`blocks` to the shared files. It checks every file before it writes. If a hook
point is missing or changed, it stops before changing any file.

##### Overlay by hand

**Advanced. Alternate to Step 3.** Run the overlay yourself instead of the
installer. Run this from the unpacked `D3RPC` folder:

```sh
python3 tools/overlay.py apply --recomp <NSD3Recomp folder> --data <data folder> --manifest PATCHES.json --drop .
```

On Windows, use `toolchain\python\python.exe` from NSD3Recomp or another
Python 3. The overlay checks every file before it writes. It adds the new files
from `files` and the marked blocks from `blocks` to the shared files. If a hook
point is missing or changed, it stops before changing any file.

#### Step 4: Rebuild only the changed files

The installer runs `cmake --build <data folder>/build --target d3` with the
compiler and Ninja from the NSD3Recomp toolchain. It compiles only the changed
files and links `d3` again.

If you ran the overlay by hand or used `--no-build`, run that `cmake --build`
command yourself with the NSD3Recomp toolchain on `PATH` as the installer sets
it (CMake, Ninja, compiler and helper folders). If you built NSD3Recomp
yourself, rebuild your own build folder instead. The release launchers have no
`--rebuild` option. If `<data folder>/build/CMakeCache.txt` is missing, finish
the setup first: D3RPC needs the setup's build tree and cannot compile before it
exists.

#### Step 5: Check the settings

The installer and the overlay add the four main lines from `settings/mods.txt`
to `<data folder>/saves/mods.txt` when they are missing. They keep your existing
lines. The two sheet lines are optional; use them only with the D3RPC board
bot. See [Settings](#settings) for all lines.

#### Step 6: Start the game

Load a hero, enter a world and pick a difficulty. Wait about 15 seconds, then
open your own profile in Discord. The mod rechecks Discord every 15 minutes, so
a card that stops updating comes back by itself.

The Discord side is already done. The application `962491557716566056` holds
every picture, so you do not need to touch the Discord developer page unless you
want to use your own application.

## Settings

The in-game **Mods > D3RPC** page changes Discord presence, Private presence,
Hide in menus, ACT and Rift images, Large picture, Difficulty language, Board
sheet, Server invites and Send passcode. The sheet address and key, buttons and
`discord_app` stay in `saves/mods.txt`. Private presence hides only the Discord
card; the board sheet is separate.

Add or change these lines in `<data folder>/saves/mods.txt`. Keep other lines in
that file as they are. The game reads `mods.txt` again within about a second, so
a new value needs no restart. Spaces around a value are ignored. For on/off
settings, empty, `0`, `-`, `off` and `false` mean off in any letter case; any
other value means on.

### Main settings

| Line | Meaning |
| --- | --- |
| `discord = 1` | Presence on. Empty, `0`, `-`, `off` or `false` turns it off (any letter case). |
| `discord_app = 962491557716566056` | The Discord application the presence shows under. |
| `discord_image = game` | The large picture's key. |
| `discord_act_images = 0` | `1` shows the act's art (`act1`..`act5`) or `rift` instead. |
| `discord_private = 0` | `1` shows only `Playing Diablo III` on your Discord profile (the sheet is separate). |
| `discord_hide_menus = 0` | `1` shows no Discord card while you are in the menus. |
| `discord_language = de` | The difficulty name's language. Leave it out for English. |
| `diff_name_torment6 = ...` | One difficulty's name set by hand. It wins over the language. |

### Difficulty name in your language

Set `discord_language` to `de`, `fr`, `es`, `it`, `pl`, `ru`, `ko`, `zh` or
`zh-TW`. The small picture's hover then says the difficulty name as the game's
own picker shows it, for example `Qual VI`, `Tourment VI` or `Мучение VI`. Leave
it out for English.

To change one name only, add `diff_name_` and the picture's key after it:
`diff_name_torment6 = Nightmare`. A name set there is used as it is.

### The sheet for the bot

The bot must be in the same Discord server as the players who use it. Discord
only shows the bot the cards of members in servers it has joined. Add the bot
to your server with this invite link (you need the Manage Server permission):
[Add the D3RPC board bot](https://discord.com/oauth2/authorize?client_id=962491557716566056&scope=bot%20applications.commands&permissions=3072).

| Line | Meaning |
| --- | --- |
| `sheet_url = https://.../sheet` | The D3RPC board bot's sheet endpoint. Must start with `https://` (`http://` only for localhost). Leave it out to send nothing. |
| `sheet_key = ...` | The key the bot checks (`BOARD_SHEET_KEY`), used to sign each post. Both sheet lines are needed. |
| `sheet_enabled = 1` | On by default when `sheet_url` and `sheet_key` are set. Set `0` to stop sheet posts without removing the address and key. |

With `sheet_url` and `sheet_key` both set, the game posts the loaded hero's
name, the character screen's Damage, Toughness and Healing, the main stat, and
the names of the 13 equipped items to your bot. It also sends optional sheet v2
data: class, level, Paragon, Hardcore, season, play time, gold and blood shards,
this session's monster, elite and gold counts, party names (sent, but `/player`
does not show them), character-sheet stats, the six active skills with runes and
four passives, and each item's quality, ancient and primal flags. The request is
`POST <sheet_url>` with `X-Sheet-Key`, `X-Sheet-Time` and `X-Sheet-Signature`
headers (HMAC-SHA256 over the time, a newline and the exact body). Discord's
`/player` then shows the stats, skills, progress and gear marks. `sheet_url`
must start with `https://`; `http://` is accepted only for localhost or
127.0.0.1.

The current bot reads sheet v1, v2 and later v2-compatible versions. A later
version keeps the v2 field names and meanings and adds optional fields, which
the bot ignores, so a future mod release does not need a new bot. An old bot
refuses v2; with an old bot, update the bot before this mod. The body is at most
16 KB. Hero deaths are not sent yet.

`discord_private` changes only the Discord card; the sheet still sends its full
fields when both sheet lines are set. To stop the sheet, set `sheet_enabled = 0`,
remove the two sheet lines, or use the bot's `/privacy` and `/forget-me`
commands. In the bot, `/privacy action: hide scope: sheet` hides sheet data only
while your card stays visible.

It posts when the sheet changes and again every 60 to 90 seconds. The game also
sends a signed clear request when you go to the menus, change hero or lose the
Discord connection, so the bot drops the old sheet at once. The bot keeps one
for five minutes. With either line missing, nothing is built and nothing leaves
the computer for it. It needs `discord = 1` and the Discord program running,
because the sheet is keyed by the user id Discord gives the game. It reads no
save file and sends no item stats or tooltips. Linux needs the system TLS
library at run time; Windows uses the system HTTP library.

### Host join codes

With `host_url` and `host_key` both set, Host online server registers your
online server with the board bot. The bot's `/join code:<code>` command gives a
guest a one-time game code for Join with bot code.

| Line | Meaning |
| --- | --- |
| `host_url = https://...` | The board bot's web address for host join codes. Set it with `host_key` to use Host online server and Join with bot code. |
| `host_key = ...` | The host secret the bot checks (`BOARD_HOST_KEY`). It must be different from `sheet_key`. |
| `host_invites = 1` | `0` keeps the passcode off the bot and refuses guest joins. |
| `host_passcode = 0` | `1` also sends the server passcode to the bot. It is off by default; the guest game asks for the passcode. |

The bot has the host join routes, and the mod has the host-session client
(`src/mods/host_session.cpp`). The game menu calls it to start a host session
and to enter a join code.

The bot keeps host sessions and codes in memory only. A session is sealed there,
and a session ends after 120 seconds without a heartbeat; a host join code lasts
300 seconds; a guest game code lasts 120 seconds and works once. `host_key` is a
separate secret from `sheet_key`; set `BOARD_HOST_KEY` on the bot to the same
word. With `host_invites = 0`, the server sends no passcode and guest join is
refused. With `host_passcode` left out (the default), the server sends no
passcode either, and the guest game asks for it. Set `host_passcode = 1` to send
it.

The bot stores no router text. It sends only a hashed owner tag, not your
Discord user id. The bot never shows the passcode in Discord and never logs it,
`host_key`, `sheet_key` or the token. The bot encrypts its saved rank and
privacy files; see [PRIVACY.md](PRIVACY.md).

### Buttons on the card

`discord_button1` and `discord_button2` add up to two buttons under the
presence. Each line is `Label | https://url`. The label is 1 to 32 bytes.
The URL must start with `https://` and is 9 to 512 bytes. An empty or
wrong line adds no button, and the game log says so once. The buttons are links
only: the card cannot run anything on the computer.

| Line | Meaning |
| --- | --- |
| `discord_button2 = Join \| https://...` | Optional card button: the server invite. This is the useful one. |
| `discord_button1 = ... \| https://...` | Optional second card button. |

Button 2 is the useful one: put the server invite there. The board shows with
`/board` once the bot is in the server, so it needs no button.

## Helper tools

The zip holds four helper tools in `tools/`. One shared Python 3 file,
`tools/d3rpc.py`, does the work; the `.sh` files are thin wrappers for Linux
and the `.cmd` files are thin wrappers for Windows. They need Python 3: on
Linux use `python3` (or set `D3RPC_PYTHON`), and on Windows the wrappers use
the NSD3Recomp toolchain's `toolchain\python\python.exe` (or `python` on
PATH). In the manual install, run them from the unpacked `D3RPC` folder.
After the one-line installer, run them from
`<data folder>/d3rpc-installer/drop/`; the installer keeps the release there.
Give the data folder as a path if they pick the wrong one.

- **`tools/check.sh`** (Windows: `tools\check.cmd`) finds your data folder and
  prints your settings, the picture key each name needs, the last `discord:` and
  `sheet:` lines of the log, and whether the Discord program is open. Give it
  the data folder as a path if it picks the wrong one. You can also give the
  NSD3Recomp folder as a second path to list the added files, their short
  checksums and the marked blocks in shared files.
- **`tools/doctor.sh`** (Windows: `tools\doctor.cmd`) prints one support
  report: the data folder, settings with `sheet_key` hidden, the last log
  lines, the Discord socket state, a check of the log's last Discord state with
  a `Fix:` line when the game could not connect, and the drop files when you
  give the NSD3Recomp folder. Paste it in an issue; remove any bot token or
  secret first.
- **`tools/settings.sh`** (Windows: `tools\settings.cmd`) shows a menu when run
  with no arguments. It also takes `list`, `get <name>`, `set <name>=<value>`,
  `unset <name>` and `check`. `check` reports duplicate, unknown or bad values
  with line numbers, hides `sheet_key` and `host_key`, and leaves other mods'
  keys alone. It exits 0 for warnings only and 1 for errors that stop a feature.
  It keeps every other line of `mods.txt` as it is.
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
./tools/settings.sh check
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
tools\settings.cmd check
```

If Python is not found, set `D3RPC_PYTHON` to a Python 3 executable, or run
the tool directly with the NSD3Recomp toolchain:
`toolchain\python\python.exe path\to\D3RPC\tools\d3rpc.py check`.

## If it does not work

First run `./tools/doctor.sh` (Windows: `tools\doctor.cmd`; after the one-line
installer, the tools are in `<data folder>/d3rpc-installer/drop/tools/`) and
read its `RESULT:` line. The report hides `sheet_key`; still remove any bot
token or secret before you post it in an issue.

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| No presence at all | Discord is closed, not signed in, or the game cannot reach its socket | Open Discord, sign in, then start the game. The log must say `discord: connected`. A `discord: cannot connect:` line says why (no socket, refused, taken, empty, or the handshake); run `./tools/doctor.sh` (Windows: `tools\doctor.cmd`) and read its `Fix:` line. |
| The card stops updating | Discord stayed open but stopped showing the card | Wait up to 15 minutes: the mod rechecks Discord and sends the card again. If it still does not show, check Activity Sharing below. |
| The Windows zip on Linux | A Windows named pipe cannot reach a Linux Discord socket | Use `D3RPC-linux.zip`. |
| The build fails | The drop files do not match your NSD3Recomp source | Use the installer with the newest release (or run `repair`), then rebuild only the changed files. |
| `/player` shows no gear | `sheet_url` or `sheet_key` is missing or wrong, `sheet_enabled = 0`, or the mod has no Discord user id | Set both sheet lines in `mods.txt` and keep `sheet_enabled` on; `sheet_url` must use `https://` (except localhost). The log says `sheet: sheet is off` when either line is missing, `sheet: sheet is off (sheet_enabled is 0 in mods.txt)` when turned off, and `sheet: posted the sheet (HTTP 200)` when it works. HTTP 403 means the key or the signature does not match the bot's `BOARD_SHEET_KEY`. |
| The bot cannot see a card | Discord activity sharing is off for the server | In Discord, open User Settings -> Activity Sharing, turn on "Share my activity", and use "Friends & All Servers". In a large server, also check the server's Privacy Settings -> Activity Status. |
| A button does not show | The line is not `Label \| https://url`, or the URL is not HTTPS | Fix the line in `mods.txt`; a wrong line adds no button and the log says so once. |
| Need a report for an issue | You need one file with the facts | Run `./tools/doctor.sh` (Windows: `tools\doctor.cmd`; add the data folder and NSD3Recomp folder when it cannot find them) and paste the report. Hide `sheet_key` and any bot token. |

## Pictures for your own Discord application

The default application `962491557716566056` already holds every picture. You
need `D3RPC-assets.zip` only if you make your own application in Discord. The
optional board bot's source is in `bot/` in the repository; build its deploy
file locally with `bot/build.sh`.

The zip holds WebP pictures at the top level. Upload each file under the key
that is its file name without `.webp`:

- `game.webp` -> key `game`
- `diff_normal.webp`, `diff_hard.webp`, `diff_expert.webp`, `diff_master.webp`
  -> keys of the same names
- `diff_torment1.webp` .. `diff_torment16.webp` -> keys of the same names
- `act1.webp` .. `act5.webp` -> keys `act1` .. `act5` (only if
  `discord_act_images = 1`)
- `game-1024.webp` -> upload as the App Icon under General Information
- `difficulty-sheet.webp` -> reference sheet only; do not upload it

Then put your application's id in `discord_app` in `saves/mods.txt`. The icon
beside your name in a voice channel is that application's icon; the game cannot
change it. See also [`assets/README.txt`](assets/README.txt).

## License and more help

D3RPC is **GPL-3.0-or-later**. It includes modified NSD3Recomp source files;
those files stay under the same license and keep their original notices. See
[LICENSE](LICENSE) for the full text. The bot source in `bot/` is
GPL-3.0-or-later too; its deploy zip includes the bot's LICENSE and NOTICE.txt.

The pictures are from the owner's own copy of the game. They are not covered by
the GPL; do not sell them. See [NOTICE.txt](NOTICE.txt). Both files are in the
drop-in zips; the assets zip includes NOTICE.txt.

- [Project overview](README.md)
- [Technical details](docs/technical.md)
- [Releases](https://github.com/AbyssalEntity/D3RPC/releases)
- [Support](SUPPORT.md)
- [Privacy notice](PRIVACY.md)
- [Security policy](SECURITY.md)
