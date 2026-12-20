#include "host_session.h"

#define D3_SHEET_POST_NO_API 1
#include "../host/sheet_post.h"
#undef D3_SHEET_POST_NO_API
#include "../compat/d3_mod_settings.h"

extern "C" size_t d3_discord_user_id(char * szOut, size_t cbOut);

#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <chrono>
#include <condition_variable>
#include <mutex>
#include <string>
#include <thread>

#ifndef D3_HOST_SESSION_HEARTBEAT_SECONDS
#define D3_HOST_SESSION_HEARTBEAT_SECONDS 30
#endif

#ifdef D3_SHEET_NO_SEND

extern "C" int d3_host_session_start(const struct D3HostSessionStart *, struct D3HostSessionInfo * ptInfo)
{
    if (ptInfo)
    {
        memset(ptInfo, 0, sizeof(*ptInfo));
        snprintf(ptInfo->szError, sizeof ptInfo->szError, "this build does not send host sessions");
    }
    return 0;
}

extern "C" void d3_host_session_stop(void) {}
extern "C" int d3_host_session_heartbeat(void) { return 0; }

extern "C" int d3_host_session_join(const char *, const char *, struct D3HostJoin * ptJoin)
{
    if (ptJoin)
    {
        memset(ptJoin, 0, sizeof(*ptJoin));
        snprintf(ptJoin->szError, sizeof ptJoin->szError, "this build does not send host sessions");
    }
    return 0;
}

extern "C" int d3_host_session_configured(void) { return 0; }
extern "C" int d3_host_session_active(void) { return 0; }
extern "C" void d3_host_session_poll(void) {}

#else

