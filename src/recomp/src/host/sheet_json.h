// The sheet the mod posts to the bot's endpoint (POST /sheet): the hero's name, the
// four numbers the character screen shows, and the 13 equipped items. Kept free of game types, so
// that tests/sheet_json_test.cpp can build and check it on its own, like presence_activity.h.
//
// The bot keys one sheet by the Discord user id and keeps it for five minutes, so a closed game
// stops showing gear. Its own gate drops a field it does not know and cuts every text short; this
// builder must never be the reason a bad text arrives. A name that is not usable is left out, not
// cut, so the endpoint never reads half a character.
#ifndef D3_SHEET_JSON_H
#define D3_SHEET_JSON_H

#include "presence_activity.h"   // D3PresenceNameUsable: a whole UTF-8 name, not a game error text

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#define D3_SHEET_VERSION 1
#define D3_SHEET_SLOTS 13          // the equipped slots (cgtPlayerInventorySlotsEquippedOnly)
#define D3_SHEET_HERO 64           // bytes of a hero name the builder will send
#define D3_SHEET_ITEM 96           // bytes of an item name the builder will send
#define D3_SHEET_SLOT 24           // bytes of a slot's label
#define D3_SHEET_NUMBER_MAX ((uint64_t)1 << 40)   // the bot drops a bigger number; send 0 instead
#define D3_SHEET_MAX 8192          // the endpoint refuses a body over 8 KB

struct D3SheetItem
{
    const char * szSlot;   // the game's word for the slot: "Head", "Right Hand", "Neck"...
    const char * szName;   // the item's name in the player's game language
};

struct D3Sheet
{
    const char * szUser;       // the Discord user id from Discord's own handshake (digits only)
    const char * szHero;       // PlayerGetHeroName
    uint64_t uDamage;          // the character screen's Damage
    uint64_t uToughness;       // its Toughness
    uint64_t uHealing;         // its Healing
    uint64_t uMainStat;        // the hero's main attribute (Strength, Dexterity, Intelligence)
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
