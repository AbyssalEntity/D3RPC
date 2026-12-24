# D3RPC

A custom Discord Rich Presence for **Diablo III** on
**[NSD3Recomp](https://github.com/loremipsum1077/NSD3Recomp/)**.

D3RPC is an unofficial fan project. It is not affiliated with, endorsed by, or
sponsored by Blizzard Entertainment. Diablo III and its art belong to Blizzard
Entertainment. This repository does not include game files. You need your own
copy of the game.

D3RPC changes what Discord shows on your profile while the game runs, and adds
optional online server host/join menus. Nothing else: no items, no cheats, no
levels, no settings, no save files. With Discord closed, the game and the
host/join menus play as before.

**Will it get me banned?** D3RPC reads game state, sets your Discord profile
card, and adds the host/join menus. It does not change items, saves or gameplay.

## On this page

- [What it shows](#what-it-shows)
- [Quick start](#quick-start)
- [Settings and next steps](#settings-and-next-steps)
- [If something does not work](#if-something-does-not-work)
- [The board bot](#the-board-bot)
- [Technical details](#technical-details)
- [License and notices](#license-and-notices)

## What it shows

### In the story

D3RPC shows the place you are in:

```
The Forsaken Nave · Act 1
Necro · LVL 16 · Paragon 12
[ 36 of 100 ]                 <- experience in this level

large picture  the game icon          hover: the mission here (bounty, or the quest)
small picture  the difficulty's art    hover: Torment VI
```

### In a rift

In a rift it shows the rift, because that is what you are doing:

```
Greater Rift 87
Necro · LVL 70 · Paragon 812 · HC
[ 63 of 100 ]                 <- the rift's progress; in a party, 2 of 4 players
```

The bar shows one number: the players in a party, else the rift's progress, else
this level's experience. At level 70 alone, the bar is empty, because the
Paragon bar barely moves. All 20 difficulties have their own medallion.

## Quick start

### What you need

1. A copy of **NSD3Recomp** and your own copy of the game.
2. A finished NSD3Recomp setup, so `<data folder>/build` holds the built game.
   The installer makes `<data folder>/saves` if it is missing. To host an online
   server, add the NSD3Recomp server setup (`--prepare --server`); see the
   [install guide](docs/install.md#host-join-codes).
3. About 40 GB free for the setup, plus the build.
4. The Discord program open and signed in on the same computer.

Finish the NSD3Recomp setup before you add D3RPC. You do not need to start the
game or load a hero first. The installer rebuilds only the changed files,
including the server build when it exists.

### Install

Use the first method that works for you.

1. **Recommended: one-line installer.** Open the
   [install guide](docs/install.md#one-line-installer) and run the command for
   Linux or Windows. It finds NSD3Recomp, checks the download and rebuilds the
   changed files for you.
2. **Fallback: manual install.** Use this only if the one-line installer does
   not work. Download `D3RPC-linux.zip` or `D3RPC-windows.zip` from the
   [D3RPC releases page](https://github.com/AbyssalEntity/D3RPC/releases), then
   follow [Manual install](docs/install.md#manual-install).
3. **Optional: pictures for your own Discord application.**
   `D3RPC-assets.zip` is needed only if you make your own Discord application.

### After install

1. Start the game, load a hero, enter a world and pick a difficulty.
2. Wait about 15 seconds, then open your own profile in Discord.
3. Change the main settings on the in-game **Mods > D3RPC** page, or edit
   `<data folder>/saves/mods.txt` (in a RecompLauncher install, the shared
   `recompdata/mods.txt` next to `ps4/` and `switch/`).

The application `962491557716566056` already holds every picture. Touch the
Discord developer page only for your own application.

## Settings and next steps

The [install guide](docs/install.md) has the full guide:

- [Settings](docs/install.md#settings): all lines in `mods.txt`, including
  difficulty names in your language.
- [The sheet for the bot](docs/install.md#the-sheet-for-the-bot): optional stats,
  gear, skills and session data for the board bot.
- [Host join codes](docs/install.md#host-join-codes): the Network Settings host
  and join menus, server setup, and board bot join codes. All players need the
  same D3RPC and NSD3Recomp version and the same PS4/Switch data kind; older
  versions do not get updates.
- [Buttons on the card](docs/install.md#buttons-on-the-card): up to two links
  under the Discord card.
- [Helper tools](docs/install.md#helper-tools): check, doctor, settings and
  find-data.
- [Pictures for your own Discord application](docs/install.md#pictures-for-your-own-discord-application):
  the optional asset zip and upload steps.

## If something does not work

Run `tools/doctor.sh` (Windows: `tools\doctor.cmd`; both need Python 3, and the
Windows wrapper uses the NSD3Recomp toolchain's Python) and read the
[troubleshooting table](docs/install.md#if-it-does-not-work). After the one-line
installer, the tools are in `<data folder>/d3rpc-installer/drop/tools/`. Remove
any bot token or secret before you post the report in an issue. The report hides
`sheet_key` and `host_key`.

## The board bot

The optional D3RPC board bot answers `/board`, `/player`, `/ranks`, `/lfg`,
`/host`, `/join`, `/help` and other commands. It answers only when someone uses
a command. It never posts on its own. Its source is in [bot/](bot/) and its
guide is [docs/bot.md](docs/bot.md). Build its deploy file with
`bot/build.sh`; it is not part of the release files. The bot reads sheet
versions 1 and 2 and newer 2-compatible sheets and has the `/host` and `/join`
routes, so a mod update needs no new bot.

## Technical details

For how the drop works and how it follows NSD3Recomp releases, read
[technical details](docs/technical.md). For support, see
[support](docs/SUPPORT.md). For bot data, see [privacy notice](docs/privacy.md).
For security reports, see [security policy](docs/SECURITY.md). For developer
checks, see [contributing](docs/CONTRIBUTING.md).

## License and notices

D3RPC is **GPL-3.0-or-later**. Modified NSD3Recomp source files stay under that
license and keep their notices. See [LICENSE](LICENSE) for the full text.

The pictures are cut from screens of Diablo III or from official Blizzard
Diablo III screenshots. They are not covered by the GPL; do not sell them. See
[NOTICE.txt](NOTICE.txt). Both drop-in zips include both files; the assets zip
includes NOTICE.txt. To request removal of a picture, open an issue.
