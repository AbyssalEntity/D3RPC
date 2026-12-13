D3RPC pictures
==============

You only need these if you make your own Discord application. The application the
mod uses by default (962491557716566056) already holds every picture, uploaded
under the key of the same file name.

TO USE THEM ON YOUR OWN APPLICATION
  1. In Discord, open the Developer Portal and create a New Application.
  2. Rich Presence -> Art Assets. Upload each file under its key:
       game.png              -> game
       diff_normal.png       -> diff_normal
       diff_hard.png         -> diff_hard
       diff_expert.png       -> diff_expert
       diff_master.png       -> diff_master
       diff_torment1.png     -> diff_torment1      (Torment I)
       ...
       diff_torment16.png    -> diff_torment16     (Torment XVI)
       act1.jpg ... act5.jpg -> act1 ... act5      (only if discord_act_images = 1)
  3. General Information -> App Icon: upload game-1024.jpg, then Save Changes.
     That is the icon beside your name in voice channels.
  4. Put the new application's id in discord_app in saves/mods.txt.

  difficulty-sheet.png shows all 20 difficulty pictures together; it is not uploaded.

The pictures are cut from screens of the owner's own copy of the game, for their own
profile. Do not sell them.
