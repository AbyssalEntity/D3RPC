D3RPC - a custom Discord Rich Presence for Diablo III on NSD3Recomp
===================================================================

WHAT IT IS
  D3RPC changes what Discord shows on your profile while the game runs. Nothing
  else: no items, no cheats, no levels, no settings, no save files. With Discord
  closed, the game plays as before.

  On your profile it shows:
  line 1          where you are. In the story: the area and its act, the place you
                  are in (The Forsaken Nave · Act 1). In a rift: the rift
                  (Greater Rift 87, Nephalem Rift).
  line 2          who you are: class, level, Paragon, and HC for a Hardcore hero
                  (Necro · LVL 16 · Paragon 12)
  bar under them  one number: the players in a party (2 of 4), else the rift's
                  progress (63 of 100), else this level's experience (36 of 100).
                  At 70 with no party and no rift there is no bar.
  large picture   the game icon; hover it for the mission here (bounty or quest)
  small picture   the difficulty's medallion; hover it for "Torment VI"

  All 20 difficulties have their own medallion. The icon beside your name in a
  voice channel is the Discord application's own icon, not the game's.


WHAT YOU NEED
  1. NSD3Recomp, unpacked in a folder. Its zip holds the toolchain you need to build.
  2. Your own copy of the game: the PS4 folder CUSA00242 (or CUSA00243,
     CUSA00433, CUSA00434), or the Switch .nup.
  3. A finished NSD3Recomp setup, so <data folder>/saves exists. The data folder
     is "recompdata" beside the launcher, unless the setup used --data=<folder>.
  4. About 40 GB free for the setup, plus the build.
  5. The Discord program open and signed
     in on the same computer.

  Start NSD3Recomp and load a hero before you add D3RPC. If that does not work,
  fix it first: D3RPC cannot make a broken install work.


INSTALL
  1. Download D3RPC-linux.zip or D3RPC-windows.zip from
     https://github.com/AbyssalEntity/D3RPC/releases. Take the one for the
     system you build on: each holds that system's Discord code.
  2. Unpack it. You get one folder, D3RPC, with README.txt, MANIFEST.txt,
     settings, src and tools.
  3. Copy the src folder onto your NSD3Recomp folder.
       Windows: "Replace the files in the destination".
       Linux: merge and replace.
     Only five files change; nothing else in your NSD3Recomp folder is touched.
  4. Build NSD3Recomp again, the way you built it before. If your setup is
     already finished, this is only the build step.
  5. Add the four lines of settings/mods.txt to <data folder>/saves/mods.txt.
     Keep the lines that are already there.

  Then start the game, load a hero, enter a world, pick a difficulty. Wait 15
  seconds and open your own profile in Discord.

  The Discord side is already done: the application 962491557716566056 holds
  every picture. You do not touch the developer page.


SETTINGS
  discord = 1                        on; 0, off or false turn it off
  discord_app = 962491557716566056   the Discord application it shows under
  discord_image = game               the large picture's name
  discord_act_images = 0            1: the act's art (act1..act5) or rift instead
  discord_language = de             the difficulty's name in your language;
                                    leave it out for English
  diff_name_torment6 = ...          one difficulty's name by hand; it wins
                                    over the language

  The game reads the file again within a second: no restart for a new value.

  THE DIFFICULTY'S NAME IN YOUR LANGUAGE
  Set discord_language to de, fr, es, it, pl, ru, ko, zh or zh-TW. The small
  picture's hover then says "Qual VI", "Tourment VI" or "Мучение VI", the way
  the game's own picker says it in that language. To change one name only, add
  diff_name_ and the picture's key after it: diff_name_torment6 = Nightmare.


IF SOMETHING IS WRONG
  - No presence at all: is Discord open and signed in? The game log
    (<data folder>/logs/d3.log) must say "discord: connected". The line
    "Discord isn't running (or has no IPC socket)" means the game cannot reach
    Discord.
  - Windows zip on Linux: the game runs, but the presence cannot
    connect, because a Windows named pipe and a Linux socket do not meet. Use
    the Linux zip.
  - The build fails: the five files must match your NSD3Recomp source. Take the
    zip from the newest release.
  - A quick check: tools/check.sh finds your data folder and prints your
    settings, the picture key each name needs, the last discord: lines of the
    log, and whether the Discord program is open. Give it the folder as a path
    if it picks the wrong one.
  - Changing the settings without the game: tools/settings.sh shows a menu;
    list, get <name>, set <name>=<value> and unset <name> do one thing each.
    Every other line in the file stays as it is.
  - Where is my data folder? tools/find-data.sh prints the one it found, and
    lists the others when there are several.


FILES (all five replace files NSD3Recomp already has)
  src/recomp/src/mods/presence.cpp          what your profile says
  src/recomp/src/host/discord.cpp           talks to the Discord program
  src/recomp/src/host/presence_activity.h   the text rules and difficulty names
  src/recomp/src/host/mod_settings.cpp      one rule for reading on/off settings
  src/recomp/src/compat/d3_mod_settings.h   that rule, in the shared header
  settings/mods.txt                         the four lines for saves/mods.txt
  tools/check.sh                            shows the settings, the picture
                                            keys and the log lines
  tools/find-data.sh                        finds the game's data folder
  tools/settings.sh                         changes the settings in a terminal
  MANIFEST.txt                              each file's size and checksum

  The three tools are shell scripts: they run on Linux. On Windows,
  read them for the file paths, or change the settings by hand.


PICTURES - ONLY FOR YOUR OWN DISCORD APPLICATION
  D3RPC-assets.zip holds the pictures, at the top of the zip, each under the key
  of its own file name. Upload them in Discord, set game-1024.jpg as the App
  Icon, then put your application's id in discord_app.


MORE
  https://github.com/AbyssalEntity/D3RPC/blob/main/docs/technical.md explains
  the files, the keys sent to Discord, the mission-name guard and how the drop
  follows new NSD3Recomp releases.


LICENCE
  The game code here is NSD3Recomp's, GPL-3.0-or-later, and these files keep
  that licence. The pictures come from the owner's own copy of the game, for
  their own profile. Do not sell them.
