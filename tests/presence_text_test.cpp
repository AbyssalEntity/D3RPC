#include "d3rpc_settings.h"
#include "presence_activity.h"

#include <stdio.h>
#include <string.h>
#include <string>

namespace {

int s_nFailed;
int s_nChecks;

bool IsUtf8(const char * szText)
{
    for (const unsigned char * p = (const unsigned char *)szText; *p;)
    {
        int nLen = *p < 0x80 ? 1 : (*p & 0xE0) == 0xC0 ? 2 : (*p & 0xF0) == 0xE0 ? 3 : (*p & 0xF8) == 0xF0 ? 4 : 0;
        if (!nLen)
        {
            return false;
        }
        for (int i = 1; i < nLen; i++)
        {
            if (!p[i] || (p[i] & 0xC0) != 0x80)
            {
                return false;
            }
        }
        p += nLen;
    }
    return true;
}

void Check(const char * szWhat, const char * szLine, size_t cbLimit = 128)
{
    s_nChecks++;
    const size_t nLen = strlen(szLine);
    bool bOk = nLen < cbLimit && IsUtf8(szLine);

    if (nLen >= 3 && strcmp(szLine + nLen - 3, "\xc2\xb7") == 0)
    {
        bOk = false;
    }
    if (nLen && szLine[nLen - 1] == ' ')
    {
        bOk = false;
    }
    if (!bOk)
    {
        s_nFailed++;
        printf("FAIL %-34s %3zu bytes  %s\n", szWhat, nLen, szLine);
        return;
    }
    printf("ok   %-34s %3zu bytes  %s\n", szWhat, nLen, szLine);
}

void CheckName(const char * szWhat, const char * szName, bool bWant)
{
    s_nChecks++;
    const bool bGot = D3PresenceNameUsable(szName);
    if (bGot == bWant)
    {
        printf("ok   %-34s %s\n", szWhat, bGot ? "shown" : "hidden");
        return;
    }
    s_nFailed++;
    printf("FAIL %-34s wanted %s, got %s\n", szWhat, bWant ? "shown" : "hidden", bGot ? "shown" : "hidden");
}

void CheckMenus(const char * szWhat, bool bHide, bool bPrivate, bool bIdle,
                bool bWantShow, const char * szWant)
{
    D3PresenceActivity tActivity = {};
    const bool bShow = D3PresenceMenusActivity(bHide, bPrivate, bIdle, tActivity);
    s_nChecks++;
    bool bOk = bShow == bWantShow;
    if (bOk && bShow)
    {
        bOk = tActivity.szDetails && strcmp(tActivity.szDetails, szWant) == 0 &&
              tActivity.szState && !tActivity.szState[0] &&
              tActivity.szLargeImage && !tActivity.szLargeImage[0] &&
              tActivity.szLargeText && !tActivity.szLargeText[0] &&
              tActivity.szSmallImage && !tActivity.szSmallImage[0] &&
              tActivity.szSmallText && !tActivity.szSmallText[0] &&
              tActivity.nParty == 0 && tActivity.nPartyMax == 0;
    }
    if (bOk)
    {
        printf("ok   %-34s %s\n", szWhat, bShow ? szWant : "no card");
        return;
    }
    s_nFailed++;
    printf("FAIL %-34s wanted show=%d \"%s\", got show=%d\n", szWhat,
           bWantShow ? 1 : 0, bWantShow ? szWant : "no card", bShow ? 1 : 0);
}

void CheckSwitch(const char * szValue, bool bWantOn)
{
    s_nChecks++;
    const bool bGotOn = d3_mod_text_on(szValue) != 0;
    const char * szShown = szValue ? szValue : "(unset)";
    if (bGotOn == bWantOn)
    {
        printf("ok   switch %-26s %s\n", szShown, bGotOn ? "on" : "off");
        return;
    }
    s_nFailed++;
    printf("FAIL switch %-26s wanted %s, got %s\n", szShown, bWantOn ? "on" : "off", bGotOn ? "on" : "off");
}

std::string Where(const char * szArea, int nAct)
{
    char szLine[128] = "";
    D3PresenceAddPart(szLine, sizeof szLine, szArea);
    if (nAct)
    {
        char szAct[16];
        snprintf(szAct, sizeof szAct, "Act %d", nAct);
        D3PresenceAddPart(szLine, sizeof szLine, szAct);
    }
    return szLine;
}

std::string Hover(int nDifficulty)
{
    return D3PresenceDifficulty(nDifficulty);
}

std::string Who(const char * szClass, int nLevel, int nParagon)
{
    char szLine[128] = "";
    D3PresenceAddPart(szLine, sizeof szLine, szClass);
    char szPart[32];
    snprintf(szPart, sizeof szPart, "LVL %d", nLevel);
    D3PresenceAddPart(szLine, sizeof szLine, szPart);
    if (nParagon > 0)
    {
        snprintf(szPart, sizeof szPart, "Paragon %d", nParagon);
        D3PresenceAddPart(szLine, sizeof szLine, szPart);
    }
    return szLine;
}

}

