D3RPC - Discord Rich Presence for Diablo III on NSD3Recomp
=========================================================

D3RPC is an unofficial fan project. It is not affiliated with, endorsed by, or
sponsored by Blizzard Entertainment. Diablo III and its art belong to Blizzard
Entertainment. This package does not include game files. You need your own copy
of the game.

D3RPC changes only what Discord shows while the game runs. It does not change
items, cheats, levels, settings or save files. With Discord closed, the game
plays as before.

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

INSTALL IN SHORT
  Recommended first: use the one-line installer in INSTALL.md (or the release
  notes) for your system. It downloads and checks the right release for you.
  Use the manual files only if the one-line installer does not work: take
  D3RPC-linux.zip or D3RPC-windows.zip from
  https://github.com/AbyssalEntity/D3RPC/releases and use the installer:
  tools/install.sh on Linux, or tools/install.ps1 / tools/install.cmd on Windows.
  It adds the new files and the marked blocks to your NSD3Recomp folder, adds
  missing settings lines to <data folder>/saves/mods.txt, and rebuilds only the
  changed files automatically with the bundled Python and CMake when available.
  Finish the NSD3Recomp setup first. You do not need to start the game or load a
  hero before you install D3RPC; the installer makes the saves folder if a
  finished setup does not have one. Keep the lines already in mods.txt. In the
  game, the main settings are also on the Mods > D3RPC page. Start the game, load
  a hero and enter a world. The Discord application 962491557716566056 already holds
  every picture. D3RPC-assets.zip is optional and needed only for your own
  Discord application. The optional board bot's source is in bot/ in the repository;
  build its deploy file locally with bot/build.sh. It is not part of the release
  files.

FULL STEPS, SETTINGS AND HELP
  Installation, every setting, the optional bot sheet, buttons,
  troubleshooting and picture keys are in INSTALL.md:
  https://github.com/AbyssalEntity/D3RPC/blob/main/INSTALL.md

  If something does not work, run tools/doctor.sh (Windows: tools\doctor.cmd)
  and paste its report in an issue. It hides sheet_key; remove any bot token
  or secret first.

  The tools in tools/ need Python 3: the .sh wrappers are for Linux and the
  .cmd wrappers are for Windows (they use the NSD3Recomp toolchain's Python).

LICENSE
  D3RPC is GPL-3.0-or-later; see LICENSE for the full text. It includes
  modified NSD3Recomp source files under the same license. The pictures come
  from the owner's own copy of the game, are not covered by the GPL, and must
  not be sold; see NOTICE.txt for the picture terms. To request removal of a
  picture, open an issue in the repository.
