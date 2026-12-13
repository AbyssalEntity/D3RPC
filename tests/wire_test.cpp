// Sends one presence through the real host (src/host/discord.cpp) to whatever Discord
// program is listening, so a test can read the JSON that goes on the wire: the lines, the
// picture keys, and the difficulty's name in a language.
//
// The presence text is made the way src/mods/presence.cpp makes it. The settings are the
// test's own: d3_mod_str is stubbed here (the real one needs the game's tree).
//
//   ./tests/wire_test.sh     builds this, runs tests/fake-discord.py, prints what arrived
#include "presence_activity.h"

#include <stdio.h>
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
    // The host's thread connects and sends in the background: give it a moment.
    std::this_thread::sleep_for(std::chrono::seconds(3));
    printf("sent: %s / %s / %s\n", t.szDetails, t.szState, szDifficulty);
    return 0;
}