namespace {

void Log(const char * szFormat, ...)
{
    va_list args;
    va_start(args, szFormat);
    fputs("host: ", stderr);
    vfprintf(stderr, szFormat, args);
    fputc('\n', stderr);
    va_end(args);
}

std::string JsonEscape(const char * szText)
{
    std::string sOut;
    for (const unsigned char * p = reinterpret_cast<const unsigned char *>(szText ? szText : ""); *p; p++)
    {
        switch (*p)
        {
        case '"': sOut += "\\\""; break;
        case '\\': sOut += "\\\\"; break;
        case '\b': sOut += "\\b"; break;
        case '\f': sOut += "\\f"; break;
        case '\n': sOut += "\\n"; break;
        case '\r': sOut += "\\r"; break;
        case '\t': sOut += "\\t"; break;
        default:
            if (*p < 0x20)
            {
                char szHex[8];
                snprintf(szHex, sizeof szHex, "\\u%04x", static_cast<unsigned>(*p));
                sOut += szHex;
            }
            else
            {
                sOut += static_cast<char>(*p);
            }
            break;
        }
    }
    return sOut;
}

bool JsonFind(const std::string & sJson, const char * szKey, size_t * pAt)
{
    const std::string sNeedle = std::string("\"") + szKey + "\"";
    size_t nAt = sJson.find(sNeedle);
    if (nAt == std::string::npos)
    {
        return false;
    }
    nAt += sNeedle.size();
    while (nAt < sJson.size() && (sJson[nAt] == ' ' || sJson[nAt] == '\t' || sJson[nAt] == '\r' || sJson[nAt] == '\n'))
    {
        nAt++;
    }
    if (nAt >= sJson.size() || sJson[nAt] != ':')
    {
        return false;
    }
    nAt++;
    while (nAt < sJson.size() && (sJson[nAt] == ' ' || sJson[nAt] == '\t' || sJson[nAt] == '\r' || sJson[nAt] == '\n'))
    {
        nAt++;
    }
    *pAt = nAt;
    return true;
}

bool JsonString(const std::string & sJson, const char * szKey, std::string * pOut)
{
    size_t nAt = 0;
    if (!JsonFind(sJson, szKey, &nAt) || nAt >= sJson.size() || sJson[nAt] != '"')
    {
        return false;
    }
    nAt++;
    std::string sOut;
    while (nAt < sJson.size())
    {
        const char ch = sJson[nAt++];
        if (ch == '"')
        {
            *pOut = sOut;
            return true;
        }
        if (ch != '\\')
        {
            sOut += ch;
            continue;
        }
        if (nAt >= sJson.size())
        {
            return false;
        }
        const char e = sJson[nAt++];
        switch (e)
        {
        case '"': sOut += '"'; break;
        case '\\': sOut += '\\'; break;
        case '/': sOut += '/'; break;
        case 'b': sOut += '\b'; break;
        case 'f': sOut += '\f'; break;
        case 'n': sOut += '\n'; break;
        case 'r': sOut += '\r'; break;
        case 't': sOut += '\t'; break;
        case 'u':
        {
            if (nAt + 4 > sJson.size())
            {
                return false;
            }
            unsigned cp = 0;
            for (int i = 0; i < 4; i++)
            {
                const char h = sJson[nAt++];
                cp <<= 4;
                if (h >= '0' && h <= '9')
                {
                    cp |= static_cast<unsigned>(h - '0');
                }
                else if (h >= 'a' && h <= 'f')
                {
                    cp |= static_cast<unsigned>(h - 'a' + 10);
                }
                else if (h >= 'A' && h <= 'F')
                {
                    cp |= static_cast<unsigned>(h - 'A' + 10);
                }
                else
                {
                    return false;
                }
            }
            if (cp >= 0xD800 && cp <= 0xDBFF && nAt + 6 <= sJson.size() && sJson[nAt] == '\\' && sJson[nAt + 1] == 'u')
            {
                nAt += 2;
                unsigned lo = 0;
                for (int i = 0; i < 4; i++)
                {
                    const char h = sJson[nAt++];
                    lo <<= 4;
                    if (h >= '0' && h <= '9')
                    {
                        lo |= static_cast<unsigned>(h - '0');
                    }
                    else if (h >= 'a' && h <= 'f')
                    {
                        lo |= static_cast<unsigned>(h - 'a' + 10);
                    }
                    else if (h >= 'A' && h <= 'F')
                    {
                        lo |= static_cast<unsigned>(h - 'A' + 10);
                    }
                    else
                    {
                        return false;
                    }
                }
                if (lo >= 0xDC00 && lo <= 0xDFFF)
                {
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                }
            }
            if (cp < 0x80)
            {
                sOut += static_cast<char>(cp);
            }
            else if (cp < 0x800)
            {
                sOut += static_cast<char>(0xC0 | (cp >> 6));
                sOut += static_cast<char>(0x80 | (cp & 0x3F));
            }
            else if (cp < 0x10000)
            {
                sOut += static_cast<char>(0xE0 | (cp >> 12));
                sOut += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                sOut += static_cast<char>(0x80 | (cp & 0x3F));
            }
            else
            {
                sOut += static_cast<char>(0xF0 | (cp >> 18));
                sOut += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
                sOut += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                sOut += static_cast<char>(0x80 | (cp & 0x3F));
            }
            break;
        }
        default: sOut += e; break;
        }
    }
    return false;
}

bool JsonNumber(const std::string & sJson, const char * szKey, long long * pOut)
{
    size_t nAt = 0;
    if (!JsonFind(sJson, szKey, &nAt) || nAt >= sJson.size())
    {
        return false;
    }
    const char * p = sJson.c_str() + nAt;
    char * pEnd = nullptr;
    const long long nValue = strtoll(p, &pEnd, 10);
    if (pEnd == p)
    {
        return false;
    }
    *pOut = nValue;
    return true;
}

bool JsonBool(const std::string & sJson, const char * szKey, bool * pOut)
{
    size_t nAt = 0;
    if (!JsonFind(sJson, szKey, &nAt))
    {
        return false;
    }
    if (sJson.compare(nAt, 4, "true") == 0)
    {
        *pOut = true;
        return true;
    }
    if (sJson.compare(nAt, 5, "false") == 0)
    {
        *pOut = false;
        return true;
    }
    return false;
}

bool JsonOk(const std::string & sJson)
{
    bool bOk = false;
    return JsonBool(sJson, "ok", &bOk) && bOk;
}

bool ReadDiscordUser(char * szOut, size_t cbOut)
{
    if (!szOut || cbOut < 2)
    {
        return false;
    }
    szOut[0] = 0;
    return d3_discord_user_id(szOut, cbOut) > 0;
}

bool InvitesOn()
{
    const char * szValue = d3_mod_str("host_invites");
    if (!szValue || !*szValue)
    {
        return true;
    }
    return d3_mod_on("host_invites") != 0;
}

bool PasscodeOn()
{
    const char * szValue = d3_mod_str("host_passcode");
    if (!szValue || !*szValue)
    {
        return false;
    }
    return d3_mod_on("host_passcode") != 0;
}

bool Configured()
{
    const char * szHostUrl = d3_mod_str("host_url");
    const char * szHostKey = d3_mod_str("host_key");
    return szHostUrl && *szHostUrl && szHostKey && *szHostKey;
}

std::string OwnerTag(const char * szUser)
{
    const std::string sInput = std::string("d3rpc-owner-v1:") + (szUser ? szUser : "");
    d3_sheet_host::Sha256 hash;
    hash.Init();
    hash.Update(sInput.data(), sInput.size());
    unsigned char digest[32];
    hash.Final(digest);
    return d3_sheet_host::Hex32(digest);
}

int PostHost(const char * szRoute, const std::string & sBody, std::string & sResponse, char * szWhy, size_t cbWhy, bool bSign)
{
    const char * szHostUrl = d3_mod_str("host_url");
    const char * szHostKey = d3_mod_str("host_key");
    if (!szHostUrl || !*szHostUrl)
    {
        snprintf(szWhy, cbWhy, "host_url is not set");
        return 0;
    }
    if (bSign && (!szHostKey || !*szHostKey))
    {
        snprintf(szWhy, cbWhy, "host_key is not set");
        return 0;
    }
    std::string sBase = szHostUrl;
    while (!sBase.empty() && sBase[sBase.size() - 1] == '/')
    {
        sBase.erase(sBase.size() - 1);
    }
    const std::string sUrl = sBase + szRoute;
    d3_sheet_host::ParsedUrl tUrl;
    if (!d3_sheet_host::ParseUrlNamed(sUrl.c_str(), tUrl, "host_url", szWhy, cbWhy))
    {
        return 0;
    }
    if (bSign && !d3_sheet_host::KeyOkNamed(szHostKey, "host_key", szWhy, cbWhy))
    {
        return 0;
    }
    std::string sHeaders = "Content-Type: application/json\r\n";
    if (bSign)
    {
        const long long nTime = d3_sheet_host::SheetTimeNow();
        const std::string sSignature = d3_sheet_host::SheetSignature(szHostKey, nTime, sBody.data(), sBody.size());
        char szTime[32];
        snprintf(szTime, sizeof szTime, "%lld", nTime);
        sHeaders += "X-Host-Key: ";
        sHeaders += szHostKey;
        sHeaders += "\r\nX-Host-Time: ";
        sHeaders += szTime;
        sHeaders += "\r\nX-Host-Signature: ";
        sHeaders += sSignature;
        sHeaders += "\r\n";
    }
    return d3_sheet_host::HttpPostRaw(tUrl, sHeaders, sBody.data(), sBody.size(), &sResponse, szWhy, cbWhy);
}

std::mutex g_lifecycle;
std::mutex g_lock;
std::condition_variable g_wake;
std::thread g_thread;
bool g_active = false;
bool g_stop = false;
bool g_toldHeartbeatFail = false;
std::string g_session;
std::string g_owner;

void StartHeartbeatThread()
{
    std::lock_guard<std::mutex> lock(g_lock);
    g_stop = false;
    g_thread = std::thread([] {
        std::unique_lock<std::mutex> lock(g_lock);
        for (;;)
        {
            if (g_wake.wait_for(lock, std::chrono::seconds(D3_HOST_SESSION_HEARTBEAT_SECONDS), [] { return g_stop; }))
            {
                break;
            }
            lock.unlock();
            d3_host_session_heartbeat();
            lock.lock();
            if (g_stop)
            {
                break;
            }
        }
    });
}

// Caller holds g_lifecycle, so start and stop never race on g_thread.
void StopSession()
{
    std::string sSession, sOwner;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_stop = true;
        sSession = g_session;
        sOwner = g_owner;
    }
    g_wake.notify_all();
    if (g_thread.joinable())
    {
        g_thread.join();
    }
    if (!sSession.empty())
    {
        const std::string sBody = "{\"session\":\"" + JsonEscape(sSession.c_str()) + "\",\"owner\":\"" + sOwner + "\"}";
        std::string sResponse;
        char szWhy[160] = "";
        const int nStatus = PostHost("/host/stop", sBody, sResponse, szWhy, sizeof szWhy, true);
        if (nStatus == 200 && JsonOk(sResponse))
        {
            Log("stopped the host session");
        }
        else
        {
            Log("stop notice failed (HTTP %d)", nStatus);
        }
    }
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_active = false;
        g_session.clear();
        g_owner.clear();
    }
}

}

