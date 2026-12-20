#include "sheet_post.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <chrono>
#include <thread>

extern "C" const char * d3_mod_str(const char * name)
{
    if (strcmp(name, "discord_app") == 0 || strcmp(name, "discord_image") == 0)
    {
        return "";
    }
    if (strcmp(name, "sheet_url") == 0)
    {
        return getenv("TEST_SHEET_URL") ? getenv("TEST_SHEET_URL") : "";
    }
    if (strcmp(name, "sheet_key") == 0)
    {
        return getenv("TEST_SHEET_KEY") ? getenv("TEST_SHEET_KEY") : "";
    }
    if (strcmp(name, "sheet_enabled") == 0)
    {
        return getenv("TEST_SHEET_ENABLED") ? getenv("TEST_SHEET_ENABLED") : "";
    }
    return "";
}

static int s_bad;

static void Check(bool bOk, const char * szWhat)
{
    if (!bOk)
    {
        printf("FAIL: %s\n", szWhat);
        s_bad++;
    }
}

static void ParseChecks()
{
    using d3_sheet_host::ParseUrl;
    char szWhy[160];
    d3_sheet_host::ParsedUrl t;
    Check(ParseUrl("https://abc.example.com/sheet", t, szWhy, sizeof szWhy) && t.bHttps &&
              t.nPort == 443 && strcmp(t.szHost, "abc.example.com") == 0 &&
              strcmp(t.szPath, "/sheet") == 0,
          "an https address");
    Check(ParseUrl("http://127.0.0.1:8080/sheet", t, szWhy, sizeof szWhy) && !t.bHttps &&
              t.nPort == 8080 && strcmp(t.szPath, "/sheet") == 0,
          "an http address with a port");
    Check(ParseUrl("https://abc.example.com", t, szWhy, sizeof szWhy) && t.nPort == 443 &&
              strcmp(t.szPath, "/") == 0,
          "an address with no path");
    Check(!ParseUrl("ftp://abc/sheet", t, szWhy, sizeof szWhy), "a wrong scheme");
    Check(!ParseUrl("http://abc.example.com/sheet", t, szWhy, sizeof szWhy),
          "plain http to another host");
    Check(ParseUrl("http://localhost:8080/sheet", t, szWhy, sizeof szWhy),
          "plain http to localhost");
    Check(!ParseUrl("https://abc/sheet?x=1", t, szWhy, sizeof szWhy), "a query");
    Check(!ParseUrl("https://abc:0/sheet", t, szWhy, sizeof szWhy), "port 0");
    Check(!ParseUrl("https://abc:70000/sheet", t, szWhy, sizeof szWhy), "a port over 65535");
    Check(!ParseUrl("https://user@abc/sheet", t, szWhy, sizeof szWhy), "a user name");
    Check(d3_sheet_host::SheetSignature("key", 0, "The quick brown fox jumps over the lazy dog", 43) ==
              "3e8220d933ef4d88a72a436f2de3fc9c93aed557553dbffd2788a826281a37e3",
          "HMAC-SHA256 known vector");
    {
        const std::string sLong(100, 'a');
        Check(d3_sheet_host::SheetSignature(sLong.c_str(), 1700000000, "{}", 2) ==
                  "a5d3d8d77e447fff1dba60fce0f63d692f8765d0db57e9467e40c7b3fca6f9ef",
              "HMAC-SHA256 long key");
    }
    Check(d3_sheet_host::SheetSignature("key", 0, "", 0) ==
              "cdfd1fb8520008d65b531f947ea5e6647c8f290a57b3f7cca5e7f402a9506bcc",
          "HMAC-SHA256 empty body");
    Check(d3_sheet_host::StatusOf("HTTP/1.1 200 OK\r\n", 17) == 200, "status 200");
    Check(d3_sheet_host::StatusOf("HTTP/1.1 403 Forbidden\r\n", 24) == 403, "status 403");
    Check(d3_sheet_host::StatusOf("HTTP/1.1 20", 11) == 0, "a status with two digits");
    Check(d3_sheet_host::StatusOf("nonsense", 8) == 0, "no status at all");

    d3_sheet_host::RememberUser("{\"cmd\":\"DISPATCH\",\"data\":{\"v\":1,\"user\":{\"id\":\"246810121416182022\","
                                "\"username\":\"x\"}},\"evt\":\"READY\"}");
    char szUser[24] = "";
    Check(d3_discord_user_id(szUser, sizeof szUser) == 18 &&
              strcmp(szUser, "246810121416182022") == 0,
          "the user id from a READY frame");
    d3_sheet_host::RememberUser("{\"data\":{\"user\":{\"id\":\"not-a-number\"}}}");
    Check(d3_discord_user_id(szUser, sizeof szUser) == 18 &&
              strcmp(szUser, "246810121416182022") == 0,
          "a bad READY frame keeps the old user id");
}

