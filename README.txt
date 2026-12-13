D3RPC - a custom Discord Rich Presence for Diablo III on NSD3Recomp
===================================================================

WHAT THIS IS
  D3RPC changes what Discord shows on your profile while the game runs.
  That is all it does. It does not change the game: no items, no cheats, no
  levels, no settings, no save files. With Discord closed the game plays as
  it did before.

  On your profile it shows:
  line 1          the area and its act            The Forsaken Nave · Act 1
  line 2          class, level, Paragon           Necro · LVL 16 · Paragon 12
  bar under them  experience in this level (36 of 100), or the players (2 of 4)
  large picture   the game icon; hover it for the mission here (bounty or quest)
  small picture   the difficulty's medallion; hover it for "Torment VI"

  The icon beside your name in a voice channel is the Discord application's
  own icon. It is set once on the application, not by the game.


BEFORE YOU START - THE GAME MUST WORK FIRST
  D3RPC is a small change to NSD3Recomp's source. It cannot fix a broken game.
  Have all of this ready and working:

  - NSD3Recomp 0.4.57, unpacked in a folder.
    Its zip holds the toolchain you need to build.
  - Your own copy of the game, which NSD3Recomp needs for setup and play: the
    PS4 folder CUSA00242 (or CUSA00243, CUSA00433, CUSA00434), or the Switch
    .nup. NSD3Recomp has no game files of its own.
  - A finished NSD3Recomp setup, so that <data folder>/saves exists. The game
    reads mods.txt from that folder. <data folder> is "recompdata" beside the
    launcher (NSD3Recomp.exe or NSD3Recomp.sh), unless the setup was started with
    --data=<folder>. It holds saves/ and logs/.
  - About 40 GB free for the setup, plus the build.
  - The Discord program open and signed
    in on the same computer.

  Test it first: start NSD3Recomp and load a hero. If that fails, fix that
  before you add D3RPC.

  The five files in this zip replace files that NSD3Recomp 0.4.57 already has.


WHICH FILE
  D3RPC-linux-<version>.zip     for NSD3Recomp that you build on Linux or macOS
  D3RPC-windows-<version>.zip   for NSD3Recomp that you build on Windows
  Both hold the same five files: the code talks through a named pipe on Windows
  and through a socket on Linux, so one set of files serves both. Take the zip
  that matches the system you build on.


INSTALL - FIVE STEPS
  1. Download the zip for your system with the links in the v0.4.57-1 release
     notes, or from the release/ folder of the repository:
       https://github.com/AbyssalEntity/D3RPC
  2. Unpack it. You get one folder, D3RPC, with README.txt, MANIFEST.txt,
     settings and src.
  3. Copy the src folder onto your NSD3Recomp folder.
       Windows: "Replace the files in the destination".
       macOS: Merge, then Replace.
       Linux: merge and replace.
     The folders have the same layout, so only the files in FILES below change.
     Nothing else in your NSD3Recomp folder is touched.
  4. Build NSD3Recomp again, the way you built it before. If your setup is
     already finished, this is only the build step: not the long setup again.
  5. Add the four lines of settings/mods.txt to <data folder>/saves/mods.txt.
     Keep the lines that are already there.

  Then: start the game, load a hero, enter a world, pick a difficulty. Wait 15
  seconds and open your own profile in Discord.

  In the menus there is no difficulty, so the small picture is empty there.
  That is right. It appears in a world.

  Everything on the Discord side is already done: the application
  962491557716566056 holds every picture. You do not touch the developer page.


FILES
  src/recomp/src/mods/presence.cpp          what your profile says
  src/recomp/src/host/discord.cpp           talks to the Discord program
  src/recomp/src/host/presence_activity.h   the text rules and difficulty names
  src/recomp/src/host/mod_settings.cpp      one rule for reading on/off settings
  src/recomp/src/compat/d3_mod_settings.h   that rule, in the shared header
  settings/mods.txt                         the four lines for saves/mods.txt
  MANIFEST.txt                              each file's size and checksum

  This zip is built for the NSD3Recomp release in VERSION. That release was
  tested: the game built and started, and the presence was sent. The Windows
  drop was also built and run on 0.4.57 on Linux with a compatibility layer: it runs, but the
  presence cannot connect there, because the Windows code opens a named pipe
  and the Discord program on Linux listens on a socket.
  On an older release the drop also carries the build wiring.


SETTINGS
  discord = 1                        on; 0, off or false turn it off
  discord_app = 962491557716566056   the Discord application it shows under
  discord_image = game               the large picture's name
  discord_act_images = 0            1: the act's art (act1..act5) or rift instead

  The game reads the file again within a second: no restart for a new value.


IF SOMETHING IS WRONG
  - No presence at all: is the Discord program open and signed in? The game log
    (<data folder>/logs/d3.log) must say "discord: connected". The line
    "Discord isn't running (or has no IPC socket); trying again every 15
    seconds" means the game cannot reach Discord.
  - Windows zip on Linux: the game runs, but the presence cannot
    connect, because a named pipe and a Linux socket do not meet. Use the Linux
    zip, or add a bridge between the Windows pipe and the Linux Discord socket.
  - No small picture: the key on the app must be exactly the file name
    (diff_torment6). Press Ctrl+R in Discord to drop its picture cache.
  - No difficulty at all in the menus: that is right. Be in a world.
  - The build fails after the drop: the five files must match NSD3Recomp
    0.4.57. Take the zip from this release, or run tools/sync.py on the release
    you use.
  - A quick check: tools/check.sh <data folder> prints the settings it finds, the
    picture key each name needs, and the last discord: lines of the game log.


PICTURES - ONLY FOR YOUR OWN DISCORD APPLICATION
  The pictures are not in this zip. They are in D3RPC-assets.zip (at the top of
  that zip, each under the key of its own file name), and you need them only if
  you make your own application in Discord: upload each file under the key of
  the same name (diff_normal, diff_torment1 ... diff_torment16, game, act1 ...
  act5), set game-1024.jpg as the App Icon, then put its id in discord_app.
  The voice-channel icon beside your name is that application's icon.


LICENCE
  The game code here is NSD3Recomp's, GPL-3.0-or-later, and these files keep
  that licence. The pictures come from the owner's own copy of the game, for
  their own profile. Do not sell them.
