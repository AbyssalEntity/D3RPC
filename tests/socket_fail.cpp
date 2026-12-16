#include "presence_activity.h"
#include "sheet_json.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <chrono>
#include <thread>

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

int main()
{
    const char * szMs = getenv("SOCKET_FAIL_MS");
    const int nMs = szMs && *szMs ? atoi(szMs) : 2000;
    D3PresenceActivity t = {"New Tristram", "Necro \xc2\xb7 LVL 70", 0, 0, "game", "The Fallen Star", "", ""};
    d3_presence(&t);
    std::this_thread::sleep_for(std::chrono::milliseconds(nMs > 0 ? nMs : 1000));
    fflush(stdout);
    fflush(stderr);
    _Exit(0);
}
