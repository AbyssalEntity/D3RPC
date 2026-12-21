# D3RPC

A custom Discord Rich Presence for **Diablo III** on
**[NSD3Recomp](https://github.com/loremipsum1077/NSD3Recomp/)**.

D3RPC is an unofficial fan project. It is not affiliated with, endorsed by, or
sponsored by Blizzard Entertainment. Diablo III and its art belong to Blizzard
Entertainment. This repository does not include game files. You need your own
copy of the game.

D3RPC changes what Discord shows on your profile while the game runs. Nothing
else: no items, no cheats, no levels, no settings, no save files. With Discord
closed, the game plays as before.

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
   The installer makes `<data folder>/saves` if it is missing.
3. About 40 GB free for the setup, plus the build.
4. The Discord program open and signed in on the same computer.

Finish the NSD3Recomp setup before you add D3RPC. You do not need to start the
game or load a hero first. The installer rebuilds only the changed files.

### Install

Use the first method that works for you.

1. **Recommended: one-line installer.** Open
   [INSTALL.md](INSTALL.md#one-line-installer) and run the command for Linux or
   Windows. It finds NSD3Recomp, checks the download and rebuilds the changed
   files for you.
2. **Fallback: manual install.** Use this only if the one-line installer does
   not work. Download `D3RPC-linux.zip` or `D3RPC-windows.zip` from the
   [D3RPC releases page](https://github.com/AbyssalEntity/D3RPC/releases), then
   follow [Manual install](INSTALL.md#manual-install).
3. **Optional: pictures for your own Discord application.**
   `D3RPC-assets.zip` is needed only if you make your own Discord application.

### After install

1. Start the game, load a hero, enter a world and pick a difficulty.
2. Wait about 15 seconds, then open your own profile in Discord.
3. Change the main settings on the in-game **Mods > D3RPC** page, or edit
   `<data folder>/saves/mods.txt`.

The Discord side is already ready: the application `962491557716566056` holds
every picture. You do not need to touch the Discord developer page unless you
want your own application.

## Settings and next steps

[INSTALL.md](INSTALL.md) has the full guide:

- [Settings](INSTALL.md#settings): all lines in `saves/mods.txt`, including
  difficulty names in your language.
- [The sheet for the bot](INSTALL.md#the-sheet-for-the-bot): optional stats,
  gear, skills and session data for the board bot.
- [Host join codes](INSTALL.md#host-join-codes): share an online server with a
  one-time game code.
- [Buttons on the card](INSTALL.md#buttons-on-the-card): up to two links under
  the Discord card.
- [Helper tools](INSTALL.md#helper-tools): check, doctor, settings and
  find-data.
- [Pictures for your own Discord application](INSTALL.md#pictures-for-your-own-discord-application):
  the optional asset zip and upload steps.

## If something does not work

Run `tools/doctor.sh` (Windows: `tools\doctor.cmd`; both need Python 3, and the
Windows wrapper uses the NSD3Recomp toolchain's Python) and read the
[troubleshooting table](INSTALL.md#if-it-does-not-work). After the one-line
installer, the tools are in `<data folder>/d3rpc-installer/drop/tools/`. Remove
any bot token or secret before you post the report in an issue. The report hides
`sheet_key`.

On Linux, `tools/install.sh` installs, repairs or uninstalls the drop. On
Windows, use `tools/install.ps1` or `tools/install.cmd`. See
[INSTALL.md](INSTALL.md#one-line-installer).

## The board bot

The optional D3RPC board bot answers `/board`, `/player`, `/gear`, `/skills`,
`/session`, `/compare`, `/ranks`, `/privacy`, `/forget-me`, `/lfg`, `/host`,
`/join`, `/diagnose`, `/help` and the other commands. It answers only when
someone uses a command. It never posts on its own.

Its source is in [bot/](bot/) and its guide is [bot/README.txt](bot/README.txt).
Build its deploy file locally with `bot/build.sh`; it is not part of the release
files. The bot reads sheet version 1, version 2 and newer version
2-compatible sheets, so a mod update does not need a new bot.

## Technical details

For how the drop works, the files it adds and replaces, and how it follows new
NSD3Recomp releases, read [docs/technical.md](docs/technical.md). For support,
see [SUPPORT.md](SUPPORT.md). For developer checks, see
[CONTRIBUTING.md](CONTRIBUTING.md).

## License and notices

D3RPC is **GPL-3.0-or-later**. It includes modified NSD3Recomp source files;
those files stay under the same license and keep their original notices. See
[LICENSE](LICENSE) for the full text.

The pictures are from the owner's own copy of the game. They are not covered by
the GPL; do not sell them. See [NOTICE.txt](NOTICE.txt). Both drop-in zips
include both files; the assets zip includes NOTICE.txt. To request removal of a
picture, open an issue in this repository.

For security reports, see [SECURITY.md](SECURITY.md). For bot data, see
[PRIVACY.md](PRIVACY.md). For help, see [SUPPORT.md](SUPPORT.md).