extern "C" int d3_host_session_configured(void)
{
    return Configured() ? 1 : 0;
}

extern "C" int d3_host_session_start(const struct D3HostSessionStart * ptStart, struct D3HostSessionInfo * ptInfo)
{
    if (ptInfo)
    {
        memset(ptInfo, 0, sizeof(*ptInfo));
    }
    if (!ptStart || !ptInfo)
    {
        return 0;
    }
    std::lock_guard<std::mutex> lifecycle(g_lifecycle);
    StopSession();
    char szUser[24] = "";
    if (!ReadDiscordUser(szUser, sizeof szUser))
    {
        snprintf(ptInfo->szError, sizeof ptInfo->szError, "Discord is not running; start Discord and try again");
        Log("cannot register: Discord is not running");
        return 0;
    }
    const std::string sOwner = OwnerTag(szUser);
    const bool bInvites = InvitesOn();
    std::string sBody = "{";
    sBody += "\"owner\":\"" + sOwner + "\"";
    sBody += ",\"name\":\"" + JsonEscape(ptStart->szName) + "\"";
    sBody += ",\"address\":\"" + JsonEscape(ptStart->szAddress) + "\"";
    sBody += ",\"port\":" + std::to_string(ptStart->nPort);
    sBody += ",\"key\":\"" + JsonEscape(ptStart->szKey) + "\"";
    sBody += ",\"fingerprint\":\"" + JsonEscape(ptStart->szFingerprint) + "\"";
    sBody += std::string(",\"invites\":") + (bInvites ? "true" : "false");
    if (bInvites && PasscodeOn() && ptStart->szPasscode && *ptStart->szPasscode)
    {
        sBody += ",\"passcode\":\"" + JsonEscape(ptStart->szPasscode) + "\"";
    }
    sBody += "}";
    std::string sResponse;
    char szWhy[160] = "";
    const int nStatus = PostHost("/host/start", sBody, sResponse, szWhy, sizeof szWhy, true);
    if (nStatus != 200 || !JsonOk(sResponse))
    {
        std::string sBotWhy;
        JsonString(sResponse, "why", &sBotWhy);
        if (nStatus)
        {
            snprintf(ptInfo->szError, sizeof ptInfo->szError, "the bot refused the host session (HTTP %d)%s%s", nStatus,
                     sBotWhy.empty() ? "" : ": ", sBotWhy.c_str());
        }
        else
        {
            snprintf(ptInfo->szError, sizeof ptInfo->szError, "cannot reach the bot: %.120s", szWhy[0] ? szWhy : "no answer");
        }
        Log("%s", ptInfo->szError);
        return 0;
    }
    std::string sSession, sCode;
    long long nExpires = 0;
    if (!JsonString(sResponse, "session", &sSession) || !JsonString(sResponse, "code", &sCode))
    {
        snprintf(ptInfo->szError, sizeof ptInfo->szError, "the bot's answer has no session or code");
        Log("%s", ptInfo->szError);
        return 0;
    }
    JsonNumber(sResponse, "code_expires", &nExpires);
    snprintf(ptInfo->szSession, sizeof ptInfo->szSession, "%s", sSession.c_str());
    snprintf(ptInfo->szCode, sizeof ptInfo->szCode, "%s", sCode.c_str());
    ptInfo->nCodeExpires = nExpires;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_active = true;
        g_session = sSession;
        g_owner = sOwner;
        g_toldHeartbeatFail = false;
    }
    StartHeartbeatThread();
    Log("registered with the bot");
    return 1;
}

