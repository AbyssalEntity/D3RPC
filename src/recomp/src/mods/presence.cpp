// Discord presence (setting discord; src/host/discord.cpp talks to Discord): what the player is
// doing, as their Discord profile shows it. Two lines: the area and its act; then the class
// (short) and the level. The large picture is the game's icon, with the mission in this area as
// its hover; the small one is the difficulty's picture, its hover naming the difficulty. The bar
// under the lines is the hero's experience in the current level (or the players, in a party).
//
// D3ModDevToolsUpdate (src/mods/dev.cpp), on the UI's thread once per input update, calls
// D3ModPresenceUpdate. It looks at most every two seconds and hands the text to the host,
// whose own thread sends it to Discord when it changes. Nothing is read from the save or sent
// anywhere but to the Discord program on this computer.
#include "../host/presence_activity.h"
#include "X/Client/CGame.h"
#include "X/Client/CPlayer.h"
#include "X/Common/ActorCommonData.h"
#include "X/Common/Attributes/FastAttribute.h"
#include "X/Common/Definitions/LevelAreaDefinition.h"
#include "X/Common/Game.h"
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

// X/Common/ActorCommonData.cpp: in a Nephalem Rift or a Greater Rift.
BOOL ACDIsInTieredLootRun(const ActorCommonData & tACD);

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

}  // namespace

void D3ModPresenceUpdate()
{
    static double s_flNext;
    const double flNow = sNow();
    if (flNow < s_flNext)
    {
        return;
    }
    s_flNext = flNow + 2.0;
    if (!d3_mod_on("discord"))
    {
        d3_presence(NULL);
        return;
    }
    ActorCommonData * ptACD = CGameIsValid() ? ACDTryToGet(LocalPlayerACDGet()) : NULL;
    if (!ptACD)
    {
        const D3PresenceActivity tMenus = {"In the menus", "", 0, 0, NULL, NULL, NULL, NULL};
        d3_presence(&tMenus);
        return;
    }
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

    // First line: the area the hero stands in, then its act. The difficulty is not here: it is
    // the small picture's hover, a few lines down.
    char szWhere[128] = "";
    if (snoLevelArea != SNO_NONE)
    {
        CRefString sArea = LevelAreaGetLocalizedName(snoLevelArea);
        D3PresenceAddPart(szWhere, sizeof szWhere, sArea.str());
    }
    if (nActNo)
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

    // Second line: the class and the level, and the Paragon level once there is one.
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
        if (ACDIsInTieredLootRun(*ptACD))
        {
            szLarge = "rift";
        }
        else if (nActNo)
        {
            snprintf(szLargeKey, sizeof szLargeKey, "act%d", nActNo);
            szLarge = szLargeKey;
        }
    }

    // The bar under the lines: the experience this level has, of all it needs, when alone; the
    // players in the game when not (Discord shows "36 of 100", "2 of 4").
    const int nPlayers = PlayerGetNumPlayers();
    D3PresenceActivity t = {szWhere, szWho, 0, 100, szLarge, szMission,
                            *szDifficultyKey ? szDifficultyKey : "", szDifficulty};
    if (nPlayers > 1)
    {
        t.nParty = nPlayers;
        t.nPartyMax = MAX_PLAYERS;
        d3_presence(&t);
        return;
    }
    const BOOL bParagon = ptACD->ShouldUseAltLevels();
    const uint64 uEarned = ExperienceGetCurrentLevelXP(*ptACD, bParagon);
    const uint64 uNeeded = bParagon ? ptACD->GetAltExperienceNext() : ptACD->GetExperienceNext();
    t.nParty = 0;
    if (uEarned + uNeeded > 0)
    {
        t.nParty = (int)(uEarned * 100 / (uEarned + uNeeded));
    }
    d3_presence(&t);
}
