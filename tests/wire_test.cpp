// Sends one presence through the real host (src/host/discord.cpp) to whatever Discord
// program is listening, so a test can read the JSON that goes on the wire: the lines, the
// picture keys, the difficulty's name in a language, and the optional buttons.
//
// The presence text is made the way src/mods/presence.cpp makes it. The settings are the
// test's own: d3_mod_str is stubbed here (the real one needs the game's tree). WIRE_HOLD sets
// how many seconds the test stays alive (default 3) so the reconnect test can watch it.
//
//   ./tests/wire_test.sh     builds this, runs tests/fake-discord.py, prints what arrived
#include "presence_activity.h"
#include "sheet_json.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <chrono>
#include <thread>

// The settings discord.cpp asks for. The test's values stand in for mods.txt.
extern "C" const char * d3_mod_str(const char * name)
{
    if (strcmp(name, "discord_app") == 0)
    {
        return "962491557716566056";
    }
    if (strcmp(name, "discord_image") == 0)
    {
        return "game";
    }
    const char * buttons = getenv("WIRE_BUTTONS");
    const bool bad = buttons && strcmp(buttons, "bad") == 0;
    const bool second = buttons && strcmp(buttons, "second") == 0;   // button 2 alone
    if (strcmp(name, "discord_button1") == 0)
    {
        if (bad)
        {
            return "Bad | http://insecure.example";
        }
        return second ? "" : "Invite | https://example.com/invite";
    }
    if (strcmp(name, "discord_button2") == 0)
    {
        return bad ? "" : "Join the server | https://discord.gg/example";
    }
    return "";
}

int main(int argc, char ** argv)
{
    const char * szLang = argc > 1 ? argv[1] : "de";
    const int nDifficulty = 9;   // Torment VI

    char szDifficulty[64];
    D3PresenceDifficultyName(szDifficulty, sizeof szDifficulty, nDifficulty, szLang);

    D3PresenceActivity t = {"The Forsaken Nave", "Necro \xc2\xb7 LVL 16", 36, 100, "", "The Fallen Star",
                            D3PresenceDifficultyKey(nDifficulty), szDifficulty};
    d3_presence(&t);
    // The host's thread connects and sends in the background: give it a moment (longer when
    // WIRE_HOLD lets the reconnect test watch a closed connection).
    const char * szHold = getenv("WIRE_HOLD");
    const int nHold = szHold && *szHold ? atoi(szHold) : 3;
    std::this_thread::sleep_for(std::chrono::seconds(nHold > 0 ? nHold : 1));
    char szUser[24] = "";
    d3_discord_user_id(szUser, sizeof szUser);
    printf("user: %s\n", szUser);
    printf("sent: %s / %s / %s\n", t.szDetails, t.szState, szDifficulty);
    fflush(stdout);
    fflush(stderr);
    _Exit(0);   // the host's thread waits up to 15 seconds at a normal exit, and this is a stub
}
