// The sheet the mod posts to the bot's endpoint (POST /sheet): the hero's name, the four
// numbers the character screen shows, the 13 equipped items, and the optional sheet v2
// fields (class, level, Paragon, Hardcore, season, play time, currency, session counts,
// party, stats, skills and item quality). Kept free of game types, so
// tests/sheet_json_test.cpp can build and check it on its own. The bot keys one sheet by the
// Discord user id and keeps it for five minutes; its gate drops unknown fields and cuts text
// short, so this builder must never send a bad text. An unusable name is left out, not cut.
// The v1 fields keep their names and types; a v1 bot refuses v2, so deploy the bot first.
#ifndef D3_SHEET_JSON_H
#define D3_SHEET_JSON_H

#include "presence_activity.h"   // D3PresenceNameUsable: a whole UTF-8 name, not a game error text

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define D3_SHEET_VERSION 2
#define D3_SHEET_SLOTS 13          // the equipped slots (cgtPlayerInventorySlotsEquippedOnly)
#define D3_SHEET_HERO 64           // bytes of a hero name the builder will send
#define D3_SHEET_ITEM 96           // bytes of an item name the builder will send
#define D3_SHEET_SLOT 24           // bytes of a slot's label
#define D3_SHEET_CLASS 24          // bytes of a class name ("Demon Hunter", "Necromancer"...)
#define D3_SHEET_SKILL 64          // bytes of a skill or passive name
#define D3_SHEET_RUNE 64           // bytes of a rune name
#define D3_SHEET_PARTY_NAME 64     // bytes of a party member's name
#define D3_SHEET_SKILLS 6          // active skill slots
#define D3_SHEET_PASSIVES 4        // passive skill slots
#define D3_SHEET_PARTY 3           // other party members (the party holds at most 4 players)
#define D3_SHEET_NUMBER_MAX ((uint64_t)1 << 40)   // the bot drops a bigger number; send 0 instead
#define D3_SHEET_MAX 16384         // the endpoint refuses a body over 16 KB

// Which stats are present. A field is sent only when its bit is set, so a missing or
// unusable value is left out instead of shown as 0.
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
    const char * szSlot;   // the game's word for the slot: "Head", "Right Hand", "Neck"...
    const char * szName;   // the item's name in the player's game language
    int nQuality;          // ItemGetQualityLevel; 0 or less: left out
    bool bAncient;         // ItemGetAncientRank > 0
    bool bPrimal;          // ItemGetAncientRank == ANCIENT_RANK_PRIMAL_ANCIENT
};

struct D3SheetSkill
{
    const char * szName;   // the skill's name in the player's game language
    const char * szRune;   // the rune's name, or NULL/empty when there is none
};

