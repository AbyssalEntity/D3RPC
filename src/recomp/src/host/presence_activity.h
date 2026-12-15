// What the game hands to the Discord host (src/host/discord.cpp), and the text helpers both use.
// Kept free of game types, so that tests/presence_text_test.cpp can test it on its own.
#ifndef D3_PRESENCE_ACTIVITY_H
#define D3_PRESENCE_ACTIVITY_H

#include <stddef.h>
#include <stdio.h>
#include <string.h>

struct D3PresenceActivity
{
    const char * szDetails;     // first line (NULL: show nothing at all)
    const char * szState;       // second line ("" or NULL: one line only)
    int nParty;                 // the bar's number of nPartyMax (nPartyMax 0: no bar)
    int nPartyMax;
    const char * szLargeImage;  // the pictures' names, as uploaded to the Discord application
    const char * szLargeText;   // the large picture's hover: the mission (empty: no hover)
    const char * szSmallImage;
    const char * szSmallText;
};

// NULL clears the presence.
extern "C" void d3_presence(const D3PresenceActivity * ptActivity);

// The bytes of one UTF-8 character, from its first byte.
static inline size_t D3PresenceCharLen(unsigned char c)
{
    return (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 1;
}

// Adds text to a line without ever cutting a UTF-8 character in half, and without reading past
// the end of a text that stops in the middle of a character.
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
            break;   // a character cut short, or one that would not fit whole: stop here
        }
        memcpy(szLine + nAt, p, nLen);
        nAt += nLen;
        p += nLen;
    }
    szLine[nAt] = 0;
}

// Adds " · ", then a part. A part with no room leaves the line as it was, with no stray
// separator and no half a character.
static inline void D3PresenceAddPart(char * szLine, size_t cbLine, const char * szPart)
{
    if (!szPart || !*szPart)
    {
        return;
    }
    const size_t nHave = strlen(szLine);
    const char * szSep = nHave ? " \xc2\xb7 " : "";   // " · "
    const size_t nNeed = nHave + strlen(szSep) + D3PresenceCharLen((unsigned char)*szPart);
    if (nNeed >= cbLine)
    {
        return;   // not even one whole character of the part fits
    }
    D3PresenceAppend(szLine, cbLine, szSep);
    D3PresenceAppend(szLine, cbLine, szPart);
    size_t nEnd = strlen(szLine);   // a part cut at a space ("Act 1" -> "Act ") keeps no space
    while (nEnd && szLine[nEnd - 1] == ' ')
    {
        szLine[--nEnd] = 0;
    }
}

// True for a name worth showing in a hover: not empty, printable, whole UTF-8, and none of the
// game's error or placeholder texts. A mission name that fails this is not shown at all, so a
// bad quest id can never put "Invalid Quest SNO passed to QuestsGetUIName" on a profile.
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
            return false;   // a control character, or a byte that cannot start a character
        }
        if ((*p & 0xFE) == 0xC0)
        {
            return false;   // 0xC0 and 0xC1 only start overlong pairs, which are not valid UTF-8
        }
        if (nLen > 1)
        {
            // A decoder rejects these too: an overlong form, a surrogate half, or a point past
            // U+10FFFF. A text with one is not sent, so the JSON and the profile stay valid.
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
                return false;   // broken UTF-8, or a character cut off at the end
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

// The bar's number from a progress in percent, in steps of three: 0, 3, 6 ... 99, 100. Discord
// is told only when the card changes, and the experience bar moves with every kill, so a step
// keeps the connection quiet; a jump of more than three shows at once. Rounded down, so one
// value never makes the bar step up and back on the same number.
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

// The first line in a rift: "Greater Rift 87" when the rift has a tier, "Nephalem Rift" when it
// does not. A tier the game cannot explain (outside 1 to 150) leaves the words without a number.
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

// The difficulty as the game's own picker names it. It is the handicap level (X/Common/GameSwig.h's
// HC_NORMAL to HC_TORMENT_16), not the old Normal/Nightmare/Hell/Inferno level.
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

// ---- the difficulty's name in other languages ----
// The words the game's own difficulty picker shows in each language, so that a profile in
// German says "Qual VI" and one in French says "Tourment VI". A player can change any name
// with diff_name_<key> in mods.txt (presence.cpp), so a word here that is not the game's can
// be corrected without a new release.
struct D3PresenceLanguage
{
    const char * szCode;      // the language's code, as Steam and Discord write it ("de", "deDE", "de-DE")
    const char * szBase[4];   // Normal, Hard, Expert, Master
    const char * szTorment;   // the word before the Roman numeral (Torment, Qual, Tourment...)
};

static inline char D3PresenceLower(char c)
{
    return c >= 'A' && c <= 'Z' ? static_cast<char>(c - 'A' + 'a') : c;
}

// Whether the language's text starts with this code, any case ("deDE" starts with "de").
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
    // zhTW, zh-Hant, zh-HK: the traditional words; zhCN, zh-Hans: the simplified ones below.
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
    return &kLanguages[0];   // a language with no words here: English, which every game has
}

// The difficulty's name in a language, into a text the caller owns: "Normal", "Qual VI",
// "\xd0\x9c\xd1\x83\xd1\x87\xd0\xb5\xd0\xbd\xd0\xb8\xd0\xb5 X". An empty text when the game's number is not a difficulty.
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

// The name of the difficulty's picture in the Discord application ("" when the game's number is
// not a difficulty). It is what the small picture beside the lines shows.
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

#endif  // D3_PRESENCE_ACTIVITY_H
