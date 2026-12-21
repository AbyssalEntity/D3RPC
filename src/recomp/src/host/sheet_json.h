// Sheet JSON for POST /sheet. v1 fields keep their names and types; v2 adds
// optional fields. Deploy the bot before a v2 mod: an old bot refuses v2.
#ifndef D3_SHEET_JSON_H
#define D3_SHEET_JSON_H

#include "presence_activity.h"

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define D3_SHEET_VERSION 2
#define D3_SHEET_SLOTS 13
#define D3_SHEET_HERO 64
#define D3_SHEET_ITEM 96
#define D3_SHEET_SLOT 24
#define D3_SHEET_CLASS 24
#define D3_SHEET_SKILL 64
#define D3_SHEET_RUNE 64
#define D3_SHEET_SKILLS 6
#define D3_SHEET_PASSIVES 4
#define D3_SHEET_NUMBER_MAX ((uint64_t)1 << 40)
#define D3_SHEET_RIFT_MAX 150
#define D3_SHEET_PROGRESS_MAX 100
#define D3_SHEET_MAX 16384

enum
{
    D3_SHEET_STAT_ATTACK_SPEED = 1 << 0,
    D3_SHEET_STAT_CRIT_CHANCE = 1 << 1,
    D3_SHEET_STAT_CRIT_DAMAGE = 1 << 2,
    D3_SHEET_STAT_COOLDOWN_REDUCTION = 1 << 3,
    D3_SHEET_STAT_AREA_DAMAGE = 1 << 4,
    D3_SHEET_STAT_LIFE = 1 << 5,
    D3_SHEET_STAT_ARMOR = 1 << 6,
    D3_SHEET_STAT_ALL_RESIST = 1 << 7,
};

struct D3SheetItem
{
    const char * szSlot;
    const char * szName;
    int nQuality;
    bool bAncient;
    bool bPrimal;
};

struct D3SheetSkill
{
    const char * szName;
    const char * szRune;
};

struct D3Sheet
{
    const char * szUser;
    const char * szHero;
    uint64_t uDamage;
    uint64_t uToughness;
    uint64_t uHealing;
    uint64_t uMainStat;

    const char * szClass;
    int nLevel;
    int nParagon;
    bool bHardcore;
    uint32_t uSeason;
    int nRiftTier;             // 0: not in a Greater Rift; 1..150
    int nRiftProgress;         // 0..100; -1: not known
    uint64_t uPlayedSeconds;
    uint64_t uDeaths;          // 0: left out; not set yet (accessible counters count PVP deaths)
    bool bHasCurrency;
    uint64_t uGold;
    uint64_t uBloodShards;
    bool bHasSession;
    uint64_t uSessionMonsters;
    uint64_t uSessionElites;
    uint64_t uSessionGold;
    uint32_t uStats;
    double flAttackSpeed;
    double flCritChance;
    double flCritDamage;
    double flCooldownReduction;
    double flAreaDamage;
    uint64_t uLife;
    uint64_t uArmor;
    uint64_t uAllResist;
    int nActive;
    D3SheetSkill tActive[D3_SHEET_SKILLS];
    int nPassive;
    const char * arPassive[D3_SHEET_PASSIVES];
    int nItems;
    D3SheetItem tItems[D3_SHEET_SLOTS];
};