struct D3Sheet
{
    const char * szUser;       // the Discord user id from Discord's own handshake (digits only)
    const char * szHero;       // PlayerGetHeroName
    uint64_t uDamage;          // the character screen's Damage
    uint64_t uToughness;       // its Toughness
    uint64_t uHealing;         // its Healing
    uint64_t uMainStat;        // the hero's main attribute (Strength, Dexterity, Intelligence)
    // Sheet v2 fields. Every one is optional; an unset value is left out of the JSON.
    const char * szClass;      // full class name ("Barbarian", "Demon Hunter"...)
    int nLevel;                // hero level, 1 to 70; 0: left out
    int nParagon;              // Paragon level; 0: left out
    bool bHardcore;            // true: sent; false: left out
    uint32_t uSeason;          // current season number; 0: left out
    uint64_t uPlayedSeconds;   // PlayerGetPlayedSeconds; 0: left out
    uint64_t uDeaths;          // hero deaths; 0: left out (not set yet: no confirmed counter)
    bool bHasCurrency;         // true: send currency {gold, blood_shards}
    uint64_t uGold;
    uint64_t uBloodShards;
    bool bHasSession;          // true: send session {monsters, elites, gold}
    uint64_t uSessionMonsters;
    uint64_t uSessionElites;
    uint64_t uSessionGold;
    bool bHasParty;            // true: send party (empty when alone)
    int nParty;                // the first nParty of arParty are sent, 0 to D3_SHEET_PARTY
    const char * arParty[D3_SHEET_PARTY];
    uint32_t uStats;           // bit mask of D3_SHEET_STAT_*
    double flAttackSpeed;      // attacks per second
    double flCritChance;       // percent, 0 to 100
    double flCritDamage;       // percent, 0 to 100000
    double flCooldownReduction;   // percent, 0 to 100
    double flAreaDamage;       // percent, 0 to 100
    uint64_t uLife;
    uint64_t uArmor;
    uint64_t uAllResist;
    int nActive;               // the first nActive of tActive are sent, 0 to D3_SHEET_SKILLS
    D3SheetSkill tActive[D3_SHEET_SKILLS];
    int nPassive;              // the first nPassive of arPassive are sent, 0 to D3_SHEET_PASSIVES
    const char * arPassive[D3_SHEET_PASSIVES];
    int nItems;                // the first nItems of tItems are sent, 0 to D3_SHEET_SLOTS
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
    if (tWriter.nAt + 1 >= tWriter.cbOut)   // room for this byte and the ending 0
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

// A decimal number with at most two digits after the point, written without the C locale
// (so a comma decimal separator can never break the JSON). 55 -> "55.0", 1.8 -> "1.8",
// 12.34 -> "12.34". A negative, NaN or huge value goes as 0.0; the caller leaves the field
// out instead when its value is not usable.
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

// One text as JSON: a quote and a backslash escaped, a control byte as \u00xx. A name that reaches
// here has already passed D3PresenceNameUsable, so a control byte should not exist; the escape is
// still there, so that a change in that guard cannot break the JSON.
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

// A name worth sending: not empty, not longer than its limit, and whole UTF-8 with no game error
// or placeholder text (D3PresenceNameUsable, which the presence hovers use too).
inline bool NameFits(const char * szName, size_t cbMost)
{
    return szName && *szName && strlen(szName) <= cbMost && D3PresenceNameUsable(szName);
}

// A slot's label is ours, not the player's, so it needs less: a short printable text.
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

}  // namespace d3_sheet_detail

