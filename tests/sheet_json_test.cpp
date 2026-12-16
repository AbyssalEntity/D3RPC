// Test for the sheet JSON (src/host/sheet_json.h): the endpoint's own format, one line, every
// text whole UTF-8, no broken number, and never a byte past the end of the caller's buffer.
// Sheet v2 adds optional fields; the v1 fields keep their names and types. The exact JSON
// pinned below is the same text the bot's own test parses (board_test.py).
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
          "{\"v\":2,\"user\":\"123456789012345678\",\"hero\":\"Kadala\","
          "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,\"mainstat\":21400,"
          "\"items\":[{\"slot\":\"Head\",\"name\":\"Mask of the Searing Sky\","
          "\"ancient\":false,\"primal\":false},{\"slot\":\"Right Hand\","
          "\"name\":\"The Furnace\",\"ancient\":false,\"primal\":false}]}");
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
          "{\"v\":2,\"user\":\"123456789012345678\",\"hero\":\"Kadala\","
          "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,\"mainstat\":21400,"
          "\"items\":[{\"slot\":\"Neck\",\"name\":\"Ka\\\"da\\\\la\","
          "\"ancient\":false,\"primal\":false}]}");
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
    const size_t nWant = strlen("{\"v\":2,\"user\":\"123456789012345678\",\"hero\":\"Kadala\","
                               "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,"
                               "\"mainstat\":21400,\"items\":[{\"slot\":\"Head\","
                               "\"name\":\"Mask of the Searing Sky\",\"ancient\":false,"
                               "\"primal\":false},{\"slot\":\"Right Hand\","
                               "\"name\":\"The Furnace\",\"ancient\":false,\"primal\":false}]}");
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

    // 9. Sheet v2: every new field, in the exact JSON the bot reads.
    D3Sheet tV2 = Sample();
    tV2.szClass = "Barbarian";
    tV2.nLevel = 70;
    tV2.nParagon = 812;
    tV2.bHardcore = true;
    tV2.uSeason = 34;
    tV2.uPlayedSeconds = 123456;
    tV2.uDeaths = 42;
    tV2.bHasCurrency = true;
    tV2.uGold = 123456789;
    tV2.uBloodShards = 1200;
    tV2.bHasSession = true;
    tV2.uSessionMonsters = 100;
    tV2.uSessionElites = 5;
    tV2.uSessionGold = 50000;
    tV2.bHasParty = true;
    tV2.nParty = 2;
    tV2.arParty[0] = "Tide";
    tV2.arParty[1] = "Arno";
    tV2.uStats = D3_SHEET_STAT_ATTACK_SPEED | D3_SHEET_STAT_CRIT_CHANCE |
                 D3_SHEET_STAT_CRIT_DAMAGE | D3_SHEET_STAT_COOLDOWN_REDUCTION |
                 D3_SHEET_STAT_AREA_DAMAGE | D3_SHEET_STAT_LIFE |
                 D3_SHEET_STAT_ARMOR | D3_SHEET_STAT_ALL_RESIST;
    tV2.flAttackSpeed = 1.8;
    tV2.flCritChance = 55.0;
    tV2.flCritDamage = 480.0;
    tV2.flCooldownReduction = 35.0;
    tV2.flAreaDamage = 80.0;
    tV2.uLife = 650000;
    tV2.uArmor = 9000;
    tV2.uAllResist = 1200;
    tV2.nActive = 2;
    tV2.tActive[0].szName = "Bash";
    tV2.tActive[0].szRune = "Punish";
    tV2.tActive[1].szName = "Whirlwind";
    tV2.tActive[1].szRune = NULL;
    tV2.nPassive = 2;
    tV2.arPassive[0] = "Ruthless";
    tV2.arPassive[1] = "Berserker Rage";
    tV2.tItems[0].nQuality = 9;
    tV2.tItems[0].bAncient = true;
    tV2.tItems[0].bPrimal = false;
    tV2.tItems[1].nQuality = 9;
    tV2.tItems[1].bAncient = true;
    tV2.tItems[1].bPrimal = true;
    const size_t nV2 = D3SheetBuildJson(szJson, sizeof szJson, tV2);
    Check("the exact sheet v2 JSON", szJson,
          "{\"v\":2,\"user\":\"123456789012345678\",\"hero\":\"Kadala\","
          "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,\"mainstat\":21400,"
          "\"class\":\"Barbarian\",\"level\":70,\"paragon\":812,\"hardcore\":true,"
          "\"season\":34,\"played_seconds\":123456,\"deaths\":42,"
          "\"currency\":{\"gold\":123456789,\"blood_shards\":1200},"
          "\"session\":{\"monsters\":100,\"elites\":5,\"gold\":50000},"
          "\"party\":[\"Tide\",\"Arno\"],"
          "\"stats\":{\"attack_speed\":1.8,\"crit_chance\":55.0,\"crit_damage\":480.0,"
          "\"cooldown_reduction\":35.0,\"area_damage\":80.0,\"life\":650000,"
          "\"armor\":9000,\"all_resist\":1200},"
          "\"skills\":{\"active\":[{\"name\":\"Bash\",\"rune\":\"Punish\"},"
          "{\"name\":\"Whirlwind\"}],\"passive\":[\"Ruthless\",\"Berserker Rage\"]},"
          "\"items\":[{\"slot\":\"Head\",\"name\":\"Mask of the Searing Sky\","
          "\"quality\":9,\"ancient\":true,\"primal\":false},{\"slot\":\"Right Hand\","
          "\"name\":\"The Furnace\",\"quality\":9,\"ancient\":true,\"primal\":true}]}");
    CheckNumber("the v2 length returned is the text's length", nV2, strlen(szJson));
    CheckTrue("v2 keeps the v1 fields",
              strstr(szJson, "\"damage\":4270000,\"toughness\":31000000,\"healing\":120000,\"mainstat\":21400") != NULL);

    // 10. Optional v2 fields are left out when unset.
    D3Sheet tMin = Sample();
    D3SheetBuildJson(szJson, sizeof szJson, tMin);
    CheckTrue("minimal sheet has no class", strstr(szJson, "\"class\":") == NULL);
    CheckTrue("minimal sheet has no level", strstr(szJson, "\"level\":") == NULL);
    CheckTrue("minimal sheet has no paragon", strstr(szJson, "\"paragon\":") == NULL);
    CheckTrue("minimal sheet has no hardcore", strstr(szJson, "\"hardcore\":") == NULL);
    CheckTrue("minimal sheet has no season", strstr(szJson, "\"season\":") == NULL);
    CheckTrue("minimal sheet has no played_seconds", strstr(szJson, "\"played_seconds\":") == NULL);
    CheckTrue("minimal sheet has no deaths", strstr(szJson, "\"deaths\":") == NULL);
    CheckTrue("minimal sheet has no currency", strstr(szJson, "\"currency\":") == NULL);
    CheckTrue("minimal sheet has no session", strstr(szJson, "\"session\":") == NULL);
    CheckTrue("minimal sheet has no party", strstr(szJson, "\"party\":") == NULL);
    CheckTrue("minimal sheet has no stats", strstr(szJson, "\"stats\":") == NULL);
    CheckTrue("minimal sheet has no skills", strstr(szJson, "\"skills\":") == NULL);

    // 11. Only the stats whose bit is set are sent, and decimals keep up to two digits.
    D3Sheet tStat = Sample();
    tStat.uStats = D3_SHEET_STAT_ATTACK_SPEED | D3_SHEET_STAT_LIFE;
    tStat.flAttackSpeed = 1.8;
    tStat.uLife = 650000;
    D3SheetBuildJson(szJson, sizeof szJson, tStat);
    CheckTrue("only the set stats are sent",
              strstr(szJson, "\"stats\":{\"attack_speed\":1.8,\"life\":650000}") != NULL);
    D3Sheet tDec = Sample();
    tDec.uStats = D3_SHEET_STAT_CRIT_CHANCE | D3_SHEET_STAT_CRIT_DAMAGE |
                  D3_SHEET_STAT_COOLDOWN_REDUCTION;
    tDec.flCritChance = 0.05;
    tDec.flCritDamage = 12.34;
    tDec.flCooldownReduction = 0.0;
    D3SheetBuildJson(szJson, sizeof szJson, tDec);
    CheckTrue("decimals keep up to two digits",
              strstr(szJson, "\"crit_chance\":0.05,\"crit_damage\":12.34,\"cooldown_reduction\":0.0") != NULL);

    // 12. Unusable v2 texts are left out, never cut; valid ones stay.
    D3Sheet tBad = Sample();
    tBad.szClass = "Bad\xFF" "Class";
    tBad.bHasParty = true;
    tBad.nParty = 3;
    tBad.arParty[0] = "Tide";
    tBad.arParty[1] = "Bad\xFFName";
    tBad.arParty[2] = "Invalid Name";
    tBad.nActive = 2;
    tBad.tActive[0].szName = "Bash";
    tBad.tActive[0].szRune = "Bad\xFFRune";
    tBad.tActive[1].szName = "Invalid Skill";
    tBad.nPassive = 1;
    tBad.arPassive[0] = "Ruthless";
    D3SheetBuildJson(szJson, sizeof szJson, tBad);
    CheckTrue("a broken class name is left out", strstr(szJson, "\"class\":") == NULL);
    CheckTrue("a broken party name is left out", strstr(szJson, "\"party\":[\"Tide\"]") != NULL);
    CheckTrue("a broken rune is left out", strstr(szJson, "\"name\":\"Bash\"}") != NULL);
    CheckTrue("a game error skill name is left out", strstr(szJson, "Invalid Skill") == NULL);
    CheckTrue("a valid passive is kept", strstr(szJson, "\"passive\":[\"Ruthless\"]") != NULL);

    // 13. Counts are clamped, not trusted.
    D3Sheet tClamp = Sample();
    tClamp.bHasParty = true;
    tClamp.nParty = 9;
    for (int i = 0; i < D3_SHEET_PARTY; i++)
    {
        tClamp.arParty[i] = "P";
    }
    tClamp.nActive = 9;
    for (int i = 0; i < D3_SHEET_SKILLS; i++)
    {
        tClamp.tActive[i].szName = "S";
    }
    tClamp.nPassive = 9;
    for (int i = 0; i < D3_SHEET_PASSIVES; i++)
    {
        tClamp.arPassive[i] = "T";
    }
    D3SheetBuildJson(szJson, sizeof szJson, tClamp);
    CheckNumber("party count is clamped", (size_t)Count(szJson, "\"P\""), D3_SHEET_PARTY);
    CheckNumber("active skill count is clamped", (size_t)Count(szJson, "\"name\":\"S\""), D3_SHEET_SKILLS);
    CheckNumber("passive skill count is clamped", (size_t)Count(szJson, "\"T\""), D3_SHEET_PASSIVES);

    // 14. A full v2 sheet (13 items, 6 skills, 4 passives, 3 party, all stats) fits 16 KB.
    D3Sheet tBig = tV2;
    tBig.nItems = D3_SHEET_SLOTS;
    for (int i = 0; i < D3_SHEET_SLOTS; i++)
    {
        tBig.tItems[i].szSlot = kSlots[i];
        tBig.tItems[i].szName = kNames[i];
        tBig.tItems[i].nQuality = 9;
        tBig.tItems[i].bAncient = true;
        tBig.tItems[i].bPrimal = true;
    }
    tBig.nActive = D3_SHEET_SKILLS;
    for (int i = 0; i < D3_SHEET_SKILLS; i++)
    {
        tBig.tActive[i].szName = "Skill Name";
        tBig.tActive[i].szRune = "Rune Name";
    }
    tBig.nPassive = D3_SHEET_PASSIVES;
    for (int i = 0; i < D3_SHEET_PASSIVES; i++)
    {
        tBig.arPassive[i] = "Passive Name";
    }
    tBig.nParty = D3_SHEET_PARTY;
    for (int i = 0; i < D3_SHEET_PARTY; i++)
    {
        tBig.arParty[i] = "Party Name";
    }
    const size_t nBig = D3SheetBuildJson(szJson, sizeof szJson, tBig);
    CheckNumber("the sheet buffer is 16 KB", D3_SHEET_MAX, 16384);
    CheckTrue("a full v2 sheet fits the 16 KB buffer", nBig > 0 && nBig < D3_SHEET_MAX);
    CheckNumber("the full v2 sheet has 13 items", (size_t)Count(szJson, "\"slot\":"), D3_SHEET_SLOTS);
    CheckTrue("the full v2 sheet closes the JSON", nBig > 0 && strcmp(szJson + nBig - 3, "}]}") == 0);

    // 15. Quality 0 is left out; a positive quality is sent.
    D3Sheet tQ = Sample();
    tQ.nItems = 1;
    tQ.tItems[0].szSlot = "Head";
    tQ.tItems[0].szName = "Mask";
    tQ.tItems[0].nQuality = 0;
    D3SheetBuildJson(szJson, sizeof szJson, tQ);
    CheckTrue("quality 0 is left out", strstr(szJson, "\"quality\":") == NULL);

    printf("\n%d check(s), %d failed\n", s_nChecks, s_nFailed);
    return s_nFailed ? 1 : 0;
}
