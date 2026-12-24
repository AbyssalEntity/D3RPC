D3RPC pictures
==============

D3RPC is an unofficial fan project. It is not affiliated with, endorsed by, or
sponsored by Blizzard Entertainment. Diablo III and its art are property of
Blizzard Entertainment.

You only need these if you make your own Discord application. The application the
mod uses by default (962491557716566056) already holds every picture, uploaded
under the key of the same file name.

All pictures are WebP files. The upload key is the file name without ".webp".

TO USE THEM ON YOUR OWN APPLICATION
  1. In Discord, open the Developer Portal and create a New Application.
  2. Rich Presence -> Art Assets. Upload each file under its key:
       game.webp              -> game
       diff_normal.webp       -> diff_normal
       diff_hard.webp         -> diff_hard
       diff_expert.webp       -> diff_expert
       diff_master.webp       -> diff_master
       diff_torment1.webp     -> diff_torment1      (Torment I)
       ...
       diff_torment16.webp    -> diff_torment16     (Torment XVI)
       act1.webp ... act5.webp -> act1 ... act5      (only if discord_act_images = 1)
       rift.webp              -> rift                 (only if discord_act_images = 1)
  3. General Information -> App Icon: upload game-1024.webp, then Save Changes.
     That is the icon beside your name in voice channels.
  4. Put the new application's id in discord_app in saves/mods.txt.

  difficulty-sheet.webp shows all 20 difficulty pictures together; it is not uploaded.

LICENSE AND OWNERSHIP
  These pictures are not covered by the GPL. They are cut from screens of the
  game or from official Blizzard Diablo III screenshots, for their own profile
  and for anyone playing the same game. Diablo III and its art are property of
  Blizzard Entertainment. Do not sell the pictures. To request removal of a
  picture, open an issue at https://github.com/AbyssalEntity/D3RPC/issues.
  See NOTICE.txt in this zip (or at the repository root).
