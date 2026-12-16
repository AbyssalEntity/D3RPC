// Discord presence (setting discord; src/host/discord.cpp talks to Discord): what the player
// is doing, as two lines. Line 1 is the place (rift, area and act, or menus); line 2 is the
// class, level, Paragon and Hardcore mark. The large picture is discord_image with the
// mission as its hover; the small one is the difficulty's picture and name. The bar is the
// party size, the rift's progress, or this level's experience below 70; at 70 alone it is
// empty. A number is rounded down to a step of three, and the host is told only when the text
// changes. The sheet (src/host/sheet_json.h) is built here at most every ten seconds and
// posted by the host when sheet_url and sheet_key are set (src/host/sheet_post.h). Sheet v2
// adds the class, level, Paragon, Hardcore, season, play time, currency, session counts,
// party, stats, skills and item quality; every new field is optional. Nothing is read from
// the save.
#include "../host/presence_activity.h"
#include "../host/sheet_json.h"
#include "X/Client/CGame.h"
#include "X/Client/CPlayer.h"
#include "X/Client/Console/Online.h"
#include "X/Common/ActorCommonData.h"
#include "X/Common/ActorInventory.h"
#include "X/Common/Attributes/FastAttribute.h"
#include "X/Common/Definitions/GlobalDefinition.h"
#include "X/Common/Definitions/HeroDefinition.h"
#include "X/Common/Definitions/LevelAreaDefinition.h"
#include "X/Common/Definitions/StringListDefinition.h"
#include "X/Common/Game.h"
#include "X/Common/GlobalSNO.h"
#include "X/Common/Items.h"
#include "X/Common/ItemsSwig.h"
#include "X/Common/Player.h"
#include "X/Common/Quests/Quests.h"

#include <chrono>
#include <stdio.h>

// X/Common/ExperienceCommon.cpp:17: the experience the hero has in this level (Paragon experience
// at level 70). The character screen shows it as its own over this plus GetExperienceNext().
uint64 ExperienceGetCurrentLevelXP(const ActorCommonData & tACD, const BOOL bUseAlt);

// X/Common/GameCommonData.cpp: the act the game runs (ACT_OPEN_WORLD in adventure mode), and
// whether this is adventure mode.
int32 GameGetCurrentAct();
BOOL GameIsOpenWorld();

// X/Common/ActorCommonData.cpp: in a Nephalem Rift or a Greater Rift, and in a Challenge Rift.
BOOL ACDIsInTieredLootRun(const ActorCommonData & tACD);
BOOL ACDIsInChallengeRift(const ActorCommonData & tACD);

// X/Common/NephalemRiftCommon.cpp: whether the open rift is a Greater Rift (it has a tier), and
// which tier it is (the first tier is 0). A Nephalem Rift has no tier.
namespace NephalemRift { BOOL IsTieredRiftActive(); int32 GetActiveTieredRiftLevel(); }

// X/Common/Player.cpp: a hero that dies once and stays dead. It never changes for a hero.
BOOL PlayerIsHardcore(const Player * ptPlayer);

// X/Common/Player.cpp: the hero's name, as the character screen shows it, and the hero's
// total play time in seconds.
CRefString PlayerGetHeroName(const Player & tPlayer);
uint32 PlayerGetPlayedSeconds(const Player & tPlayer);

// X/Common/Powers/PowersCommon.cpp: a skill's or passive's name label, its rune name, and
// the character sheet's critical hit chance and damage.
CRefString PowerGetNameLabel(SNO snoPower);
CRefString PowerGetRuneName(SNO snoPower, RuneType eRuneType);
float PowerComputeCritChance(const ActorCommonData * ptACDAttacker, BOOL bUsedForDPS);
float PowerComputeCritDamageScalar(const ActorCommonData * ptACDAttacker);

// X/Common/Quests/Quests.cpp: the bounty in this area, the quest the campaign is on, and the name
// the game shows for either.
SNO QuestGetActiveBountyForLevelArea(SNO snoLevelArea, BOOL bCheckAdditionalLevelAreas);
QuestInstance * GetLeadingMainLineQuest();
CRefString QuestsGetUIName(SNO snoQuest);