int main(int argc, char ** argv)
{
    if (argc > 1 && strcmp(argv[1], "--parse") == 0)
    {
        ParseChecks();
        if (s_bad)
        {
            return 1;
        }
        printf("sheet send test: the parser, the status reader and the READY user id are good\n");
        return 0;
    }

    d3_sheet_enabled();
    d3_sheet_enabled();

    static const char * const kSlots[D3_SHEET_SLOTS] = {
        "Head", "Torso", "Right Hand", "Left Hand", "Hands", "Waist", "Feet",
        "Shoulders", "Legs", "Bracers", "Left Finger", "Right Finger", "Neck",
    };
    static const char * const kNames[D3_SHEET_SLOTS] = {
        "Skull Grasp", "Immortal King's Stature", "Little Rogue", "The Slanderer", "Tasker and Theo",
        "The Witching Hour", "Ice Climbers", "Pauldrons of the Wastes", "Depth Diggers", "Strongarm Bracers",
        "Convention of Elements", "Unity", "Hellfire Amulet",
    };
    D3Sheet tSheet = {};
    tSheet.szUser = "246810121416182022";
    tSheet.szHero = "Sonya";
    tSheet.uDamage = 123456;
    tSheet.uToughness = 7890;
    tSheet.uHealing = 4321;
    tSheet.uMainStat = 999;
    tSheet.szClass = "Barbarian";
    tSheet.nLevel = 70;
    tSheet.nParagon = 812;
    tSheet.bHardcore = true;
    tSheet.uSeason = 34;
    tSheet.uPlayedSeconds = 123456;
    tSheet.bHasCurrency = true;
    tSheet.uGold = 123456789;
    tSheet.uBloodShards = 1200;
    tSheet.bHasSession = true;
    tSheet.uSessionMonsters = 100;
    tSheet.uSessionElites = 5;
    tSheet.uSessionGold = 50000;
    tSheet.bHasParty = true;
    tSheet.nParty = 1;
    tSheet.arParty[0] = "Tide";
    tSheet.uStats = D3_SHEET_STAT_ATTACK_SPEED | D3_SHEET_STAT_CRIT_CHANCE |
                    D3_SHEET_STAT_CRIT_DAMAGE | D3_SHEET_STAT_COOLDOWN_REDUCTION |
                    D3_SHEET_STAT_AREA_DAMAGE | D3_SHEET_STAT_LIFE |
                    D3_SHEET_STAT_ARMOR | D3_SHEET_STAT_ALL_RESIST;
    tSheet.flAttackSpeed = 1.8;
    tSheet.flCritChance = 55.0;
    tSheet.flCritDamage = 480.0;
    tSheet.flCooldownReduction = 35.0;
    tSheet.flAreaDamage = 80.0;
    tSheet.uLife = 650000;
    tSheet.uArmor = 9000;
    tSheet.uAllResist = 1200;
    tSheet.nActive = 1;
    tSheet.tActive[0].szName = "Bash";
    tSheet.tActive[0].szRune = "Punish";
    tSheet.nPassive = 1;
    tSheet.arPassive[0] = "Ruthless";
    tSheet.nItems = D3_SHEET_SLOTS;
    for (int i = 0; i < D3_SHEET_SLOTS; i++)
    {
        tSheet.tItems[i].szSlot = kSlots[i];
        tSheet.tItems[i].szName = kNames[i];
        tSheet.tItems[i].nQuality = 9;
        tSheet.tItems[i].bAncient = i == 0;
        tSheet.tItems[i].bPrimal = i == 0;
    }
    char szJson[D3_SHEET_MAX];
    if (D3SheetBuildJson(szJson, sizeof szJson, tSheet) == 0)
    {
        printf("FAIL: the test's own sheet did not build\n");
        return 1;
    }
    d3_sheet_host::RememberUser("{\"cmd\":\"DISPATCH\",\"data\":{\"v\":1,\"user\":{\"id\":\"246810121416182022\","
                                "\"username\":\"x\"}},\"evt\":\"READY\"}");
    d3_sheet(szJson);
    const char * szWait = getenv("TEST_SHEET_WAIT");
    const int nSeconds = szWait && *szWait ? atoi(szWait) : 2;
    std::this_thread::sleep_for(std::chrono::seconds(nSeconds));
    if (getenv("TEST_SHEET_CLEAR"))
    {
        d3_sheet(NULL);
        std::this_thread::sleep_for(std::chrono::seconds(2));
    }
    return 0;
}