// Writes the sheet as the endpoint's JSON, into a text the caller owns: one line, no spaces, UTF-8
// as it is. Returns the length in bytes, or 0 when there is nothing to send: the user id is not a
// Discord id, or the buffer is too small. A hero or an item whose name is not usable is left out,
// never cut; a number above D3_SHEET_NUMBER_MAX goes as 0, the same "no number" the bot uses.
static inline size_t D3SheetBuildJson(char * szOut, size_t cbOut, const D3Sheet & tSheet)
{
    using namespace d3_sheet_detail;
    if (!szOut || cbOut < 1)
    {
        return 0;
    }
    szOut[0] = 0;   // a failed build leaves no old JSON behind for the caller to send
    if (cbOut < 2 || !tSheet.szUser || !*tSheet.szUser || strlen(tSheet.szUser) > 20)
    {
        return 0;
    }
    for (const char * p = tSheet.szUser; *p; p++)
    {
        if (*p < '0' || *p > '9')
        {
            return 0;   // a sheet is keyed by a Discord id, and by nothing else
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
        Put(tWriter, "\"\"");   // no name is better than a broken one; the title still works
    }
    Put(tWriter, ",\"damage\":");
    PutNumber(tWriter, NumberInRange(tSheet.uDamage));
    Put(tWriter, ",\"toughness\":");
    PutNumber(tWriter, NumberInRange(tSheet.uToughness));
    Put(tWriter, ",\"healing\":");
    PutNumber(tWriter, NumberInRange(tSheet.uHealing));
    Put(tWriter, ",\"mainstat\":");
    PutNumber(tWriter, NumberInRange(tSheet.uMainStat));

    // Sheet v2 fields, each one only when it has a usable value.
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
    if (tSheet.bHasParty)
    {
        Put(tWriter, ",\"party\":[");
        int nParty = tSheet.nParty;
        if (nParty < 0)
        {
            nParty = 0;
        }
        if (nParty > D3_SHEET_PARTY)
        {
            nParty = D3_SHEET_PARTY;
        }
        bool bFirst = true;
        for (int i = 0; i < nParty; i++)
        {
            const char * szName = tSheet.arParty[i];
            if (!NameFits(szName, D3_SHEET_PARTY_NAME))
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
        Put(tWriter, "]");
    }
    if (tSheet.uStats != 0)
    {
        Put(tWriter, ",\"stats\":{");
        bool bFirst = true;
        if (tSheet.uStats & D3_SHEET_STAT_ATTACK_SPEED)
        {
            Put(tWriter, bFirst ? "\"attack_speed\":" : ",\"attack_speed\":");
            PutDecimal(tWriter, tSheet.flAttackSpeed);
            bFirst = false;
        }
        if (tSheet.uStats & D3_SHEET_STAT_CRIT_CHANCE)
        {
            Put(tWriter, bFirst ? "\"crit_chance\":" : ",\"crit_chance\":");
            PutDecimal(tWriter, tSheet.flCritChance);
            bFirst = false;
        }
        if (tSheet.uStats & D3_SHEET_STAT_CRIT_DAMAGE)
        {
            Put(tWriter, bFirst ? "\"crit_damage\":" : ",\"crit_damage\":");
            PutDecimal(tWriter, tSheet.flCritDamage);
            bFirst = false;
        }
        if (tSheet.uStats & D3_SHEET_STAT_COOLDOWN_REDUCTION)
        {
            Put(tWriter, bFirst ? "\"cooldown_reduction\":" : ",\"cooldown_reduction\":");
            PutDecimal(tWriter, tSheet.flCooldownReduction);
            bFirst = false;
        }
        if (tSheet.uStats & D3_SHEET_STAT_AREA_DAMAGE)
        {
            Put(tWriter, bFirst ? "\"area_damage\":" : ",\"area_damage\":");
            PutDecimal(tWriter, tSheet.flAreaDamage);
            bFirst = false;
        }
        if (tSheet.uStats & D3_SHEET_STAT_LIFE)
        {
            Put(tWriter, bFirst ? "\"life\":" : ",\"life\":");
            PutNumber(tWriter, NumberInRange(tSheet.uLife));
            bFirst = false;
        }
        if (tSheet.uStats & D3_SHEET_STAT_ARMOR)
        {
            Put(tWriter, bFirst ? "\"armor\":" : ",\"armor\":");
            PutNumber(tWriter, NumberInRange(tSheet.uArmor));
            bFirst = false;
        }
        if (tSheet.uStats & D3_SHEET_STAT_ALL_RESIST)
        {
            Put(tWriter, bFirst ? "\"all_resist\":" : ",\"all_resist\":");
            PutNumber(tWriter, NumberInRange(tSheet.uAllResist));
            bFirst = false;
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
            continue;   // no slot, or a name the endpoint must not read: leave this one out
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
        szOut[0] = 0;   // half a JSON is worse than none
        return 0;
    }
    szOut[tWriter.nAt] = 0;
    return tWriter.nAt;
}

// The host side (src/host/sheet_post.h, included by src/host/discord.cpp and its Windows copy):
// the newest sheet to post, or NULL for none, and Discord's own user id from its handshake.
// src/mods/presence.cpp is the caller; a build without Discord gets no-op versions.
extern "C" void d3_sheet(const char * szJson);
extern "C" size_t d3_discord_user_id(char * szOut, size_t cbOut);

// True only when both sheet_url and sheet_key are set; the first time either is missing it
// logs the sheet-off line once. Declared here (defined in src/host/sheet_post.h, whose d3_sheet
// is not inline, so only discord.cpp includes that file) so src/mods/presence.cpp can call it.
bool d3_sheet_enabled();

#endif  // D3_SHEET_JSON_H