namespace {

// The class: its short name for the second line, and the name of its picture in the Discord
// application (Rich Presence, Art Assets). No such picture: Discord shows the application's own.
struct ClassInfo
{
    PlayerClass eClass;
    const char * szShort;
    const char * szImage;
    const char * szFull;
};

const ClassInfo kClasses[] = {
    {PLAYER_CLASS_DEMONHUNTER, "DH", "demon_hunter", "Demon Hunter"},
    {PLAYER_CLASS_BARBARIAN, "Barb", "barbarian", "Barbarian"},
    {PLAYER_CLASS_WIZARD, "Wiz", "wizard", "Wizard"},
    {PLAYER_CLASS_WITCHDOCTOR, "WD", "witch_doctor", "Witch Doctor"},
    {PLAYER_CLASS_MONK, "Monk", "monk", "Monk"},
    {PLAYER_CLASS_CRUSADER, "Crus", "crusader", "Crusader"},
    {PLAYER_CLASS_NECROMANCER, "Necro", "necromancer", "Necromancer"},
};

const ClassInfo & sClassInfo(PlayerClass eClass)
{
    for (const ClassInfo & t : kClasses)
    {
        if (t.eClass == eClass)
        {
            return t;
        }
    }
    static const ClassInfo sOther = {PLAYER_CLASS_NONE, "Hero", "hero", "Hero"};
    return sOther;
}

double sNow()   // steady on every system, Windows included (no POSIX clock_gettime)
{
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// The rift's progress in percent, 0 to 100, or -1 when the game has no number for it. The game
// counts it in "experience percent" units, of the game's own flTieredLootRunXPPercentToComplete
// (250 in the shipped data); that is the division the game's own rift bar does.
int sRiftPercent()
{
    const float flProgress = CGameGlobalsGet().flDungeonFinderProgress;
    if (flProgress <= 0.0f)
    {
        return 0;
    }
    float flNeeded = 0.0f;
    if (gptGroupDefGlobal)   // before the game's data is loaded there is nothing to read
    {
        ScopedGlobalDefinitionLockR pdefGlobal;
        if (pdefGlobal)
        {
            flNeeded = pdefGlobal->flTieredLootRunXPPercentToComplete;
        }
    }
    if (flNeeded <= 0.0f)
    {
        return -1;   // no number worth showing: better no bar than a bar of the wrong size
    }
    const int nPercent = (int)(flProgress * 100.0f / flNeeded);
    return nPercent < 0 ? 0 : nPercent > 100 ? 100 : nPercent;
}

// The sheet's slot labels, in cgtPlayerInventorySlotsEquippedOnly's order (X/Common/ActorInventory.cpp).
const char * const kSheetSlots[D3_SHEET_SLOTS] = {
    "Head", "Torso", "Right Hand", "Left Hand", "Hands", "Waist", "Feet",
    "Shoulders", "Legs", "Bracers", "Left Finger", "Right Finger", "Neck",
};

// A number as the bot takes it: whole, not negative, and 0 for anything too big for it.
uint64 sSheetNumber(float flValue)
{
    if (!(flValue > 0.0f) || flValue >= (float)D3_SHEET_NUMBER_MAX)
    {
        return 0;
    }
    return (uint64)(flValue + 0.5f);
}

// A currency amount as the bot takes it: whole, not negative, and 0 for anything too big.
uint64 sSheetCount(int64 nValue)
{
    if (nValue <= 0 || (uint64)nValue > D3_SHEET_NUMBER_MAX)
    {
        return 0;
    }
    return (uint64)nValue;
}

// A stat value the bot can take: finite, not negative, and not huge. NaN fails the first test.
bool sSheetStat(float flValue, double & flOut)
{
    if (!(flValue >= 0.0f) || flValue > 1.0e9f)
    {
        return false;
    }
    flOut = (double)flValue;
    return true;
}

// The sheet /player shows: the hero's name, the four character-screen numbers, the 13 equipped
// items and the optional sheet v2 fields. Built at most every ten seconds and handed to the
// host (src/host/sheet_post.h), which posts it to the bot when sheet_url and sheet_key are
// both set. No item tooltip, affix or stat is read: only the names and the character-screen
// numbers.
void sUpdateSheet(ActorCommonData & tACD, const Player * ptPlayer, PlayerClass eClass, int nLevel, int nParagon)
{
    static double s_flNext;
    const double flNow = sNow();
    if (flNow < s_flNext)
    {
        return;
    }
    s_flNext = flNow + 10.0;
    if (!d3_sheet_enabled())
    {
        d3_sheet(NULL);   // no address or no key: logged once, then nothing is built or sent
        return;
    }
    char szUser[24] = "";
    if (d3_discord_user_id(szUser, sizeof szUser) == 0)
    {
        static bool s_toldNoUser;
        if (!s_toldNoUser)
        {
            fprintf(stderr, "sheet: no Discord user id yet (is the Discord program running?); the sheet waits\n");
            s_toldNoUser = true;
        }
        d3_sheet(NULL);   // Discord has not said who the player is yet
        return;
    }
    D3Sheet tSheet = {};
    tSheet.szUser = szUser;
    CRefString sHero;
    if (ptPlayer)
    {
        sHero = PlayerGetHeroName(*ptPlayer);
        tSheet.szHero = sHero.str();
    }
    if (eClass != PLAYER_CLASS_NONE)
    {
        tSheet.szClass = sClassInfo(eClass).szFull;
    }
    if (nLevel > 0)
    {
        tSheet.nLevel = nLevel;
    }
    if (nParagon > 0)
    {
        tSheet.nParagon = nParagon;
    }
    if (ptPlayer && PlayerIsHardcore(ptPlayer))
    {
        tSheet.bHardcore = true;
    }
    if (GameIsSeasonal())
    {
        const uint32 uSeason = GameGetCurrentSeason();
        if (uSeason > 0)
        {
            tSheet.uSeason = uSeason;
        }
    }
    if (ptPlayer)
    {
        const uint32 uPlayed = PlayerGetPlayedSeconds(*ptPlayer);
        if (uPlayed > 0)
        {
            tSheet.uPlayedSeconds = uPlayed;
        }
        // Hero deaths: the game's only accessible counters (Player.nDeaths and
        // STAT_COUNTER_PLAYER_DEATHS) count PVP deaths, not hero deaths, so the deaths field
        // is left out until a confirmed counter exists.
        tSheet.bHasSession = true;
        tSheet.uSessionMonsters = ptPlayer->tConsoleCounters.uMonstersKilled;
        tSheet.uSessionElites = ptPlayer->tConsoleCounters.uElitesKilled;
        tSheet.uSessionGold = ptPlayer->tConsoleCounters.uGoldPickedUp;
    }
    tSheet.bHasCurrency = true;
    tSheet.uGold = sSheetCount(tACD.GetCurrencyAmount(CURRENCY_GOLD));
    tSheet.uBloodShards = sSheetCount(tACD.GetCurrencyAmount(CURRENCY_BLOODSHARDS));
    // Party: the other local party members; empty when alone. atMembers stays in scope
    // until the JSON is built: the sheet keeps pointers into its names.
    Console::Online::PartyMember atMembers[4];
    tSheet.bHasParty = true;
    {
        const uint32 uMembers = Console::Online::PartyGetLocalMembers(atMembers, FALSE);
        for (uint32 i = 0; i < uMembers && i < 4 && tSheet.nParty < D3_SHEET_PARTY; i++)
        {
            if (atMembers[i].bIsLocal)
            {
                continue;
            }
            if (d3_sheet_detail::NameFits(atMembers[i].szName, D3_SHEET_PARTY_NAME))
            {
                tSheet.arParty[tSheet.nParty++] = atMembers[i].szName;
            }
        }
    }
    // Stats: the same calls the game's character details screen uses.
    double flStat = 0.0;
    if (sSheetStat(tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_ATTACKS_PER_SECOND_TOTAL)), flStat))
    {
        tSheet.uStats |= D3_SHEET_STAT_ATTACK_SPEED;
        tSheet.flAttackSpeed = flStat;
    }
    if (sSheetStat(PowerComputeCritChance(&tACD, FALSE) * 100.0f, flStat))
    {
        tSheet.uStats |= D3_SHEET_STAT_CRIT_CHANCE;
        tSheet.flCritChance = flStat;
    }
    if (sSheetStat((PowerComputeCritDamageScalar(&tACD) - 1.0f) * 100.0f, flStat))
    {
        tSheet.uStats |= D3_SHEET_STAT_CRIT_DAMAGE;
        tSheet.flCritDamage = flStat;
    }
    if (sSheetStat(tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_POWER_COOLDOWN_REDUCTION_PERCENT_ALL_CAPPED)) * 100.0f, flStat))
    {
        tSheet.uStats |= D3_SHEET_STAT_COOLDOWN_REDUCTION;
        tSheet.flCooldownReduction = flStat;
    }
    if (sSheetStat(tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_SPLASH_DAMAGE_EFFECT_PERCENT)) * 100.0f, flStat))
    {
        tSheet.uStats |= D3_SHEET_STAT_AREA_DAMAGE;
        tSheet.flAreaDamage = flStat;
    }
    const uint64 uLife = sSheetNumber(tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_HITPOINTS_MAX_TOTAL)));
    if (uLife > 0)
    {
        tSheet.uStats |= D3_SHEET_STAT_LIFE;
        tSheet.uLife = uLife;
    }
    const uint64 uArmor = sSheetNumber(tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_ARMOR_TOTAL)));
    if (uArmor > 0)
    {
        tSheet.uStats |= D3_SHEET_STAT_ARMOR;
        tSheet.uArmor = uArmor;
    }
    // All resistance: the average of the six damage types, the same average the game uses for
    // its damage reduction (ActorCommonData::GetDamageReductionPercent).
    float flResistSum = 0.0f;
    int nResistTypes = 0;
    for (int nDamageType = 0; nDamageType < NUM_DAMAGE_TYPES - 1; nDamageType++)
    {
        flResistSum += tACD.AttributesGetFloat(MakeAttribKey(ATTRIBUTE_RESISTANCE_TOTAL, nDamageType));
        nResistTypes++;
    }
    if (nResistTypes > 0)
    {
        const uint64 uResist = sSheetNumber(flResistSum / (float)nResistTypes);
        if (uResist > 0)
        {
            tSheet.uStats |= D3_SHEET_STAT_ALL_RESIST;
            tSheet.uAllResist = uResist;
        }
    }
    // Skills: the six active skills with their runes, and the four passives.
    CRefString arSkillNames[D3_SHEET_SKILLS];
    CRefString arRuneNames[D3_SHEET_SKILLS];
    CRefString arPassiveNames[D3_SHEET_PASSIVES];
    if (ptPlayer)
    {
        const PlayerSavedData & tSaved = ptPlayer->tHeroStateData.tSavedData;
        for (int i = 0; i < D3_SHEET_SKILLS; i++)
        {
            const SNO snoPower = tSaved.tActiveSkills[i].snoSkill;
            if (snoPower == SNO_NONE)
            {
                continue;
            }
            CRefString sLabel = PowerGetNameLabel(snoPower);
            arSkillNames[tSheet.nActive] = StringListFetch(GlobalSNOGet(GLOBALSNO_STRINGLIST_POWERS), sLabel.str());
            if (!d3_sheet_detail::NameFits(arSkillNames[tSheet.nActive].str(), D3_SHEET_SKILL))
            {
                continue;
            }
            tSheet.tActive[tSheet.nActive].szName = arSkillNames[tSheet.nActive].str();
            const RuneType eRune = tSaved.tActiveSkills[i].eRuneType;
            if (eRune >= 0 && eRune < RUNE_TYPE_COUNT)
            {
                arRuneNames[tSheet.nActive] = PowerGetRuneName(snoPower, eRune);
                if (d3_sheet_detail::NameFits(arRuneNames[tSheet.nActive].str(), D3_SHEET_RUNE))
                {
                    tSheet.tActive[tSheet.nActive].szRune = arRuneNames[tSheet.nActive].str();
                }
            }
            tSheet.nActive++;
        }
        for (int i = 0; i < D3_SHEET_PASSIVES; i++)
        {
            const SNO snoPower = tSaved.snoTraits[i];
            if (snoPower == SNO_NONE)
            {
                continue;
            }
            CRefString sLabel = PowerGetNameLabel(snoPower);
            arPassiveNames[tSheet.nPassive] = StringListFetch(GlobalSNOGet(GLOBALSNO_STRINGLIST_POWERS), sLabel.str());
            if (!d3_sheet_detail::NameFits(arPassiveNames[tSheet.nPassive].str(), D3_SHEET_SKILL))
            {
                continue;
            }
            tSheet.arPassive[tSheet.nPassive] = arPassiveNames[tSheet.nPassive].str();
            tSheet.nPassive++;
        }
    }
    const BOOL bDualWield = ACDIsDualWielding(tACD, TRUE);
    tSheet.uDamage = sSheetNumber(tACD.GetDPSValue(bDualWield));
    tSheet.uToughness = sSheetNumber(tACD.GetEHPValue());
    tSheet.uHealing = sSheetNumber(tACD.GetHealingValue(bDualWield, NULL));
    float flMain = 0.0f;
    const int nPrimary = tACD.AttributesGetInt(FastAttribKey(ATTRIBUTE_PRIMARY_DAMAGE_ATTRIBUTE));
    if (nPrimary == PRIMARY_DAMAGE_ATTRIBUTE_STRENGTH)
    {
        flMain = tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_STRENGTH_TOTAL));
    }
    else if (nPrimary == PRIMARY_DAMAGE_ATTRIBUTE_DEXTERITY)
    {
        flMain = tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_DEXTERITY_TOTAL));
    }
    else if (nPrimary == PRIMARY_DAMAGE_ATTRIBUTE_INTELLIGENCE)
    {
        flMain = tACD.AttributesGetFloat(FastAttribKey(ATTRIBUTE_INTELLIGENCE_TOTAL));
    }
    tSheet.uMainStat = sSheetNumber(flMain);
    CRefString arItems[D3_SHEET_SLOTS];   // the names stay alive until the sheet is built
    InventoryLocation tLoc = {};
    tLoc.idACDContainer = tACD.id;
    tLoc.pt.Set(0, 0);
    int nItems = 0;
    for (int i = 0; i < D3_SHEET_SLOTS; i++)
    {
        tLoc.eSlot = cgtPlayerInventorySlotsEquippedOnly[i];
        ActorCommonData * ptItem = ACDTryToGet(ACDInventoryGetItemInSlot(tLoc));
        if (!ptItem)
        {
            continue;   // an empty slot
        }
        arItems[nItems] = ItemGetDisplayName(*ptItem, FALSE, FALSE, FALSE, TRUE);
        tSheet.tItems[nItems].szSlot = kSheetSlots[i];
        tSheet.tItems[nItems].szName = arItems[nItems].str();
        const int nQuality = ItemGetQualityLevel(*ptItem);
        tSheet.tItems[nItems].nQuality = nQuality > 0 ? nQuality : 0;
        const AncientRank eRank = ItemGetAncientRank(*ptItem);
        tSheet.tItems[nItems].bAncient = eRank > 0;
        tSheet.tItems[nItems].bPrimal = eRank == ANCIENT_RANK_PRIMAL_ANCIENT;
        nItems++;
    }
    tSheet.nItems = nItems;
    char szJson[D3_SHEET_MAX];
    if (D3SheetBuildJson(szJson, sizeof szJson, tSheet) == 0)
    {
        d3_sheet(NULL);   // never half a sheet
        return;
    }
    d3_sheet(szJson);
}

}  // namespace