extern "C" void d3_host_session_stop(void)
{
    std::lock_guard<std::mutex> lifecycle(g_lifecycle);
    StopSession();
}

extern "C" int d3_host_session_heartbeat(void)
{
    std::string sSession, sOwner;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (!g_active || g_session.empty())
        {
            return 0;
        }
        sSession = g_session;
        sOwner = g_owner;
    }
    const std::string sBody = "{\"session\":\"" + JsonEscape(sSession.c_str()) + "\",\"owner\":\"" + sOwner + "\"}";
    std::string sResponse;
    char szWhy[160] = "";
    const int nStatus = PostHost("/host/heartbeat", sBody, sResponse, szWhy, sizeof szWhy, true);
    if (nStatus == 200 && JsonOk(sResponse))
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_toldHeartbeatFail = false;
        return 1;
    }
    std::lock_guard<std::mutex> lock(g_lock);
    if (nStatus == 401 || nStatus == 403 || nStatus == 404 || nStatus == 410)
    {
        if (g_session == sSession)
        {
            g_active = false;
            g_stop = true;
            g_session.clear();
            g_owner.clear();
        }
    }
    if (!g_toldHeartbeatFail)
    {
        g_toldHeartbeatFail = true;
        if (nStatus)
        {
            Log("heartbeat failed (HTTP %d)", nStatus);
        }
        else
        {
            Log("heartbeat failed: %s", szWhy[0] ? szWhy : "no answer");
        }
    }
    return 0;
}

