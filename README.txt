D3RPC - Discord Rich Presence for Diablo III on NSD3Recomp
=========================================================

D3RPC changes only what Discord shows while the game runs. It does not change
items, cheats, levels, settings or save files. With Discord closed, the game
plays as before.

WHAT IS IN THIS ZIP
  README.txt        this quick start
  MANIFEST.txt      each file's size and checksum
  settings/mods.txt settings lines to add to the game
  src/              files to copy onto your NSD3Recomp folder
  tools/            helper scripts for Linux

QUICK INSTALL
  1. Take the zip for your system: D3RPC-linux.zip or D3RPC-windows.zip from
     https://github.com/AbyssalEntity/D3RPC/releases
  2. Unpack it and copy the src folder (and any CMakeLists.txt or cmake folder
     in the zip) onto your NSD3Recomp folder. Replace the files it asks about.
  3. Build NSD3Recomp again. If your setup is finished, this is only the build.
  4. Add the lines from settings/mods.txt to <data folder>/saves/mods.txt.
     Keep the lines already in that file. The sheet lines are optional.
  5. Start the game, load a hero, enter a world and pick a difficulty. Wait
     about 15 seconds, then open your own profile in Discord.

  The Discord application 962491557716566056 already holds every picture.
  You do not need to touch the Discord developer page.

FULL STEPS, SETTINGS AND HELP
  Full install steps, every setting, the optional bot sheet, buttons,
  troubleshooting and picture keys are in INSTALL.md:
  https://github.com/AbyssalEntity/D3RPC/blob/main/INSTALL.md

  The tools in tools/ are Linux shell scripts. Windows helper tools are
  planned for a later release; on Windows, edit saves/mods.txt by hand.

LICENCE
  The game code here is NSD3Recomp's, GPL-3.0-or-later. The pictures come from
  the owner's own copy of the game for their own profile. Do not sell them.
