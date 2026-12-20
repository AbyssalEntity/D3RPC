# D3RPC

A custom Discord Rich Presence for **Diablo III** on **[NSD3Recomp](https://github.com/loremipsum1077/NSD3Recomp/)**.

D3RPC is an unofficial fan project. It is not affiliated with, endorsed by, or
sponsored by Blizzard Entertainment. Diablo III and its art belong to Blizzard
Entertainment. This repository does not include game files. You need your own
copy of the game.

D3RPC changes what Discord shows on your profile while the game runs. Nothing else:
no items, no cheats, no levels, no settings, no save files. With Discord closed, the
game plays as before.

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
All 20 difficulties have their own medallion.

## Requirements at a glance

1. A copy of **NSD3Recomp** and your own copy of the game.
2. A finished NSD3Recomp setup, so `<data folder>/build` holds the built game. The
   installer makes `<data folder>/saves` if it is missing.
3. About 40 GB free for the setup, plus the build.
4. The Discord program open and signed in on the same computer.

Finish the NSD3Recomp setup before you add D3RPC. You do not need to start the game
or load a hero first. The installer rebuilds only the changed files.

## Download and install

**Recommended first: use the one-line installer in
[INSTALL.md](INSTALL.md#one-line-installer).** It downloads the right release for
your system, checks it and installs it. Use the manual files on the
[D3RPC releases page](https://github.com/AbyssalEntity/D3RPC/releases) only if the
one-line installer does not work: choose `D3RPC-linux.zip` for Linux or
`D3RPC-windows.zip` for Windows. `D3RPC-assets.zip` is optional and is needed only
for your own Discord application.

Read **[INSTALL.md](INSTALL.md)** for the full steps:

- one-line install commands for Linux and Windows, recommended first
- manual install for Linux and Windows, as the fallback
- the in-game **Mods > D3RPC** page for the main Discord settings
- all settings in `saves/mods.txt`
- difficulty names in your language
- the optional sheet for the D3RPC board bot
- buttons on the profile card
- helper tools, the doctor report and troubleshooting
- pictures for your own Discord application

For how the drop works, the files it replaces and how it follows new NSD3Recomp
releases, read [docs/technical.md](docs/technical.md).

If something does not work, run `tools/doctor.sh` (Windows: `tools\doctor.cmd`;
both need Python 3, and the Windows wrapper uses the NSD3Recomp toolchain's
Python) and read the [troubleshooting table](INSTALL.md#if-it-does-not-work).

On Linux, `tools/install.sh` installs, repairs or uninstalls the drop; on Windows
use `tools/install.ps1` or `tools/install.cmd`. See
[INSTALL.md](INSTALL.md#one-line-installer).

## The board bot

The optional D3RPC board bot answers `/board`, `/player`, `/gear`, `/skills`,
`/session`, `/compare`, `/ranks`, `/privacy`, `/forget-me`, `/lfg`, `/host`,
`/join`, `/diagnose`, `/help` and the other commands.
Its source is in [bot/](bot/) and its guide is [bot/README.txt](bot/README.txt).
Build its deploy file locally with `bot/build.sh`; it is not part of the release
files. The bot reads sheet
version 1, version 2 and newer version 2-compatible sheets, so a mod update does
not need a new bot.

## License

D3RPC is **GPL-3.0-or-later**. It includes modified NSD3Recomp source files;
those files stay under the same license and keep their original notices. See
[LICENSE](LICENSE) for the full text.

The pictures are from the owner's own copy of the game. They are not covered by
the GPL; do not sell them. See [NOTICE.txt](NOTICE.txt). Both drop-in zips
include both files; the assets zip includes NOTICE.txt. To request removal of a
picture, open an issue in this repository.

For security reports, see [SECURITY.md](SECURITY.md). For bot data, see
[PRIVACY.md](PRIVACY.md).