extern "C" int d3_host_session_join(const char * szCode, const char * szUser, struct D3HostJoin * ptJoin)
{
    if (ptJoin)
    {
        memset(ptJoin, 0, sizeof(*ptJoin));
    }
    if (!ptJoin)
    {
        return 0;
    }
    if (!szCode || !*szCode)
    {
        snprintf(ptJoin->szError, sizeof ptJoin->szError, "type a join code");
        return 0;
    }
    char szUserNow[24] = "";
    if (szUser && *szUser)
    {
        snprintf(szUserNow, sizeof szUserNow, "%s", szUser);
    }
    else if (!ReadDiscordUser(szUserNow, sizeof szUserNow))
    {
        snprintf(ptJoin->szError, sizeof ptJoin->szError, "Discord is not running; start Discord and try again");
        Log("cannot join: Discord is not running");
        return 0;
    }
    const std::string sBody = "{\"code\":\"" + JsonEscape(szCode) + "\",\"owner\":\"" + OwnerTag(szUserNow) + "\"}";
    std::string sResponse;
    char szWhy[160] = "";
    const int nStatus = PostHost("/host/join", sBody, sResponse, szWhy, sizeof szWhy, false);
    if (nStatus == 200 && JsonOk(sResponse))
    {
        std::string sName, sAddress, sKey, sFingerprint, sPasscode;
        long long nPort = 0;
        if (!JsonString(sResponse, "address", &sAddress) || !JsonString(sResponse, "key", &sKey) ||
            !JsonString(sResponse, "fingerprint", &sFingerprint) ||
            !JsonNumber(sResponse, "port", &nPort) || nPort <= 0 || nPort > 65535)
        {
            snprintf(ptJoin->szError, sizeof ptJoin->szError, "the bot's answer is missing the server address, key or fingerprint");
            Log("join failed: %s", ptJoin->szError);
            return 0;
        }
        JsonString(sResponse, "name", &sName);
        JsonString(sResponse, "passcode", &sPasscode);
        auto has_control = [](const std::string & s)
        {
            for (unsigned char c : s)
            {
                if (c < 0x20 || c == 0x7f)
                {
                    return true;
                }
            }
            return false;
        };
        if (sAddress.empty() || sKey.empty() || sFingerprint.empty() ||
            sAddress.size() >= sizeof ptJoin->szAddress || sKey.size() >= sizeof ptJoin->szKey ||
            sFingerprint.size() >= sizeof ptJoin->szFingerprint || sPasscode.size() >= sizeof ptJoin->szPasscode ||
            has_control(sName) || has_control(sAddress) || has_control(sKey) ||
            has_control(sFingerprint) || has_control(sPasscode) ||
            sKey.find(' ') != std::string::npos || sKey.find('#') != std::string::npos ||
            sAddress.find('#') != std::string::npos)
        {
            snprintf(ptJoin->szError, sizeof ptJoin->szError, "the bot's answer has bad server details");
            Log("join failed: %s", ptJoin->szError);
            return 0;
        }
        snprintf(ptJoin->szName, sizeof ptJoin->szName, "%.63s", sName.c_str());
        snprintf(ptJoin->szAddress, sizeof ptJoin->szAddress, "%s", sAddress.c_str());
        ptJoin->nPort = static_cast<int>(nPort);
        snprintf(ptJoin->szKey, sizeof ptJoin->szKey, "%s", sKey.c_str());
        snprintf(ptJoin->szFingerprint, sizeof ptJoin->szFingerprint, "%s", sFingerprint.c_str());
        snprintf(ptJoin->szPasscode, sizeof ptJoin->szPasscode, "%s", sPasscode.c_str());
        Log("got server details for '%s'", sName.empty() ? sAddress.c_str() : sName.c_str());
        return 1;
    }
    std::string sBotWhy;
    JsonString(sResponse, "why", &sBotWhy);
    const char * szReason = "";
    if (nStatus == 403 && sBotWhy == "invites")
    {
        szReason = "the host has invites off";
    }
    else if (nStatus == 403 && sBotWhy == "owner")
    {
        szReason = "this code belongs to another user";
    }
    else if (nStatus == 403)
    {
        szReason = "wrong key or owner";
    }
    else if (nStatus == 404)
    {
        szReason = "unknown code";
    }
    else if (nStatus == 410)
    {
        szReason = "expired or used code";
    }
    else if (nStatus == 429)
    {
        szReason = "too many tries; wait a minute";
    }
    if (nStatus == 403 && (sBotWhy == "invites" || sBotWhy == "owner"))
    {
        snprintf(ptJoin->szError, sizeof ptJoin->szError, "%s", szReason);
    }
    else if (nStatus)
    {
        snprintf(ptJoin->szError, sizeof ptJoin->szError, "%s%s%s", szReason[0] ? szReason : "the bot refused the code",
                 sBotWhy.empty() ? "" : ": ", sBotWhy.c_str());
    }
    else
    {
        snprintf(ptJoin->szError, sizeof ptJoin->szError, "cannot reach the bot: %.120s", szWhy[0] ? szWhy : "no answer");
    }
    Log("join failed: %s", ptJoin->szError);
    return 0;
}

extern "C" int d3_host_session_active(void)
{
    std::lock_guard<std::mutex> lock(g_lock);
    return g_active ? 1 : 0;
}

extern "C" void d3_host_session_poll(void)
{
}

#endif
