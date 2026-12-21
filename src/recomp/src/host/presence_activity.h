#ifndef D3_PRESENCE_ACTIVITY_H
#define D3_PRESENCE_ACTIVITY_H

#include <stddef.h>
#include <stdio.h>
#include <string.h>

struct D3PresenceActivity
{
    const char * szDetails;
    const char * szState;
    int nParty;
    int nPartyMax;
    const char * szLargeImage;
    const char * szLargeText;
    const char * szSmallImage;
    const char * szSmallText;
};

extern "C" void d3_presence(const D3PresenceActivity * ptActivity);

static inline size_t D3PresenceCharLen(unsigned char c)
{
    return (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 1;
}

static inline void D3PresenceAppend(char * szLine, size_t cbLine, const char * szText)
{
    size_t nAt = strlen(szLine);
    for (const char * p = szText; p && *p;)
    {
        const size_t nLen = D3PresenceCharLen((unsigned char)*p);
        size_t nHave = 1;
        while (nHave < nLen && p[nHave])
        {
            nHave++;
        }
        if (nHave < nLen || nAt + nLen >= cbLine)
        {
            break;
        }
        memcpy(szLine + nAt, p, nLen);
        nAt += nLen;
        p += nLen;
    }
    szLine[nAt] = 0;
}

static inline void D3PresenceAddPart(char * szLine, size_t cbLine, const char * szPart)
{
    if (!szPart || !*szPart)
    {
        return;
    }
    const size_t nHave = strlen(szLine);
    const char * szSep = nHave ? " \xc2\xb7 " : "";
    const size_t nNeed = nHave + strlen(szSep) + D3PresenceCharLen((unsigned char)*szPart);
    if (nNeed >= cbLine)
    {
        return;
    }
    D3PresenceAppend(szLine, cbLine, szSep);
    D3PresenceAppend(szLine, cbLine, szPart);
    size_t nEnd = strlen(szLine);
    while (nEnd && szLine[nEnd - 1] == ' ')
    {
        szLine[--nEnd] = 0;
    }
}

static inline bool D3PresenceNameUsable(const char * szName)
{
    if (!szName || !*szName || *szName == ' ' || *szName == '!' || *szName == '#')
    {
        return false;
    }
    for (const unsigned char * p = (const unsigned char *)szName; *p;)
    {
        const size_t nLen = D3PresenceCharLen(*p);
        if (nLen == 1 && (*p < 0x20 || *p == 0x7F || *p >= 0x80))
        {
            return false;
        }
        if ((*p & 0xFE) == 0xC0)
        {
            return false;
        }
        if (nLen > 1)
        {

            const unsigned char c1 = p[1];
            if ((*p == 0xE0 && c1 < 0xA0) || (*p == 0xED && c1 >= 0xA0) ||
                (*p == 0xF0 && c1 < 0x90) || (*p == 0xF4 && c1 > 0x8F) || *p > 0xF4)
            {
                return false;
            }
        }
        for (size_t i = 1; i < nLen; i++)
        {
            if (!p[i] || (p[i] & 0xC0) != 0x80)
            {
                return false;
            }
        }
        p += nLen;
    }
    static const char * const kBad[] = {
        "Invalid", "invalid", "UI_", "Quest_", "n/a", "N/A", "None", "none", "?",
    };
    for (const char * szBad : kBad)
    {
        if (strstr(szName, szBad))
        {
            return false;
        }
    }
    return true;
}

static inline int D3PresenceProgressStep(int nPercent)
{
    if (nPercent <= 0)
    {
        return 0;
    }
    if (nPercent >= 100)
    {
        return 100;
    }
    return (nPercent / 3) * 3;
}

static inline void D3PresenceRiftLine(char * szOut, size_t cbOut, bool bGreater, int nTier)
{
    if (!szOut || !cbOut)
    {
        return;
    }
    if (!bGreater)
    {
        snprintf(szOut, cbOut, "Nephalem Rift");
        return;
    }
    if (nTier >= 1 && nTier <= 150)
    {
        snprintf(szOut, cbOut, "Greater Rift %d", nTier);
        return;
    }
    snprintf(szOut, cbOut, "Greater Rift");
}

static inline const char * D3PresenceDifficulty(int nHandicap)
{
    static const char * const kNames[] = {
        "Normal", "Hard", "Expert", "Master",
        "Torment I", "Torment II", "Torment III", "Torment IV", "Torment V", "Torment VI",
        "Torment VII", "Torment VIII", "Torment IX", "Torment X", "Torment XI", "Torment XII",
        "Torment XIII", "Torment XIV", "Torment XV", "Torment XVI",
    };
    const int nCount = (int)(sizeof kNames / sizeof kNames[0]);
    return nHandicap >= 0 && nHandicap < nCount ? kNames[nHandicap] : "";
}

struct D3PresenceLanguage
{
    const char * szCode;
    const char * szBase[4];
    const char * szTorment;
};

static inline char D3PresenceLower(char c)
{
    return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c;
}

static inline bool D3PresenceLanguageIs(const char * szLang, const char * szCode)
{
    for (const char * a = szLang, *b = szCode;; a++, b++)
    {
        if (!*b)
        {
            return true;
        }
        if (!*a || D3PresenceLower(*a) != *b)
        {
            return false;
        }
    }
}

static inline const D3PresenceLanguage * D3PresenceLanguageFind(const char * szLang)
{
    static const D3PresenceLanguage kLanguages[] = {
        {"en", {"Normal", "Hard", "Expert", "Master"}, "Torment"},
        {"de", {"Normal", "Schwer", "Experte", "Meister"}, "Qual"},
        {"fr", {"Normal", "Difficile", "Expert", u8"Maître"}, "Tourment"},
        {"es", {"Normal", u8"Difícil", "Experto", "Maestro"}, u8"Tormento"},
        {"it", {"Normale", "Difficile", "Esperto", "Maestro"}, u8"Tormento"},
        {"pl", {"Normalny", "Trudny", "Ekspert", "Mistrz"}, u8"Udręka"},
        {"ru", {u8"Обычный", u8"Сложный", u8"Эксперт", u8"Мастер"}, u8"Мучение"},
        {"ko", {u8"보통", u8"고급", u8"전문가", u8"달인"}, u8"고행"},
        {"zh", {u8"普通", u8"困难", u8"专家", u8"大师"}, u8"折磨"},
    };
    static const D3PresenceLanguage sTraditional = {
        "zh-tw", {u8"普通", u8"困難", u8"專家", u8"大師"}, u8"苦痛"};
    if (!szLang || !*szLang)
    {
        return &kLanguages[0];
    }

    if (D3PresenceLanguageIs(szLang, "zh") &&
        (strstr(szLang, "TW") || strstr(szLang, "tw") || strstr(szLang, "Hant") || strstr(szLang, "hant") ||
         strstr(szLang, "HK") || strstr(szLang, "hk")))
    {
        return &sTraditional;
    }
    for (const D3PresenceLanguage & t : kLanguages)
    {
        if (D3PresenceLanguageIs(szLang, t.szCode))
        {
            return &t;
        }
    }
    return &kLanguages[0];
}

static inline void D3PresenceDifficultyName(char * szOut, size_t cbOut, int nHandicap, const char * szLang)
{
    static const char * const kRoman[] = {
        "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV", "XVI",
    };
    if (!szOut || !cbOut)
    {
        return;
    }
    szOut[0] = 0;
    if (nHandicap < 0 || nHandicap > 19)
    {
        return;
    }
    const D3PresenceLanguage * pLang = D3PresenceLanguageFind(szLang);
    if (nHandicap < 4)
    {
        snprintf(szOut, cbOut, "%s", pLang->szBase[nHandicap]);
        return;
    }
    snprintf(szOut, cbOut, "%s %s", pLang->szTorment, kRoman[nHandicap - 4]);
}

static inline const char * D3PresenceDifficultyKey(int nHandicap)
{
    static const char * const kKeys[] = {
        "diff_normal", "diff_hard", "diff_expert", "diff_master",
        "diff_torment1", "diff_torment2", "diff_torment3", "diff_torment4", "diff_torment5",
        "diff_torment6", "diff_torment7", "diff_torment8", "diff_torment9", "diff_torment10",
        "diff_torment11", "diff_torment12", "diff_torment13", "diff_torment14", "diff_torment15",
        "diff_torment16",
    };
    const int nCount = (int)(sizeof kKeys / sizeof kKeys[0]);
    return nHandicap >= 0 && nHandicap < nCount ? kKeys[nHandicap] : "";
}

static inline D3PresenceActivity D3PresenceBlankActivity()
{
    D3PresenceActivity tActivity = {};
    tActivity.szDetails = "";
    tActivity.szState = "";
    tActivity.szLargeImage = "";
    tActivity.szLargeText = "";
    tActivity.szSmallImage = "";
    tActivity.szSmallText = "";
    return tActivity;
}

static inline D3PresenceActivity D3PresencePrivateActivity()
{
    D3PresenceActivity tActivity = D3PresenceBlankActivity();
    tActivity.szDetails = "Playing Diablo III";
    return tActivity;
}

// Returns false when the card must be cleared. Hide in menus wins over private.
static inline bool D3PresenceMenusActivity(bool bHideMenus, bool bPrivate, bool bIdle,
                                           D3PresenceActivity & tOut)
{
    if (bHideMenus)
    {
        return false;
    }
    if (bPrivate)
    {
        tOut = D3PresencePrivateActivity();
        return true;
    }
    tOut = D3PresenceBlankActivity();
    tOut.szDetails = bIdle ? "Idle in the menus" : "In the menus";
    return true;
}

#endif
