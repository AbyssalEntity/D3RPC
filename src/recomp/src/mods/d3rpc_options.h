// D3RPC: the rows on the in-game Mods > D3RPC page.
// Included at the end of mod_rows.h, inside namespace D3ModRows.
static const char * const kD3RpcRows[][3] = {
    {"Discord presence", "on discord",
     "Show your hero on your Discord profile. Needs the Discord program running."},
    {"Private presence", "on discord_private",
     "Show only Playing Diablo III on your Discord profile, also in menus. The board sheet is separate."},
    {"Hide in menus", "on discord_hide_menus",
     "Show no Discord card while you are in the menus. Wins over Private presence."},
    {"ACT and Rift images", "on discord_act_images",
     "Use the act or rift picture instead of the large picture below, when the hero is in an act or rift."},
    {"Large picture", "set discord_image game=Game|act1=Act I|act2=Act II|act3=Act III|act4=Act IV|act5=Act V|rift=Rift",
     "The large picture on your Discord profile for places without an act or rift picture."},
    {"Difficulty language", "set discord_language en=English|de=German|fr=French|es=Spanish|it=Italian|pl=Polish|ru=Russian|ko=Korean|zh=Chinese|zh-TW=Traditional Chinese",
     "The language of the difficulty name on your Discord profile."},
    {"Board sheet", "set sheet_enabled -1=On|0=Off",
     "Send hero data to the board bot. Needs sheet_url and sheet_key in mods.txt. On by default."},
    {"Server invites", "set host_invites -1=On|0=Off",
     "Let guests join your online server with a join code. Needs host_url and host_key in mods.txt. On by default."},
    {"Send passcode", "on host_passcode",
     "Send the server passcode to the bot for guests. Off by default; guests ask for the passcode."},
};