namespace d3_sheet_detail
{

struct Writer
{
    char * szOut;
    size_t cbOut;
    size_t nAt;
    bool bFull;
};

inline void PutByte(Writer & tWriter, char ch)
{
    if (tWriter.bFull)
    {
        return;
    }
    if (tWriter.nAt + 1 >= tWriter.cbOut)
    {
        tWriter.bFull = true;
        return;
    }
    tWriter.szOut[tWriter.nAt++] = ch;
}

inline void Put(Writer & tWriter, const char * szText)
{
    for (const char * p = szText; p && *p; p++)
    {
        PutByte(tWriter, *p);
    }
}

inline void PutNumber(Writer & tWriter, uint64_t uValue)
{
    char szNumber[24];
    snprintf(szNumber, sizeof szNumber, "%llu", (unsigned long long)uValue);
    Put(tWriter, szNumber);
}

inline void PutKey(Writer & tWriter, bool & bFirst, const char * szKey)
{
    if (!bFirst)
    {
        PutByte(tWriter, ',');
    }
    PutByte(tWriter, '"');
    Put(tWriter, szKey);
    Put(tWriter, "\":");
    bFirst = false;
}

// Locale-independent decimal with at most two digits after the point.
inline void PutDecimal(Writer & tWriter, double flValue)
{
    if (!(flValue >= 0.0) || flValue > 1000000000.0)
    {
        flValue = 0.0;
    }
    const uint64_t uScaled = (uint64_t)(flValue * 100.0 + 0.5);
    PutNumber(tWriter, uScaled / 100);
    PutByte(tWriter, '.');
    const unsigned nFrac = (unsigned)(uScaled % 100);
    PutByte(tWriter, (char)('0' + nFrac / 10));
    if (nFrac % 10 != 0)
    {
        PutByte(tWriter, (char)('0' + nFrac % 10));
    }
}

inline void PutText(Writer & tWriter, const char * szText)
{
    Put(tWriter, "\"");
    for (const unsigned char * p = (const unsigned char *)szText; *p; p++)
    {
        if (*p == '"' || *p == '\\')
        {
            const char szPair[3] = {'\\', (char)*p, 0};
            Put(tWriter, szPair);
        }
        else if (*p < 0x20)
        {
            char szEscape[8];
            snprintf(szEscape, sizeof szEscape, "\\u%04x", (unsigned)*p);
            Put(tWriter, szEscape);
        }
        else
        {
            PutByte(tWriter, (char)*p);
        }
    }
    Put(tWriter, "\"");
}

inline bool NameFits(const char * szName, size_t cbMost)
{
    return szName && *szName && strlen(szName) <= cbMost && D3PresenceNameUsable(szName);
}

inline bool SlotFits(const char * szSlot)
{
    if (!szSlot || !*szSlot || strlen(szSlot) > D3_SHEET_SLOT)
    {
        return false;
    }
    for (const unsigned char * p = (const unsigned char *)szSlot; *p; p++)
    {
        if (*p < 0x20 || *p == 0x7F)
        {
            return false;
        }
    }
    return true;
}

inline uint64_t NumberInRange(uint64_t uValue)
{
    return uValue <= D3_SHEET_NUMBER_MAX ? uValue : 0;
}

}