void D3ModPresenceUpdate()
{
    static double s_flNext;
    static double s_flMenusSince;   // when the menus began; 0 while a hero is loaded
    const double flNow = sNow();
    if (flNow < s_flNext)
    {
        return;
    }
    s_flNext = flNow + 2.0;
    if (!d3_mod_on("discord"))
    {
        d3_presence(NULL);
        d3_sheet(NULL);   // the sheet belongs to the Discord feature
        return;
    }
    ActorCommonData * ptACD = CGameIsValid() ? ACDTryToGet(LocalPlayerACDGet()) : NULL;
    if (!ptACD)
    {
        // The main menu: no hero is loaded, so there is no game to follow. Once five minutes pass
        // here the player is away, not reading the menus. A loaded hero never shows this, however
        // long the player stands still in a town or in the pause menu.
        if (s_flMenusSince == 0.0)
        {
            s_flMenusSince = flNow;
        }
        const bool bIdle = flNow - s_flMenusSince >= 300.0;
        const D3PresenceActivity tMenus = {bIdle ? "Idle in the menus" : "In the menus", "", 0, 0, NULL, NULL, NULL, NULL};
        d3_sheet(NULL);   // no hero loaded: no gear to show
        d3_presence(&tMenus);
        return;
    }
    s_flMenusSince = 0.0;
    // The act the hero is in, as a number 1 to 5 (0: none, as in a rift or in adventure mode).
    int nAct = -1;
    const SNO snoLevelArea = ACDGetLevelArea(*ptACD);
    if (snoLevelArea != SNO_NONE)
    {
        nAct = LevelAreaGetAct(snoLevelArea);
        if (nAct < 0 || nAct > 400)
        {
            nAct = GameGetCurrentAct();   // a custom zone's area name starts with no A1..A5
        }
    }
    const int nActNo = nAct >= 0 && nAct <= 400 && nAct % 100 == 0 ? nAct / 100 + 1 : 0;

    // First line: what the player is doing. A rift is the thing itself, so its area name is left
    // out; in the story the area stays, because there the place is the progress.
    const BOOL bInRift = ACDIsInTieredLootRun(*ptACD);
    const BOOL bGreaterRift = bInRift && NephalemRift::IsTieredRiftActive();
    char szWhere[128] = "";
    if (bInRift)
    {
        if (ACDIsInChallengeRift(*ptACD))
        {
            snprintf(szWhere, sizeof szWhere, "Challenge Rift");   // no tier: the week sets it
        }
        else
        {
            // The game counts the tiers from 0; players and the game's own screens count from 1.
            const int nTier = bGreaterRift ? NephalemRift::GetActiveTieredRiftLevel() + 1 : 0;
            D3PresenceRiftLine(szWhere, sizeof szWhere, bGreaterRift != FALSE, nTier);
        }
    }
    else if (snoLevelArea != SNO_NONE)
    {
        CRefString sArea = LevelAreaGetLocalizedName(snoLevelArea);
        D3PresenceAddPart(szWhere, sizeof szWhere, sArea.str());
    }
    if (!bInRift && nActNo)
    {
        char szAct[16];
        snprintf(szAct, sizeof szAct, "Act %d", nActNo);
        D3PresenceAddPart(szWhere, sizeof szWhere, szAct);
    }
    // The small picture is the difficulty's picture, and its hover names the difficulty. A number
    // the game cannot explain gives neither: no picture key, no hover.
    const int nDifficulty = GameGetHandicapLevel();
    const char * szDifficultyKey = D3PresenceDifficultyKey(nDifficulty);
    // The hover's name: diff_name_<key> in mods.txt when the player has written one, else the
    // game's word for it in the language setting discord_language ("de", "frFR", "zh-TW"...).
    char szDifficulty[64] = "";
    if (*szDifficultyKey)
    {
        char szSetting[48];
        snprintf(szSetting, sizeof szSetting, "diff_name_%s", szDifficultyKey + 5);   // "diff_" off
        const char * szOwn = d3_mod_str(szSetting);
        if (szOwn && *szOwn)
        {
            snprintf(szDifficulty, sizeof szDifficulty, "%s", szOwn);
        }
        else
        {
            D3PresenceDifficultyName(szDifficulty, sizeof szDifficulty, nDifficulty, d3_mod_str("discord_language"));
        }
    }

    // Second line: the class and the level, the Paragon level once there is one, and the Hardcore
    // mark. These describe the hero, not the moment: they are read live so that a hero switch
    // shows the new hero, and they never come and go during a game.
    const PlayerClass eClass = PlayerGetPlayerClass(ptACD);
    const int nLevel = ptACD->AttributesGetInt(FastAttribKey(ATTRIBUTE_LEVEL));
    const int nParagon = ptACD->AttributesGetInt(FastAttribKey(ATTRIBUTE_ALT_LEVEL));
    char szWho[128] = "";
    D3PresenceAddPart(szWho, sizeof szWho, sClassInfo(eClass).szShort);
    char szLevel[32];
    snprintf(szLevel, sizeof szLevel, "LVL %d", nLevel);
    D3PresenceAddPart(szWho, sizeof szWho, szLevel);
    if (nParagon > 0)
    {
        char szParagon[32];
        snprintf(szParagon, sizeof szParagon, "Paragon %d", nParagon);
        D3PresenceAddPart(szWho, sizeof szWho, szParagon);
    }
    const Player * ptPlayer = PlayerGetByACD(ptACD->id);
    if (ptPlayer && PlayerIsHardcore(ptPlayer))
    {
        D3PresenceAddPart(szWho, sizeof szWho, "HC");
    }
    sUpdateSheet(*ptACD, ptPlayer, eClass, nLevel, nParagon);

    // The large picture's hover: the mission here (the bounty), else the campaign's quest. In
    // adventure mode with no bounty in this area there is nothing, so the picture has no hover.
    char szMission[96] = "";
    if (snoLevelArea != SNO_NONE)
    {
        SNO snoQuest = QuestGetActiveBountyForLevelArea(snoLevelArea, TRUE);
        if (snoQuest == SNO_NONE && !GameIsOpenWorld())
        {
            QuestInstance * ptQuest = GetLeadingMainLineQuest();
            if (ptQuest)
            {
                snoQuest = ptQuest->snoQuest;
            }
        }
        if (snoQuest != SNO_NONE)
        {
            CRefString sName = QuestsGetUIName(snoQuest);
            if (D3PresenceNameUsable(sName.str()))   // never an error or placeholder text
            {
                D3PresenceAppend(szMission, sizeof szMission, sName.str());
            }
        }
    }

    // The large picture is the game icon (setting discord_image). With discord_act_images on, and
    // those pictures uploaded, where the hero is names it instead (act1 to act5, rift).
    const char * szLarge = "";
    char szLargeKey[8];
    if (d3_mod_on("discord_act_images"))
    {
        if (bInRift)
        {
            szLarge = "rift";
        }
        else if (nActNo)
        {
            snprintf(szLargeKey, sizeof szLargeKey, "act%d", nActNo);
            szLarge = szLargeKey;
        }
    }

    // The bar under the lines: one number, and the first of these that fits wins. In a party it is
    // the players; alone in a rift it is the rift's progress; alone below 70 it is this level's
    // experience; alone at 70 it is nothing, because Paragon experience moves too slowly to see.
    const int nPlayers = PlayerGetNumPlayers();
    D3PresenceActivity t = {szWhere, szWho, 0, 0, szLarge, szMission,
                            *szDifficultyKey ? szDifficultyKey : "", szDifficulty};
    if (nPlayers > 1)
    {
        t.nParty = nPlayers;
        t.nPartyMax = MAX_PLAYERS;
        d3_presence(&t);
        return;
    }
    int nBar = -1;
    if (bInRift)
    {
        nBar = sRiftPercent();
    }
    else if (nLevel > 0 && nLevel < 70)
    {
        const BOOL bParagon = ptACD->ShouldUseAltLevels();
        const uint64 uEarned = ExperienceGetCurrentLevelXP(*ptACD, bParagon);
        const uint64 uNeeded = bParagon ? ptACD->GetAltExperienceNext() : ptACD->GetExperienceNext();
        if (uEarned + uNeeded > 0)
        {
            nBar = (int)(uEarned * 100 / (uEarned + uNeeded));
        }
    }
    if (nBar >= 0)
    {
        t.nParty = D3PresenceProgressStep(nBar);
        t.nPartyMax = 100;
    }
    d3_presence(&t);
}
