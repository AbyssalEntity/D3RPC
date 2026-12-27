# Installing D3RPC

D3RPC is a custom Discord Rich Presence drop-in for **Diablo III** on
**NSD3Recomp**. It changes what Discord shows on your profile while the game
runs, and adds optional online server host/join menus that connect players on
the same version. It does not change items, cheats, levels or save files. With
Discord closed, the game and the host/join menus play as before.

- [Project overview](../README.md)
- [How D3RPC works](technical.md)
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
   `<data folder>/build`. The data folder is `recompdata` beside the launcher
   (`NSD3Recomp.exe` or `NSD3Recomp.sh`), unless setup was started with
   `--data=<folder>`.
4. **About 40 GB free** for the setup, plus the build.
5. **Discord** open and signed in on the same computer.

To host an online server, the installer runs the NSD3Recomp server setup
(`--prepare --server`) when a hero save exists; see [Host join codes](#host-join-codes).
Without a hero save, it explains that you need to make a hero first.
Finish the NSD3Recomp setup first. You do not need to start the game or load a
hero to install D3RPC. If setup does not work, fix it first; D3RPC cannot make a
broken install work. A PS4 setup makes `<data folder>/saves`; a Switch setup may not. The
installer makes that folder when the build tree exists but saves does not, and
the game accepts a settings-only saves folder before first start.

## Install

Use the first method that fits your computer. Most players should use the
one-line installer.

| Order | Method | Use when |
| --- | --- | --- |
| 1 | [One-line installer](#one-line-installer) (recommended) | You can download from GitHub. The installer finds folders, checks the release and rebuilds changed files. |
| 2 | [Manual install](#manual-install) (fallback) | The one-line installer does not work, or you want to unpack the files yourself. |
| 3 | [Overlay by hand](#overlay-by-hand) (advanced) | You run `tools/overlay.py` and rebuild changed files yourself. |

D3RPC uses an add-only overlay. It adds new files and adds marked blocks to
shared files. It does not replace whole existing files, so changes from another
mod stay.

### One-line installer

**Recommended first.** The commands download the installer and latest release
from GitHub. Only the newest D3RPC release stays on the releases page, so update
NSD3Recomp to the matching version first. The installer checks checksums, adds
new files, marked blocks and missing settings lines, then
rebuilds changed files with NSD3Recomp's Python and CMake. You do not need to
run the game setup again. For online hosting, it also runs the NSD3Recomp
server setup when a hero save exists; without a hero save it prints why it
cannot set the server up yet.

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

`curl.exe` is built into Windows 10 and 11; if it is missing, use PowerShell.

Windows search covers the current folder, parent folders, common game folders
and Steam libraries. Linux search looks near the current folder. With zero or
several NSD3Recomp or data folders, the installer stops and prints the command
to use.

**If the folders are not found**, add these options:

- Linux: `--recomp /path/to/NSD3Recomp --data /path/to/data`
- Windows: `-Recomp C:\path\to\NSD3Recomp -Data C:\path\to\data`

Give the direct NSD3Recomp folder to `-Recomp` too. To pass options on Windows,
download `tools/install.ps1` and run it directly, or download
`tools/install.cmd` beside it and run `install.cmd -Recomp ...`.

**Common options.** The installer keeps its state and the release files in
`<data>/d3rpc-installer/` and never changes save files.

- `install --dry-run` / `-DryRun`: show changes without writing files.
- `--no-build` / `-NoBuild`: skip the rebuild and the automatic server setup.
  Rebuild target `d3` in the game build and, when present, the server build
  before you start the game.
- `--version TAG` / `-Version TAG`: pin a release tag instead of `latest`.
  Older D3RPC releases and tags are deleted from the repository, so only tags
  that exist on the releases page can be used.
- `repair`: put back missing added files and settings from the saved release.
- `uninstall`: remove added files and marked blocks. It removes them only when
  their text still matches what D3RPC added; changed files and settings stay.
- If a hook point is missing, the installer stops before changing any file.
- If a download fails, use [Manual install](#manual-install). Both release zips
  include the installers, so repair and uninstall work offline.

### Manual install

**Fallback.** Use this if the one-line installer does not work, or if you want
to check the files and install them yourself.

The manual files are on the
[D3RPC releases page](https://github.com/AbyssalEntity/D3RPC/releases). Only the
newest release stays there, titled `D3RPC for NSD3Recomp <version>`. Use it with
the matching NSD3Recomp version.

#### Step 1: Download the release files

| Manual file | Use |
| --- | --- |
| `D3RPC-linux.zip` | NSD3Recomp built on Linux |
| `D3RPC-windows.zip` | NSD3Recomp built on Windows |
| `D3RPC-assets.zip` (optional) | pictures and their notice; needed only for your own Discord application |
| `SHA256SUMS.txt` | checksums for the manual files |

Both drop-in zips also hold `LICENSE`, `NOTICE.txt`, `VERSION` and the add-only
overlay files. `D3RPC-assets.zip` holds `NOTICE.txt` with the pictures.

To check the download:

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

##### Overlay by hand

**Advanced. Alternate to Step 3.** Run the overlay yourself instead of the
installer. Run this from the unpacked `D3RPC` folder:

```sh
python3 tools/overlay.py apply --recomp <NSD3Recomp folder> --data <data folder> --manifest PATCHES.json --drop .
```

On Windows, use `toolchain\python\python.exe` from NSD3Recomp or another
Python 3. The overlay checks every file before it writes and stops before
changing any file if a hook point is missing or changed.

#### Step 4: Rebuild only the changed files

The installer runs `cmake --build <data folder>/build --target d3` with the
NSD3Recomp toolchain. When `<data folder>/build-server` exists and has its
`build.ninja` build file (the online server setup), it also runs
`cmake --build <data folder>/build-server --target d3`.
In a RecompLauncher install, the game data folder is `recompdata/ps4` or
`recompdata/switch`; the installer rebuilds each of those builds and server
builds that exist. It compiles only changed files and links `d3` again.
If a build folder has `CMakeCache.txt` but no `build.ninja`, the installer never
runs Ninja there. It skips a half-made tree so `--prepare --server` can remake
it, and stops with instructions if a built server has lost its `build.ninja`.
Custom build folders that do not use Ninja are left for their owner to rebuild.

If you ran the overlay by hand or used `--no-build`, run that command yourself
with the NSD3Recomp toolchain on `PATH` as the installer sets it (CMake, Ninja,
compiler and helper folders). If you built NSD3Recomp yourself, rebuild your
own build folder. The release launchers have no `--rebuild` option. If
`<data folder>/build/CMakeCache.txt` or `build.ninja` is missing, finish setup
first. For the online server, the installer runs `--prepare --server` when
`build-server` or `server-save` is missing and a hero save exists; without a
hero save it explains that one is needed. To run the setup yourself, use
`./NSD3Recomp.sh --prepare --server --data=<data folder>` (after a hero exists),
then run the installer `repair`.

#### Step 5: Check the settings

The installer and the overlay add the four main lines from `settings/mods.txt`
to the game's `mods.txt` when they are missing: `<data folder>/saves/mods.txt`,
or with RecompLauncher `<recompdata>/mods.txt` next to `ps4/` and `switch/`.
They keep your existing lines. The sheet lines are optional; use them only
with the D3RPC board bot. See [Settings](#settings) for all lines.

#### Step 6: Start the game

Load a hero, enter a world and pick a difficulty. Wait about 15 seconds, then
open your own profile in Discord.

The Discord application `962491557716566056` already holds every picture. Touch
the Discord developer page only for your own application.

## Settings

The top of the in-game **Mods > D3RPC** page shows a version line with the D3RPC
build and NSD3Recomp version. The page changes Discord presence, Private presence,
Hide in menus, ACT and Rift images, Large picture, Difficulty language, Board
sheet, Server invites and Send passcode.
The sheet address and key, buttons and `discord_app` stay in the game's
`mods.txt` (`saves/mods.txt` in the game data folder; with RecompLauncher, the
shared `recompdata/mods.txt`).
Private presence hides only the Discord card, also in the menus; Hide in menus
wins when both are on. The board sheet is separate.

Add or change these lines in the game's `mods.txt` (`<data folder>/saves/mods.txt`;
with RecompLauncher, `<recompdata>/mods.txt`); keep other lines as they are.
The game rereads `mods.txt` within about a second, so no restart is needed. Spaces around a value are ignored. For on/off settings, empty, `0`, `-`,
`off` and `false` mean off in any letter case; any other value means on.

### Main settings

| Line | Meaning |
| --- | --- |
| `discord = 1` | Presence on. Empty, `0`, `-`, `off` or `false` turns it off (any letter case). |
| `discord_app = 962491557716566056` | The Discord application the presence shows under. |
| `discord_image = game` | The large picture's key. |
| `discord_act_images = 0` | `1` shows the act's art (`act1`..`act5`) or `rift` instead. |
| `discord_private = 0` | `1` shows only `Playing Diablo III` on your Discord profile, also in the menus (the sheet is separate). |
| `discord_hide_menus = 0` | `1` shows no Discord card while you are in the menus. It wins over `discord_private = 1`. |
| `discord_language = de` | The difficulty name's language. Leave it out for English. |
| `diff_name_torment6 = ...` | One difficulty's name set by hand. It wins over the language. |

### Difficulty name in your language

Set `discord_language` to `de`, `fr`, `es`, `it`, `pl`, `ru`, `ko`, `zh` or
`zh-TW`. The game matches the start of the value, so codes such as `fr-CA` or
`zh-Hant` work too. The small picture's hover then says the difficulty name as
the game's own picker shows it, for example `Qual VI`, `Tourment VI` or
`Мучение VI`. Leave it out for English.

To change one name only, add `diff_name_` and the picture's key after it:
`diff_name_torment6 = Nightmare`. A name set there is used as it is, up to 63
bytes; a longer value is cut. Only the 20 picture keys (`normal`, `hard`,
`expert`, `master`, `torment1` to `torment16`) are known keys.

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
name, Damage, Toughness and Healing, main stat, 13 equipped items, and optional
sheet v2 data: class, level, Paragon, Hardcore, season, play time, currency,
session counts, stats, active skills and passives, item quality marks, and the
Greater Rift tier and progress when in a rift. Party names are not sent. `/player` shows the stats, skills, progress and gear
marks. It reads no save file and sends no item stats or tooltips. The body is
at most 16 KB; `sheet_url` must use `https://` (`http://` only for localhost or
127.0.0.1). See
[technical details](technical.md#the-sheet-for-the-bot) for headers and field
rules.

The bot reads sheet v1, v2 and newer 2-compatible sheets; an old bot refuses v2,
so update the bot first. `discord_private` hides only the Discord card; the
sheet still sends its full fields. To stop or hide it, set `sheet_enabled = 0`,
remove the two lines, or use the bot's `/privacy` and `/forget-me` commands. The
game posts on sheet changes and every 60 to 90 seconds, sends a signed clear
request when you enter menus, change hero or lose Discord, and the bot keeps a
sheet for five minutes. Missing either line sends nothing. The sheet needs
`discord = 1` and Discord running because it uses your Discord user id.

### Host join codes

D3RPC adds online server host and join menus to NSD3Recomp **Network Settings**
(NSD3Recomp v0.4.77 and later): **Host online server**, **Server details**,
**Edit server**, **Stop online server**, **Join this server on this PC** and
**Join with bot code**. **Edit server** changes the server name or passcode
while the server is live; it restarts the server and disconnects connected
players.
The server is a headless copy of the game in `<data folder>/build-server`; its
saves and name/passcode are in `<data folder>/server-save`. After the normal
NSD3Recomp setup, the installer runs the server setup automatically when a hero
save exists in `<data folder>/saves`. Without a hero save it prints that the
server cannot be set up yet: start the game, make a hero, close the game, then
run the installer `repair`. To run the setup yourself:

```sh
./NSD3Recomp.sh --prepare --server --data=<data folder>
```

On Windows use the release's Host Server shortcut or `NSD3Recomp.exe --prepare --server`.
The installer rebuilds `build-server` when it has `build.ninja`, and skips a
half-made server build so the setup can make it. It runs `--prepare --server`
when the server setup is incomplete and a hero save exists. The server asks once
for a server name and passcode and uses UPnP (then PCP and NAT-PMP) to open TCP
41750 and UDP 41758. If the router refuses or UPnP is unavailable, **Server
details** shows the error and the local address to use: enable UPnP on the
router, or forward TCP 41750 and UDP 41758 to that local address by hand.
Traffic uses protocol 4, encrypted and relayed through the server. The host/join menus connect players on
the same version. Players who only join do not need the server setup: use
**Add online server** with the host's server address and passcode, or **Join
with bot code**.

**All players must use the same D3RPC version, the same NSD3Recomp version and
the same game data kind (PS4 or Switch).** Older versions do not get the host/join
changes or updates, and cannot play with this version.

The board bot's `/host` and `/join` commands use these `mods.txt` lines. Direct
join by address and passcode works without `host_url` and `host_key`.

| Line | Meaning |
| --- | --- |
| `host_url = https://...` | The board bot's web address for host join codes. |
| `host_key = ...` | The host secret the bot checks (`BOARD_HOST_KEY`). It must be different from `sheet_key`. |
| `host_invites = 1` | `0` keeps the passcode off the bot and refuses guest joins. |
| `host_passcode = 0` | `1` also sends the server passcode to the bot. Off by default. |

Host sessions and codes stay in memory only. A session ends after 120 seconds
without a heartbeat; a host code lasts 300 seconds; a guest game code lasts 120
seconds and works once. Set `BOARD_HOST_KEY` on the bot to the same word as
`host_key`; it must differ from `sheet_key`. With `host_invites = 0`, the bot
sends no passcode and refuses guest joins. With `host_passcode` off (default),
the guest game asks for the passcode; `host_passcode = 1` sends it.

The mod sends a hashed owner tag, not your Discord user id. The bot never shows
or logs passcodes, keys or tokens, and encrypts saved state; see the
[privacy notice](privacy.md).

### Buttons on the card

`discord_button1` and `discord_button2` add up to two buttons:
`Label | https://url`. The label is 1 to 32 bytes; the URL starts with
`https://` and is 9 to 512 bytes. Labels cannot have control characters; URLs
cannot have spaces, control characters, quotes or backslashes. An empty or wrong
line adds no button and logs one message. Buttons are links only: the card
cannot run anything on the computer.

| Line | Meaning |
| --- | --- |
| `discord_button2 = Join \| https://...` | Optional card button: the server invite. This is the useful one. |
| `discord_button1 = ... \| https://...` | Optional second card button. |

## Helper tools

The zip holds four helper tools in `tools/`, backed by `tools/d3rpc.py`:
`.sh` wrappers for Linux and `.cmd` wrappers for Windows. They need Python 3.
On Linux use `python3` (or set `D3RPC_PYTHON`); Windows wrappers use
`toolchain\python\python.exe` from NSD3Recomp or `python` on `PATH`. Run them
from the unpacked `D3RPC` folder, or from
`<data folder>/d3rpc-installer/drop/` after the one-line installer. Give the
data folder as a path if they pick the wrong one.

- **`tools/check.sh`** (Windows: `tools\check.cmd`) prints your settings, the
  picture key each name needs, the last `discord:` and `sheet:` log lines, and
  whether Discord is open. Add the NSD3Recomp folder as a second path to show
  the D3RPC and NSD3Recomp versions, warn on a mismatch, verify added file
  SHA-256 values against `PATCHES.json`, check marked blocks and warn if the
  build is missing or older than the added files.
- **`tools/doctor.sh`** (Windows: `tools\doctor.cmd`) prints one support
  report: the data folder, settings with `sheet_key` and `host_key` hidden,
  recent log lines, the Discord socket state, a check of the last Discord state
  with a `Fix:` line when connection failed, and the same version, hash, block
  and build checks when you give the NSD3Recomp folder. Paste it in an issue;
  remove any bot token or secret first.
- **`tools/settings.sh`** (Windows: `tools\settings.cmd`) shows a menu with no
  arguments. It also takes `list`, `get <name>`, `set <name>=<value>`,
  `unset <name>` and `check`. `list`, `get` and `set` print `(set, hidden)` for
  `sheet_key` and `host_key`. `check` reports duplicate, unknown or bad values
  with line numbers while hiding them too: on/off values, `discord_app`,
  language prefixes such as `fr-CA` or `zh-Hant`, URLs, button label and URL
  byte limits, and known `diff_name_*` keys with a 63-byte name limit. It leaves
  other mods' keys alone, and exits 0 for warnings only or 1 for errors. It
  keeps every other line of `mods.txt` as it is.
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

On Windows, use the same commands with `tools\` and `.cmd` in Command Prompt.
If Python is not found, set `D3RPC_PYTHON` to a Python 3 executable, or run
`toolchain\python\python.exe path\to\D3RPC\tools\d3rpc.py check`.

## If it does not work

First run `./tools/doctor.sh` (Windows: `tools\doctor.cmd`; after the one-line
installer, the tools are in `<data folder>/d3rpc-installer/drop/tools/`) and
read its `RESULT:` line. The report hides `sheet_key` and `host_key`; still
remove any bot token or secret before you post it in an issue.

| Symptom | Likely cause | Fix |
| --- | --- | --- |
| No presence at all | Discord is closed, not signed in, or the game cannot reach its socket | Open Discord, sign in, then start the game. The log must say `discord: connected`; a `discord: cannot connect:` line says why (no socket, refused, taken, empty or the handshake). Run doctor and read its `Fix:` line. With RecompLauncher, make sure `discord_app` is in `recompdata/mods.txt` (the installer writes it there). |
| The card stops updating | Discord stayed open but stopped showing the card | Wait up to 15 minutes: the mod rechecks Discord and resends the card. If it still fails, check Activity Sharing below. |
| The Windows zip on Linux | A Windows named pipe cannot reach a Linux Discord socket | Use `D3RPC-linux.zip`. |
| The build fails | The drop files do not match your NSD3Recomp source, or an older server setup moved D3RPC files to `src/old-files` | Use the installer with the newest release (or `repair`), which restores missing D3RPC files and patches `release.py`; then rebuild changed files. |
| Host online server says the server is not set up | `build-server`, `server-save` or `built-server.txt` is missing | The installer runs `--prepare --server` when a hero save exists. If it says a hero is needed, start the game, make a hero, close it, then run the installer `repair` (or run `--prepare --server` yourself / rebuild `build-server` target `d3`). |
| `/player` shows no gear | `sheet_url` or `sheet_key` is missing or wrong, `sheet_enabled = 0`, or the mod has no Discord user id | Set both sheet lines and keep `sheet_enabled` on; `sheet_url` must use `https://` (except localhost). The log says `sheet: sheet is off` when a line is missing, `sheet: sheet is off (sheet_enabled is 0 in mods.txt)` when turned off, and `sheet: posted the sheet (HTTP 200)` on success. HTTP 403 means the key or signature does not match `BOARD_SHEET_KEY`. |
| The bot cannot see a card | Discord activity sharing is off for the server | In Discord, open User Settings -> Activity Sharing, turn on "Share my activity", and use "Friends & All Servers". In a large server, also check the server's Privacy Settings -> Activity Status. |
| A button does not show | The line is not `Label \| https://url`, or the URL is not HTTPS | Fix the line in `mods.txt`; a wrong line adds no button and logs one message. |

## Pictures for your own Discord application

The default application `962491557716566056` already holds every picture.
`D3RPC-assets.zip` is only for your own Discord application. See the
[picture guide](assets.md) for the file names and upload steps, or use
`tools/check.sh` to see each key. Then put your application's id in
`discord_app` in `mods.txt`. The icon beside your name in a voice channel
is that application's icon; the game cannot change it.

## License and more help

D3RPC is **GPL-3.0-or-later**. Modified NSD3Recomp files stay under that
license and keep their notices; see [LICENSE](../LICENSE). The bot source in `bot/`
is GPL-3.0-or-later too; its deploy zip includes the bot's LICENSE and NOTICE.txt.

The pictures are cut from screens of Diablo III or from official Blizzard
Diablo III screenshots. They are not covered by the GPL; do not sell them. See
[NOTICE.txt](../NOTICE.txt). The drop-in zips include both files; the assets zip
includes NOTICE.txt.

- [Releases](https://github.com/AbyssalEntity/D3RPC/releases)
- [Support](SUPPORT.md)
- [Privacy notice](privacy.md)
- [Security policy](SECURITY.md)
