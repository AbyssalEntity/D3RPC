D3RPC - Discord Rich Presence for Diablo III on NSD3Recomp
=========================================================

D3RPC is an unofficial fan project. It is not affiliated with, endorsed by, or
sponsored by Blizzard Entertainment. Diablo III and its art belong to Blizzard
Entertainment. This package does not include game files. You need your own copy
of the game.

D3RPC changes only what Discord shows while the game runs. It does not change
items, cheats, levels, settings or save files. With Discord closed, the game
plays as before.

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
     Get the Linux or Windows command from INSTALL.md:
     https://github.com/AbyssalEntity/D3RPC/blob/main/INSTALL.md#one-line-installer
     It downloads the right release, checks it, adds the new files and marked
     blocks, adds the missing settings lines and rebuilds only the changed
     files. It makes <data folder>/saves when a finished setup has no saves
     folder.

  3. If the one-line installer does not work, use the manual method (fallback).
     Download D3RPC-linux.zip or D3RPC-windows.zip from:
     https://github.com/AbyssalEntity/D3RPC/releases
     Unpack the zip, then follow the manual steps in INSTALL.md:
     https://github.com/AbyssalEntity/D3RPC/blob/main/INSTALL.md#manual-install
     The zip includes tools/install.sh for Linux and tools/install.ps1 or
     tools/install.cmd for Windows. Keep the lines already in mods.txt.

  4. Start the game, load a hero and enter a world.

SETTINGS AND HELP
  In the game, the main settings are on the Mods > D3RPC page.
  The Discord application 962491557716566056 already holds every picture.
  D3RPC-assets.zip is optional and needed only for your own Discord
  application.
  The optional board bot's source is in bot/ in the repository; build its
  deploy file locally with bot/build.sh. It is not part of the release files.

  Installation, every setting, the optional bot sheet, buttons and picture keys
  are in INSTALL.md:
  https://github.com/AbyssalEntity/D3RPC/blob/main/INSTALL.md

TROUBLESHOOTING
  If something does not work, run tools/doctor.sh (Windows: tools\doctor.cmd)
  and paste its report in an issue. It hides sheet_key; remove any bot token
  or secret first.

  The tools in tools/ need Python 3: the .sh wrappers are for Linux and the
  .cmd wrappers are for Windows (they use the NSD3Recomp toolchain's Python).
  After the one-line installer, the tools are in
  <data folder>/d3rpc-installer/drop/tools/.

LICENSE
  D3RPC is GPL-3.0-or-later; see LICENSE for the full text. It includes
  modified NSD3Recomp source files under the same license. The pictures come
  from the owner's own copy of the game, are not covered by the GPL, and must
  not be sold; see NOTICE.txt for the picture terms. To request removal of a
  picture, open an issue in the repository.
