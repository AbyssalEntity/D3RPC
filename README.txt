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

  With the D3RPC board bot's address and key set (SETTINGS), the bot's /info
  command also shows the hero's name, four numbers and every equipped item.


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
  3. Copy the src folder (and any CMakeLists.txt or cmake folder the zip has)
     onto your NSD3Recomp folder.
       Windows: "Replace the files in the destination".
       Linux: merge and replace.
     The drop replaces the Discord files NSD3Recomp has and adds the new
     headers; nothing else in your NSD3Recomp folder is touched.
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
  sheet_url = https://.../sheet     the board bot's endpoint; leave it out to
                                    send nothing
  sheet_key = ...                   the key the bot checks (BOARD_SHEET_KEY)
  discord_button2 = Join | https://...    optional button on the profile card:
                                          the server invite; the useful one
  discord_button1 = ... | https://...     optional second button

  The game reads the file again within a second: no restart for a new value.

  THE DIFFICULTY'S NAME IN YOUR LANGUAGE
  Set discord_language to de, fr, es, it, pl, ru, ko, zh or zh-TW. The small
  picture's hover then says "Qual VI", "Tourment VI" or "Мучение VI", the way
  the game's own picker says it in that language. To change one name only, add
  diff_name_ and the picture's key after it: diff_name_torment6 = Nightmare.

  THE SHEET FOR THE BOT
  With sheet_url and sheet_key both set, the game posts the loaded hero's name,
  the character screen's Damage, Toughness and Healing, the main stat, and the
  names of the 13 equipped items to your bot: POST <sheet_url>, with the key in
  the X-Sheet-Key header. Discord's /info then shows them. It posts when the
  sheet changes, and again every 60 to 90 seconds; the bot keeps one for five
  minutes. With either line missing, nothing is built and nothing leaves the
  computer for it. It needs discord = 1 and the Discord program running: the
  sheet is keyed by the user id Discord gives the game. It reads no save file,
  and sends no item stats or tooltips. Linux needs the system TLS library at run
  time; Windows uses the system HTTP library.

  BUTTONS ON THE CARD
  discord_button1 and discord_button2 add up to two buttons under the
  presence. Each line is "Label | https://url": the label is 1 to 32
  characters, the URL must start with https:// and is at most 512 characters.
  An empty or wrong line adds no button, and the game log says so once. The
  buttons are links only: the card cannot run anything on the computer.
  Button 2 is the useful one: put the server invite there. The board shows
  with /board once the bot is in the server, so it needs no button.


IF SOMETHING IS WRONG
  - No presence at all: is Discord open and signed in? The game log
    (<data folder>/logs/d3.log) must say "discord: connected". The line
    "Discord isn't running (or has no IPC socket)" means the game cannot reach
    Discord.
  - Windows zip on Linux: the game runs, but the presence cannot
    connect, because a Windows named pipe and a Linux socket do not meet. Use
    the Linux zip.
  - The build fails: the drop's files must match your NSD3Recomp source. Take
    the zip from the newest release.
  - /info shows no gear: are sheet_url and sheet_key both set in mods.txt? The
    game log must say "sheet: posted the sheet (HTTP 200)". "the endpoint
    answered HTTP 403" means sheet_key is not the bot's BOARD_SHEET_KEY.
  - A quick check: tools/check.sh finds your data folder and prints your
    settings, the picture key each name needs, the last discord: lines of the
    log, and whether the Discord program is open. Give it the folder as a path
    if it picks the wrong one.
  - Changing the settings without the game: tools/settings.sh shows a menu;
    list, get <name>, set <name>=<value> and unset <name> do one thing each.
    Every other line in the file stays as it is.
  - Where is my data folder? tools/find-data.sh prints the one it found, and
    lists the others when there are several.


FILES (five replace files NSD3Recomp has; the two sheet headers are new)
  src/recomp/src/mods/presence.cpp          what your profile says, and the sheet
  src/recomp/src/host/discord.cpp           talks to the Discord program
  src/recomp/src/host/presence_activity.h   the text rules and difficulty names
  src/recomp/src/host/sheet_json.h          the sheet the bot's endpoint takes
  src/recomp/src/host/sheet_post.h          posts the sheet to the bot's endpoint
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