int main()
{

    const char * kAreas[] = {
        "The Pandemonium Fortress Level 2",
        "The Battlefields of Eternity",
        "Ruins of the Sescheron Hell Gate",
        "The Ruins of Corvus",
        "Realm of the Banished",
        "Cathedral of the Damned",
        "The Silver Spire Level 1",
        "Desolate Sands",
    };
    for (const char * szArea : kAreas)
    {
        Check("area and act", Where(szArea, 1).c_str());
    }
    Check("no area, no act", Where("", 0).c_str());
    Check("area only", Where("The Forsaken Nave", 0).c_str());
    Check("act only", Where("", 3).c_str());
    Check("act 5", Where("Westmarch", 5).c_str());

    std::string sLong = "The Forsaken Nave of the Eternal Cathedral Beneath the Ruined Keep of New Tristram and Beyond";
    Check("95-char custom zone", Where(sLong.c_str(), 1).c_str());
    sLong += " With Souls of the Damned and Ashes of the Fallen and More";
    Check("155-char custom zone", Where(sLong.c_str(), 1).c_str());

    for (int nChars = 108; nChars <= 126; nChars++)
    {
        std::string sUmlaut(nChars, 'x');
        sUmlaut += "\xc3\xa9\xc3\xa9\xc3\xa9";
        char szWhat[48];
        snprintf(szWhat, sizeof szWhat, "%d ascii then é", nChars);
        Check(szWhat, Where(sUmlaut.c_str(), 1).c_str());
    }

    {
        std::string sCut(120, 'x');
        sCut += "\xf0\x9f";
        Check("120 ascii then cut 4-byte", Where(sCut.c_str(), 1).c_str());
        char szHover[128] = "";
        D3PresenceAppend(szHover, sizeof szHover, sCut.c_str());
        Check("append: text cut mid-character", szHover);
    }

    const char * kClasses[] = {"Necro", "Barb", "WD", "DH", "Wiz", "Monk", "Crus"};
    for (const char * szClass : kClasses)
    {
        Check("class, LVL 70, Paragon 2000", Who(szClass, 70, 2000).c_str());
    }
    Check("LVL 70, no Paragon", Who("Necro", 70, 0).c_str());
    Check("Paragon 99999", Who("Necro", 70, 99999).c_str());
    Check("no class, no level", Who("", 0, 0).c_str());

    for (int nDifficulty = -1; nDifficulty <= 20; nDifficulty++)
    {
        const std::string sHover = Hover(nDifficulty);
        char szWhat[48];
        snprintf(szWhat, sizeof szWhat, "hover, difficulty %d", nDifficulty);
        Check(szWhat, sHover.c_str());
        const bool bWantName = nDifficulty >= 0 && nDifficulty <= 19;
        s_nChecks++;
        if ((!sHover.empty()) == bWantName)
        {
            printf("ok   %-34s \"%s\"\n", szWhat, sHover.c_str());
        }
        else
        {
            s_nFailed++;
            printf("FAIL %-34s \"%s\", wanted %s\n", szWhat, sHover.c_str(), bWantName ? "a name" : "empty");
        }
    }
    s_nChecks++;
    if (strcmp(Hover(9).c_str(), "Torment VI") == 0 && strcmp(Hover(19).c_str(), "Torment XVI") == 0
        && strcmp(Hover(0).c_str(), "Normal") == 0 && strcmp(Hover(3).c_str(), "Master") == 0)
    {
        printf("ok   %-34s Torment VI, Torment XVI, Normal, Master\n", "hover names");
    }
    else
    {
        s_nFailed++;
        printf("FAIL %-34s %s / %s / %s / %s\n", "hover names", Hover(9).c_str(), Hover(19).c_str(),
               Hover(0).c_str(), Hover(3).c_str());
    }

    struct LangCase { const char * szLang; int nDifficulty; const char * szWant; };
    const LangCase kLang[] = {
        {"en", 9, "Torment VI"},     {"en-US", 0, "Normal"},   {"", 9, "Torment VI"},
        {"de", 9, "Qual VI"},        {"deDE", 19, "Qual XVI"}, {"de-DE", 3, "Meister"},
        {"fr", 9, "Tourment VI"},    {"frFR", 3, "Ma\xc3\xaetre"},
        {"es", 9, "Tormento VI"},    {"it", 4, "Tormento I"},
        {"pl", 9, "Udr\xc4\x99ka VI"},
        {"ru", 9, "\xd0\x9c\xd1\x83\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 VI"},
        {"ko", 9, "\xea\xb3\xa0\xed\x96\x89 VI"},
        {"zhCN", 9, "\xe6\x8a\x98\xe7\xa3\xa8 VI"},
        {"zhTW", 9, "\xe8\x8b\xa6\xe7\x97\x9b VI"},
        {"zh-Hant", 9, "\xe8\x8b\xa6\xe7\x97\x9b VI"},   {"zh", 9, "\xe6\x8a\x98\xe7\xa3\xa8 VI"},
        {"xx", 9, "Torment VI"},     {"de", 25, ""},
    };
    for (const LangCase & c : kLang)
    {
        char szName[64] = "(none)";
        D3PresenceDifficultyName(szName, sizeof szName, c.nDifficulty, c.szLang);
        s_nChecks++;
        char szWhat[64];
        snprintf(szWhat, sizeof szWhat, "%s, difficulty %d", *c.szLang ? c.szLang : "(empty)", c.nDifficulty);
        if (strcmp(szName, c.szWant) == 0)
        {
            printf("ok   %-34s \"%s\"\n", szWhat, szName);
        }
        else
        {
            s_nFailed++;
            printf("FAIL %-34s \"%s\", wanted \"%s\"\n", szWhat, szName, c.szWant);
        }
        Check(szWhat, szName);
    }

    struct StepCase { int nIn, nWant; };
    const StepCase kSteps[] = {
        {-5, 0},  {0, 0},  {1, 0},  {2, 0},  {3, 3},  {4, 3},  {5, 3},  {6, 6},
        {62, 60}, {98, 96}, {99, 99}, {100, 100}, {101, 100}, {1000, 100},
    };
    for (const StepCase & c : kSteps)
    {
        const int nGot = D3PresenceProgressStep(c.nIn);
        s_nChecks++;
        char szWhat[48];
        snprintf(szWhat, sizeof szWhat, "bar step, %d%%", c.nIn);
        if (nGot == c.nWant)
        {
            printf("ok   %-34s %d of 100\n", szWhat, nGot);
        }
        else
        {
            s_nFailed++;
            printf("FAIL %-34s %d of 100, wanted %d\n", szWhat, nGot, c.nWant);
        }
    }

    struct RiftCase { bool bGreater; int nTier; const char * szWant; };
    const RiftCase kRifts[] = {
        {false, 0, "Nephalem Rift"},   {false, 87, "Nephalem Rift"},
        {true, 87, "Greater Rift 87"}, {true, 1, "Greater Rift 1"},
        {true, 150, "Greater Rift 150"}, {true, 0, "Greater Rift"},
        {true, 151, "Greater Rift"},   {true, -1, "Greater Rift"},
    };
    for (const RiftCase & c : kRifts)
    {
        char szLine[64] = "";
        D3PresenceRiftLine(szLine, sizeof szLine, c.bGreater, c.nTier);
        s_nChecks++;
        char szWhat[48];
        snprintf(szWhat, sizeof szWhat, "%s, tier %d", c.bGreater ? "greater" : "nephalem", c.nTier);
        if (strcmp(szLine, c.szWant) == 0)
        {
            printf("ok   %-34s \"%s\"\n", szWhat, szLine);
        }
        else
        {
            s_nFailed++;
            printf("FAIL %-34s \"%s\", wanted \"%s\"\n", szWhat, szLine, c.szWant);
        }
        Check(szWhat, szLine);
    }

    CheckName("NULL name", NULL, false);
    CheckName("empty name", "", false);
    CheckName("quest SNO error text", "Invalid Quest SNO passed to QuestsGetUIName", false);
    CheckName("lower case invalid", "invalid quest", false);
    CheckName("raw UI key", "UI_QUEST_FALLEN_STAR", false);
    CheckName("raw quest key", "Quest_FallenStar", false);
    CheckName("n/a", "n/a", false);
    CheckName("None", "None", false);
    CheckName("question mark", "?", false);
    CheckName("control character", "The Fallen\nStar", false);
    CheckName("delete character", "The Fallen\x7f Star", false);
    CheckName("continuation byte first", "\x80" "Fallen", false);
    CheckName("0xFF byte", "\xff" "Fallen", false);
    CheckName("overlong pair", "\xc0" "\xaf" "Fallen", false);
    CheckName("broken UTF-8", "The Fallen \xc3", false);
    CheckName("UTF-8 cut at the end", "The Fallen \xf0\x9f\x98", false);
    CheckName("leading space", " The Fallen Star", false);
    CheckName("leading exclamation", "!Fallen", false);
    CheckName("leading hash", "#Fallen", false);
    CheckName("only spaces", "   ", false);
    CheckName("tab", "\t", false);
    CheckName("campaign quest", "The Fallen Star", true);
    CheckName("campaign quest 2", "A Royal Audience", true);
    CheckName("bounty", "Bounty: The Cursed Cellar", true);
    CheckName("bounty 2", "Kill Ghom in the Larder", true);
    CheckName("name with e-acute", "The Cellar of the Sorceress \xc3\xa9", true);
    CheckName("name with emoji", "The Fallen \xf0\x9f\x98\x80", true);
    CheckName("the word false", "false", true);

    CheckSwitch(NULL, false);
    CheckSwitch("", false);
    CheckSwitch("0", false);
    CheckSwitch("-", false);
    CheckSwitch("off", false);
    CheckSwitch("OFF", false);
    CheckSwitch("Off", false);
    CheckSwitch("false", false);
    CheckSwitch("False", false);
    CheckSwitch("FALSE", false);
    CheckSwitch(" false ", false);
    CheckSwitch("\tfalse\r\n", false);
    CheckSwitch("  0  ", false);
    CheckSwitch("  ", false);
    CheckSwitch("1", true);
    CheckSwitch("on", true);
    CheckSwitch("true", true);
    CheckSwitch("yes", true);
    CheckSwitch("no", true);
    CheckSwitch("00", true);
    CheckSwitch("falsey", true);
    CheckSwitch("offside", true);
    CheckSwitch("0.0", true);
    CheckSwitch("disabled", true);

    CheckMenus("menus: normal", false, false, false, true, "In the menus");
    CheckMenus("menus: idle", false, false, true, true, "Idle in the menus");
    CheckMenus("menus: private", false, true, false, true, "Playing Diablo III");
    CheckMenus("menus: private and idle", false, true, true, true, "Playing Diablo III");
    CheckMenus("menus: hide wins over normal", true, false, false, false, "");
    CheckMenus("menus: hide wins over private", true, true, false, false, "");
    CheckMenus("menus: hide wins over idle", true, false, true, false, "");
    {
        D3PresenceActivity tPrivate = D3PresencePrivateActivity();
        const bool bOk = tPrivate.szDetails && strcmp(tPrivate.szDetails, "Playing Diablo III") == 0 &&
                         tPrivate.szState && !tPrivate.szState[0] &&
                         tPrivate.szLargeImage && !tPrivate.szLargeImage[0] &&
                         tPrivate.szLargeText && !tPrivate.szLargeText[0] &&
                         tPrivate.szSmallImage && !tPrivate.szSmallImage[0] &&
                         tPrivate.szSmallText && !tPrivate.szSmallText[0] &&
                         tPrivate.nParty == 0 && tPrivate.nPartyMax == 0;
        s_nChecks++;
        if (bOk)
        {
            printf("ok   %-34s Playing Diablo III\n", "private activity fields");
        }
        else
        {
            s_nFailed++;
            printf("FAIL %-34s fields not empty\n", "private activity fields");
        }
    }

    printf("\n%d checks, %d failed\n", s_nChecks, s_nFailed);
    return s_nFailed ? 1 : 0;
}
