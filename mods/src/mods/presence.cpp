// Discord presence (setting discord; src/host/discord.cpp talks to Discord): what the player is
// doing, as their Discord profile shows it. Two lines.
//   line 1  what you do: in a rift the rift ("Greater Rift 87", "Nephalem Rift"); in the story the
//           area and its act ("The Forsaken Nave · Act 1"), because the place is the progress
//           there; with no hero loaded the menus.
//   line 2  who you are: the class (short), the level, the Paragon level, and the Hardcore mark.
//           A hero keeps these for its whole life, so they never come and go.
// The large picture is the game's icon (setting discord_image), with the mission in this area as
// its hover; the small one is the difficulty's picture, its hover naming the difficulty.
// The bar under the lines is one number, and only one:
//   a party of two or more   the players in the game (3 of 4)
//   in a rift                the rift's progress (63 of 100)
//   below 70, alone          this level's experience (36 of 100)
//   else                     nothing: at 70 alone the bar would be Paragon experience, which one
//                            level barely moves, and a bar that sits still looks broken.
// A number is rounded down to a step of three (0, 3, 6 ... 99, 100). The host is told only when
// the text really changes, so the card does not follow every kill, and "Idle" exists only in the
// main menu: a loaded hero shows where it is, however long the player stands still.
//
// D3ModDevToolsUpdate (src/mods/dev.cpp), on the UI's thread once per input update, calls
// D3ModPresenceUpdate. It looks at most every two seconds and hands the text to the host,
// whose own thread sends it to Discord when it changes. The sheet (src/host/sheet_json.h) is
// built here too, at most every ten seconds; the host posts it to the bot's endpoint when
// sheet_url and sheet_key are both set (src/host/sheet_post.h). With either empty, nothing
// leaves the computer for it. Nothing is read from the save.
#include "../host/presence_activity.h"
#include "../host/sheet_json.h"
#include "X/Client/CGame.h"
#include "X/Client/CPlayer.h"
#include "X/Common/ActorCommonData.h"
#include "X/Common/ActorInventory.h"
#include "X/Common/Attributes/FastAttribute.h"
#include "X/Common/Definitions/GlobalDefinition.h"
#include "X/Common/Definitions/HeroDefinition.h"
#include "X/Common/Definitions/LevelAreaDefinition.h"
#include "X/Common/Game.h"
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

// X/Common/Player.cpp: the hero's name, as the character screen shows it.
CRefString PlayerGetHeroName(const Player & tPlayer);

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
};

const ClassInfo kClasses[] = {
    {PLAYER_CLASS_DEMONHUNTER, "DH", "demon_hunter"},
    {PLAYER_CLASS_BARBARIAN, "Barb", "barbarian"},
    {PLAYER_CLASS_WIZARD, "Wiz", "wizard"},
    {PLAYER_CLASS_WITCHDOCTOR, "WD", "witch_doctor"},
    {PLAYER_CLASS_MONK, "Monk", "monk"},
    {PLAYER_CLASS_CRUSADER, "Crus", "crusader"},
    {PLAYER_CLASS_NECROMANCER, "Necro", "necromancer"},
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
    static const ClassInfo sOther = {PLAYER_CLASS_NONE, "Hero", "hero"};
    return sOther;
}

double sNow()   // steady on every system, Windows included (no POSIX clock_gettime)
{
    return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count();
}

// The rift's progress in percent, 0 to 100, or -1 when the game has no number for it. The client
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

// The sheet /player shows: the hero's name, the four character-screen numbers and the 13 equipped
// items. Built at most every ten seconds and handed to the host (src/host/sheet_post.h), which
// posts it to the bot when sheet_url and sheet_key are both set. No item tooltip, affix or
// stat is read: only the names.
void sUpdateSheet(ActorCommonData & tACD, const Player * ptPlayer)
{
    static double s_flNext;
    const double flNow = sNow();
    if (flNow < s_flNext)
    {
        return;
    }
    s_flNext = flNow + 10.0;
    const char * szUrl = d3_mod_str("sheet_url");
    const char * szKey = d3_mod_str("sheet_key");
    if (!szUrl || !*szUrl || !szKey || !*szKey)
    {
        d3_sheet(NULL);   // no address or no key: nothing is built and nothing is sent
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
    sUpdateSheet(*ptACD, ptPlayer);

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