// Builds one-line UTF-8 JSON into szOut; returns 0 when the id or buffer is unusable.
static inline size_t D3SheetBuildJson(char * szOut, size_t cbOut, const D3Sheet & tSheet)
{
    using namespace d3_sheet_detail;
    if (!szOut || cbOut < 1)
    {
        return 0;
    }
    szOut[0] = 0;
    if (cbOut < 2 || !tSheet.szUser || !*tSheet.szUser || strlen(tSheet.szUser) > 20)
    {
        return 0;
    }
    for (const char * p = tSheet.szUser; *p; p++)
    {
        if (*p < '0' || *p > '9')
        {
            return 0;
        }
    }
    Writer tWriter = {szOut, cbOut, 0, false};
    Put(tWriter, "{\"v\":");
    PutNumber(tWriter, D3_SHEET_VERSION);
    Put(tWriter, ",\"user\":");
    PutText(tWriter, tSheet.szUser);
    Put(tWriter, ",\"hero\":");
    if (NameFits(tSheet.szHero, D3_SHEET_HERO))
    {
        PutText(tWriter, tSheet.szHero);
    }
    else
    {
        Put(tWriter, "\"\"");
    }
    Put(tWriter, ",\"damage\":");
    PutNumber(tWriter, NumberInRange(tSheet.uDamage));
    Put(tWriter, ",\"toughness\":");
    PutNumber(tWriter, NumberInRange(tSheet.uToughness));
    Put(tWriter, ",\"healing\":");
    PutNumber(tWriter, NumberInRange(tSheet.uHealing));
    Put(tWriter, ",\"mainstat\":");
    PutNumber(tWriter, NumberInRange(tSheet.uMainStat));

    if (NameFits(tSheet.szClass, D3_SHEET_CLASS))
    {
        Put(tWriter, ",\"class\":");
        PutText(tWriter, tSheet.szClass);
    }
    if (tSheet.nLevel > 0)
    {
        Put(tWriter, ",\"level\":");
        PutNumber(tWriter, NumberInRange((uint64_t)tSheet.nLevel));
    }
    if (tSheet.nParagon > 0)
    {
        Put(tWriter, ",\"paragon\":");
        PutNumber(tWriter, NumberInRange((uint64_t)tSheet.nParagon));
    }
    if (tSheet.bHardcore)
    {
        Put(tWriter, ",\"hardcore\":true");
    }
    if (tSheet.uSeason > 0)
    {
        Put(tWriter, ",\"season\":");
        PutNumber(tWriter, NumberInRange(tSheet.uSeason));
    }
    if (tSheet.nRiftTier > 0 || tSheet.nRiftProgress > 0)
    {
        if (tSheet.nRiftTier > 0)
        {
            int nTier = tSheet.nRiftTier;
            if (nTier > D3_SHEET_RIFT_MAX)
            {
                nTier = D3_SHEET_RIFT_MAX;
            }
            Put(tWriter, ",\"rift_tier\":");
            PutNumber(tWriter, (uint64_t)nTier);
        }
        if ((tSheet.nRiftTier > 0 && tSheet.nRiftProgress >= 0) || tSheet.nRiftProgress > 0)
        {
            int nProgress = tSheet.nRiftProgress;
            if (nProgress > D3_SHEET_PROGRESS_MAX)
            {
                nProgress = D3_SHEET_PROGRESS_MAX;
            }
            Put(tWriter, ",\"rift_progress\":");
            PutNumber(tWriter, (uint64_t)nProgress);
        }
    }
    if (tSheet.uPlayedSeconds > 0)
    {
        Put(tWriter, ",\"played_seconds\":");
        PutNumber(tWriter, NumberInRange(tSheet.uPlayedSeconds));
    }
    if (tSheet.uDeaths > 0)
    {
        Put(tWriter, ",\"deaths\":");
        PutNumber(tWriter, NumberInRange(tSheet.uDeaths));
    }
    if (tSheet.bHasCurrency)
    {
        Put(tWriter, ",\"currency\":{\"gold\":");
        PutNumber(tWriter, NumberInRange(tSheet.uGold));
        Put(tWriter, ",\"blood_shards\":");
        PutNumber(tWriter, NumberInRange(tSheet.uBloodShards));
        Put(tWriter, "}");
    }
    if (tSheet.bHasSession)
    {
        Put(tWriter, ",\"session\":{\"monsters\":");
        PutNumber(tWriter, NumberInRange(tSheet.uSessionMonsters));
        Put(tWriter, ",\"elites\":");
        PutNumber(tWriter, NumberInRange(tSheet.uSessionElites));
        Put(tWriter, ",\"gold\":");
        PutNumber(tWriter, NumberInRange(tSheet.uSessionGold));
        Put(tWriter, "}");
    }
    if (tSheet.uStats != 0)
    {
        Put(tWriter, ",\"stats\":{");
        bool bFirst = true;
        if (tSheet.uStats & D3_SHEET_STAT_ATTACK_SPEED)
        {
            PutKey(tWriter, bFirst, "attack_speed");
            PutDecimal(tWriter, tSheet.flAttackSpeed);
        }
        if (tSheet.uStats & D3_SHEET_STAT_CRIT_CHANCE)
        {
            PutKey(tWriter, bFirst, "crit_chance");
            PutDecimal(tWriter, tSheet.flCritChance);
        }
        if (tSheet.uStats & D3_SHEET_STAT_CRIT_DAMAGE)
        {
            PutKey(tWriter, bFirst, "crit_damage");
            PutDecimal(tWriter, tSheet.flCritDamage);
        }
        if (tSheet.uStats & D3_SHEET_STAT_COOLDOWN_REDUCTION)
        {
            PutKey(tWriter, bFirst, "cooldown_reduction");
            PutDecimal(tWriter, tSheet.flCooldownReduction);
        }
        if (tSheet.uStats & D3_SHEET_STAT_AREA_DAMAGE)
        {
            PutKey(tWriter, bFirst, "area_damage");
            PutDecimal(tWriter, tSheet.flAreaDamage);
        }
        if (tSheet.uStats & D3_SHEET_STAT_LIFE)
        {
            PutKey(tWriter, bFirst, "life");
            PutNumber(tWriter, NumberInRange(tSheet.uLife));
        }
        if (tSheet.uStats & D3_SHEET_STAT_ARMOR)
        {
            PutKey(tWriter, bFirst, "armor");
            PutNumber(tWriter, NumberInRange(tSheet.uArmor));
        }
        if (tSheet.uStats & D3_SHEET_STAT_ALL_RESIST)
        {
            PutKey(tWriter, bFirst, "all_resist");
            PutNumber(tWriter, NumberInRange(tSheet.uAllResist));
        }
        Put(tWriter, "}");
    }
    if (tSheet.nActive > 0 || tSheet.nPassive > 0)
    {
        Put(tWriter, ",\"skills\":{\"active\":[");
        int nActive = tSheet.nActive;
        if (nActive < 0)
        {
            nActive = 0;
        }
        if (nActive > D3_SHEET_SKILLS)
        {
            nActive = D3_SHEET_SKILLS;
        }
        bool bFirst = true;
        for (int i = 0; i < nActive; i++)
        {
            const D3SheetSkill & tSkill = tSheet.tActive[i];
            if (!NameFits(tSkill.szName, D3_SHEET_SKILL))
            {
                continue;
            }
            Put(tWriter, bFirst ? "{\"name\":" : ",{\"name\":");
            PutText(tWriter, tSkill.szName);
            if (NameFits(tSkill.szRune, D3_SHEET_RUNE))
            {
                Put(tWriter, ",\"rune\":");
                PutText(tWriter, tSkill.szRune);
            }
            Put(tWriter, "}");
            bFirst = false;
        }
        Put(tWriter, "],\"passive\":[");
        int nPassive = tSheet.nPassive;
        if (nPassive < 0)
        {
            nPassive = 0;
        }
        if (nPassive > D3_SHEET_PASSIVES)
        {
            nPassive = D3_SHEET_PASSIVES;
        }
        bFirst = true;
        for (int i = 0; i < nPassive; i++)
        {
            const char * szName = tSheet.arPassive[i];
            if (!NameFits(szName, D3_SHEET_SKILL))
            {
                continue;
            }
            if (!bFirst)
            {
                Put(tWriter, ",");
            }
            PutText(tWriter, szName);
            bFirst = false;
        }
        Put(tWriter, "]}");
    }

    Put(tWriter, ",\"items\":[");
    int nItems = tSheet.nItems;
    if (nItems < 0)
    {
        nItems = 0;
    }
    if (nItems > D3_SHEET_SLOTS)
    {
        nItems = D3_SHEET_SLOTS;
    }
    bool bFirst = true;
    for (int i = 0; i < nItems; i++)
    {
        const D3SheetItem & tItem = tSheet.tItems[i];
        if (!SlotFits(tItem.szSlot) || !NameFits(tItem.szName, D3_SHEET_ITEM))
        {
            continue;
        }
        Put(tWriter, bFirst ? "{\"slot\":" : ",{\"slot\":");
        PutText(tWriter, tItem.szSlot);
        Put(tWriter, ",\"name\":");
        PutText(tWriter, tItem.szName);
        if (tItem.nQuality > 0)
        {
            Put(tWriter, ",\"quality\":");
            PutNumber(tWriter, NumberInRange((uint64_t)tItem.nQuality));
        }
        Put(tWriter, ",\"ancient\":");
        Put(tWriter, tItem.bAncient ? "true" : "false");
        Put(tWriter, ",\"primal\":");
        Put(tWriter, tItem.bPrimal ? "true" : "false");
        Put(tWriter, "}");
        bFirst = false;
    }
    Put(tWriter, "]}");
    if (tWriter.bFull)
    {
        szOut[0] = 0;
        return 0;
    }
    szOut[tWriter.nAt] = 0;
    return tWriter.nAt;
}

extern "C" void d3_sheet(const char * szJson);
extern "C" size_t d3_discord_user_id(char * szOut, size_t cbOut);

bool d3_sheet_enabled();

#endif
