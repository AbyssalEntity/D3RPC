// Test for the sheet JSON (src/host/sheet_json.h): the endpoint's own format, one line, every
// text whole UTF-8, no broken number, and never a byte past the end of the caller's buffer.
// The exact JSON pinned below is the same text the bot's own test parses (board_test.py).
//
//   g++ -std=c++17 -Wall -I src/recomp/src/host tests/sheet_json_test.cpp -o /tmp/sheet_json_test
//   /tmp/sheet_json_test
#include "sheet_json.h"

#include <stdio.h>
#include <string.h>

namespace {

int s_nFailed;
int s_nChecks;

void Check(const char * szWhat, const char * szGot, const char * szWant)
{
    s_nChecks++;
    if (szGot && szWant && strcmp(szGot, szWant) == 0)
    {
        printf("ok   %s\n", szWhat);
        return;
    }
    s_nFailed++;
    printf("FAIL %s\n  got:  %s\n  want: %s\n", szWhat, szGot ? szGot : "(null)", szWant ? szWant : "(null)");
}

void CheckTrue(const char * szWhat, bool bGot)
{
    s_nChecks++;
    if (bGot)
    {
        printf("ok   %s\n", szWhat);
        return;
    }
    s_nFailed++;
    printf("FAIL %s\n", szWhat);
}

void CheckNumber(const char * szWhat, size_t nGot, size_t nWant)
{
    s_nChecks++;
    if (nGot == nWant)
    {
        printf("ok   %-52s %zu\n", szWhat, nGot);
        return;
    }
    s_nFailed++;
    printf("FAIL %-52s got %zu, want %zu\n", szWhat, nGot, nWant);
}

bool IsUtf8(const char * szText)
{
    for (const unsigned char * p = (const unsigned char *)szText; *p;)
    {
        const int nLen = *p < 0x80 ? 1 : (*p & 0xE0) == 0xC0 ? 2 : (*p & 0xF0) == 0xE0 ? 3
                        : (*p & 0xF8) == 0xF0 ? 4 : 0;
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

int Count(const char * szText, const char * szPart)
{
    int n = 0;
    for (const char * p = szText; (p = strstr(p, szPart)) != NULL; p += strlen(szPart))
    {
        n++;
    }
    return n;
}

// The game's labels for the equipped slots, in cgtPlayerInventorySlotsEquippedOnly's order.
const char * const kSlots[D3_SHEET_SLOTS] = {
    "Head", "Torso", "Right Hand", "Left Hand", "Hands", "Waist", "Feet",
    "Shoulders", "Legs", "Bracers", "Left Finger", "Right Finger", "Neck",
};

const char * const kNames[D3_SHEET_SLOTS] = {
    "Mask of the Searing Sky", "Aquila Cuirass", "The Furnace", "The Grandfather",
    "St. Archew's Gage", "Vigilante Belt", "Illusory Boots", "Pauldrons of the Skeleton King",
    "Depth Diggers", "Ashnagarr's Blood Bracer", "Focus", "Restraint", "Traveler's Pledge",
};

D3Sheet Sample()
{
    D3Sheet t = {};
    t.szUser = "123456789012345678";
    t.szHero = "Kadala";
    t.uDamage = 4270000;
    t.uToughness = 31000000;
    t.uHealing = 120000;
    t.uMainStat = 21400;
    t.nItems = 2;
    t.tItems[0].szSlot = "Head";
    t.tItems[0].szName = "Mask of the Searing Sky";
    t.tItems[1].szSlot = "Right Hand";
    t.tItems[1].szName = "The Furnace";
    return t;
}

}  // namespace

int main()
{
    char szJson[D3_SHEET_MAX];

    // 1. The exact text: this is the shape the bot's sheet_of() reads.
    const D3Sheet tSample = Sample();
    const size_t nSample = D3SheetBuildJson(szJson, sizeof szJson, tSample);
    Check("the exact JSON the bot takes", szJson,
          "{\"v\":1,\"user\":\"123456789012345678\",\"hero\":\"Kadala\","
          "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,\"mainstat\":21400,"
          "\"items\":[{\"slot\":\"Head\",\"name\":\"Mask of the Searing Sky\"},"
          "{\"slot\":\"Right Hand\",\"name\":\"The Furnace\"}]}");
    CheckNumber("the length returned is the text's length", nSample, strlen(szJson));

    // 2. Thirteen items: every one is sent, the commas are right, and the text stays whole UTF-8.
    D3Sheet tFull = Sample();
    tFull.nItems = D3_SHEET_SLOTS;
    for (int i = 0; i < D3_SHEET_SLOTS; i++)
    {
        tFull.tItems[i].szSlot = kSlots[i];
        tFull.tItems[i].szName = kNames[i];
    }
    const size_t nFull = D3SheetBuildJson(szJson, sizeof szJson, tFull);
    CheckTrue("thirteen items fit the buffer", nFull > 0 && nFull < sizeof szJson);
    CheckNumber("thirteen items are sent", (size_t)Count(szJson, "\"slot\":"), D3_SHEET_SLOTS);
    CheckTrue("the last item closes the JSON", nFull > 0 && strcmp(szJson + nFull - 3, "}]}") == 0);
    CheckTrue("no comma before a closing brace", strstr(szJson, ",}") == NULL);
    CheckTrue("no doubled comma", strstr(szJson, ",,") == NULL);
    CheckTrue("the whole text is UTF-8", IsUtf8(szJson));

    // 3. Names: escaped, kept whole, or left out, never cut.
    D3Sheet tName = Sample();
    tName.nItems = 1;
    tName.tItems[0].szSlot = "Neck";
    tName.tItems[0].szName = "Ka\"da\\la";
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    Check("a quote and a backslash are escaped", szJson,
          "{\"v\":1,\"user\":\"123456789012345678\",\"hero\":\"Kadala\","
          "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,\"mainstat\":21400,"
          "\"items\":[{\"slot\":\"Neck\",\"name\":\"Ka\\\"da\\\\la\"}]}");
    tName.tItems[0].szName = u8"Kadála";
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckTrue("a UTF-8 name is kept whole", strstr(szJson, u8"\"Kadála\"") != NULL);
    tName.tItems[0].szName = "Bad\xFFName";
    const size_t nBroken = D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckTrue("a broken UTF-8 name is still a sheet", nBroken > 0);
    CheckNumber("a broken UTF-8 name leaves the item out",
                (size_t)Count(szJson, "\"slot\":"), 0);
    tName.tItems[0].szName = "Bad\xED\xA0\x80Name";   // a UTF-16 surrogate half
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckNumber("a surrogate name leaves the item out", (size_t)Count(szJson, "\"slot\":"), 0);
    char szLongItem[128];
    memset(szLongItem, 'b', D3_SHEET_ITEM + 1);
    szLongItem[D3_SHEET_ITEM + 1] = 0;   // one byte over the item limit, and no broken character
    tName.tItems[0].szName = szLongItem;
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckNumber("an item name over its limit is left out", (size_t)Count(szJson, "\"slot\":"), 0);
    tName.tItems[0].szName = "Invalid Item Name passed to ItemsGetName";
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckNumber("a game error text leaves the item out",
                (size_t)Count(szJson, "\"slot\":"), 0);
    tName.tItems[0].szSlot = NULL;
    tName.tItems[0].szName = "The Furnace";
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckNumber("an item with no slot is left out", (size_t)Count(szJson, "\"slot\":"), 0);

    // 4. The hero's name: left out whole, never cut, when it cannot go.
    tName.nItems = 0;
    tName.szHero = "Invalid Hero Name passed to PlayerGetHeroName";
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckTrue("a game error hero name goes as empty", strstr(szJson, "\"hero\":\"\"") != NULL);
    tName.szHero = u8"Кадала";
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckTrue("a UTF-8 hero name is kept", strstr(szJson, u8"\"Кадала\"") != NULL);
    char szLongHero[96];
    memset(szLongHero, 'a', D3_SHEET_HERO + 1);
    szLongHero[D3_SHEET_HERO + 1] = 0;
    tName.szHero = szLongHero;
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckTrue("a hero name over its limit goes as empty", strstr(szJson, "\"hero\":\"\"") != NULL);

    // 5. Numbers: the bot drops anything over 2^40, so the builder sends 0 there itself.
    const uint64_t kMax = (uint64_t)1 << 40;
    tName.szHero = "Kadala";
    tName.uDamage = kMax;
    tName.uToughness = kMax + 1;
    tName.uHealing = 0;
    tName.uMainStat = (uint64_t)1 << 41;
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckTrue("2^40 is kept", strstr(szJson, "\"damage\":1099511627776") != NULL);
    CheckTrue("2^40 + 1 goes as 0", strstr(szJson, "\"toughness\":0") != NULL);
    CheckTrue("0 stays 0", strstr(szJson, "\"healing\":0") != NULL);
    CheckTrue("a number over 2^40 goes as 0", strstr(szJson, "\"mainstat\":0") != NULL);

    // 6. A sheet without a real Discord id is not built at all.
    const char * const kBadUsers[] = {"", "Tide", "12345x", "123 456", "123456789012345678901"};
    for (const char * szBad : kBadUsers)
    {
        tName.szUser = szBad;
        CheckNumber("a bad user id gives no sheet", D3SheetBuildJson(szJson, sizeof szJson, tName), 0);
    }
    tName.szUser = "123456789012345678";
    CheckNumber("a null buffer gives no sheet", D3SheetBuildJson(NULL, sizeof szJson, tName), 0);

    // 7. The buffer's end: nothing is written past it, and half a JSON is thrown away.
    D3Sheet tGuard = Sample();
    tGuard.nItems = D3_SHEET_SLOTS;
    for (int i = 0; i < D3_SHEET_SLOTS; i++)
    {
        tGuard.tItems[i].szSlot = kSlots[i];
        tGuard.tItems[i].szName = kNames[i];
    }
    char szSmall[80];
    memset(szSmall, 0xAA, sizeof szSmall);
    CheckNumber("a small buffer gives no sheet", D3SheetBuildJson(szSmall, 40, tGuard), 0);
    CheckTrue("a failed build leaves an empty text", szSmall[0] == 0);
    CheckTrue("a failed build writes no byte past the buffer", (unsigned char)szSmall[40] == 0xAA);
    char szOne[4] = {'X', 'X', 'X', 0};
    CheckNumber("a one-byte buffer gives no sheet", D3SheetBuildJson(szOne, 1, tSample), 0);
    CheckTrue("a one-byte buffer is cleared", szOne[0] == 0);
    char szExact[D3_SHEET_MAX];
    memset(szExact, 0xAA, sizeof szExact);
    const size_t nWant = strlen("{\"v\":1,\"user\":\"123456789012345678\",\"hero\":\"Kadala\","
                               "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,"
                               "\"mainstat\":21400,\"items\":[{\"slot\":\"Head\","
                               "\"name\":\"Mask of the Searing Sky\"},{\"slot\":\"Right Hand\","
                               "\"name\":\"The Furnace\"}]}");
    CheckNumber("a buffer of exactly the text and its 0 works",
                D3SheetBuildJson(szExact, nWant + 1, tSample), nWant);
    CheckTrue("one byte less is not enough", D3SheetBuildJson(szExact, nWant, tSample) == 0);
    CheckTrue("nothing is written past the exact end", (unsigned char)szExact[nWant + 1] == 0xAA);

    // 8. The item count is clamped, not trusted.
    tName.nItems = -3;
    D3SheetBuildJson(szJson, sizeof szJson, tName);
    CheckTrue("a negative count gives an empty list", strstr(szJson, "\"items\":[]") != NULL);
    tFull.nItems = 40;
    D3SheetBuildJson(szJson, sizeof szJson, tFull);
    CheckNumber("a count over thirteen sends thirteen", (size_t)Count(szJson, "\"slot\":"),
                D3_SHEET_SLOTS);

    printf("\n%d check(s), %d failed\n", s_nChecks, s_nFailed);
    return s_nFailed ? 1 : 0;
}
