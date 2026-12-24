D3RPC - Discord Rich Presence for Diablo III on NSD3Recomp
=========================================================

D3RPC is an unofficial fan project. It is not affiliated with, endorsed by, or
sponsored by Blizzard Entertainment. Diablo III and its art belong to Blizzard
Entertainment. This package does not include game files. You need your own copy
of the game.

D3RPC changes what Discord shows while the game runs and adds optional online
server host/join menus. It reads game state, sets your Discord profile card and
adds the host/join menus. It does not change items, cheats, levels, settings or
saves. With Discord closed, the game and the host/join menus play as before.

CONTENTS
  What is in this zip
  Quick start
  Settings and help
  Troubleshooting
  License

WHAT IS IN THIS ZIP
  README.txt        this quick start
  LICENSE           GNU GPL version 3 license text
  NOTICE.txt        copyright and picture terms
  MANIFEST.txt      each file's size and checksum
  VERSION           the D3RPC build version
  settings/mods.txt settings lines to add to the game
  files/            new source files to add to your NSD3Recomp folder
  blocks/           marked blocks to add to shared source files
  PATCHES.json      the add-only overlay list
  tools/            installer, overlay and helper tools for Linux and Windows

QUICK START
  1. Finish the NSD3Recomp setup first. You need:
     - NSD3Recomp unpacked, with your own copy of the game.
     - About 40 GB free for the setup, plus the build.
     - Discord open and signed in on the same computer.
     You do not need to start the game or load a hero before you install D3RPC.

  2. Install with the one-line installer (recommended).
     Get the command from the install guide:
     https://github.com/AbyssalEntity/D3RPC/blob/main/docs/install.md#one-line-installer
     It checks the release, adds files, marked blocks and settings, and rebuilds
     changed files. It makes <data folder>/saves if a finished setup has none.
     It also runs NSD3Recomp's server setup for online hosting when a hero save
     exists; without one it says a hero is needed first.

  3. If that does not work, use the manual method (fallback).
     Download D3RPC-linux.zip or D3RPC-windows.zip from:
     https://github.com/AbyssalEntity/D3RPC/releases
     Unpack the zip, then from the unpacked D3RPC folder run the bundled
     installer. Point it at the folder that holds the downloaded release zip
     and SHA256SUMS.txt (offline install):
       Linux:   ./tools/install.sh install --release-dir /folder/with/zips
       Windows: tools\install.ps1 install -ReleaseDir C:\folder\with\zips
                (or tools\install.cmd install -ReleaseDir C:\folder\with\zips)
     Add --recomp <NSD3Recomp folder> and --data <data folder> if it does not
     find them (Windows: -Recomp and -Data). Add --no-build on Linux or
     -NoBuild on Windows to skip the rebuild. Full steps:
     https://github.com/AbyssalEntity/D3RPC/blob/main/docs/install.md#manual-install

  4. Start the game, load a hero and enter a world.

SETTINGS AND HELP
  The main settings are on the in-game Mods > D3RPC page. Its top line shows
  the D3RPC and NSD3Recomp versions. For online host/join, use Network Settings
  (NSD3Recomp v0.4.77; the installer runs server setup when a hero save exists).
  All players need the same D3RPC and NSD3Recomp version and same PS4/Switch data
  kind. Older versions do not get updates. See:
  https://github.com/AbyssalEntity/D3RPC/blob/main/docs/install.md#host-join-codes
  The Discord application 962491557716566056 already holds every picture;
  D3RPC-assets.zip is only for your own application. The optional board bot
  source is in bot/; build it with bot/build.sh.

  Install, settings, the bot sheet, buttons and picture keys:
  https://github.com/AbyssalEntity/D3RPC/blob/main/docs/install.md

TROUBLESHOOTING
  If something does not work, run tools/doctor.sh (Windows: tools\doctor.cmd)
  and paste its report in an issue. It hides sheet_key and host_key; remove any
  bot token or secret first. The tools need Python 3. The .sh wrappers are for
  Linux and the .cmd wrappers for Windows. After the one-line installer, they
  are in <data folder>/d3rpc-installer/drop/tools/.

LICENSE
  D3RPC is GPL-3.0-or-later; see LICENSE for the full text. It includes
  modified NSD3Recomp source files under the same license. The pictures are
  cut from screens of Diablo III or from official Blizzard Diablo III
  screenshots. They are not covered by the GPL and must not be sold; see
  NOTICE.txt for the picture terms. To request removal of a picture, open an
  issue in the repository.
