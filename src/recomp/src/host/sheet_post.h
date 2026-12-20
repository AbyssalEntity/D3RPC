#ifndef D3_SHEET_POST_H
#define D3_SHEET_POST_H

#include "sheet_json.h"
#include "../compat/d3_mod_settings.h"
#include "d3rpc_settings.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern "C" size_t d3_discord_user_id(char * szOut, size_t cbOut);

#if defined(D3_NO_DISCORD) || defined(__ANDROID__) || defined(D3_IOS) || \
    defined(D3_HEADLESS_HOST) || defined(D3_DEDICATED_PROBE) || \
    (!defined(_WIN32) && !defined(__linux__))
#define D3_SHEET_NO_SEND 1
#endif

#ifndef D3_SHEET_POST_NO_API
bool d3_sheet_enabled()
{
    const char * szEnabled = d3_mod_str("sheet_enabled");
    const char * szUrl = d3_mod_str("sheet_url");
    const char * szKey = d3_mod_str("sheet_key");
    static bool s_toldOff = false;
    static bool s_toldDisabled = false;
    if (szEnabled && *szEnabled && d3_mod_text_on(szEnabled) == 0)
    {
        if (!s_toldDisabled)
        {
            fputs("sheet: sheet is off (sheet_enabled is 0 in mods.txt)\n", stderr);
            s_toldDisabled = true;
        }
        s_toldOff = false;
        return false;
    }
    s_toldDisabled = false;
    if (!szUrl || !*szUrl || !szKey || !*szKey)
    {
        if (!s_toldOff)
        {
            fputs("sheet: sheet is off (needs sheet_url and sheet_key in mods.txt)\n", stderr);
            s_toldOff = true;
        }
        return false;
    }
    s_toldOff = false;
    return true;
}
#endif

#ifdef D3_SHEET_NO_SEND

namespace d3_sheet_host
{
inline void RememberUser(const char *) {}
}

#ifndef D3_SHEET_POST_NO_API
extern "C" size_t d3_discord_user_id(char * szOut, size_t cbOut)
{
    if (szOut && cbOut)
    {
        szOut[0] = 0;
    }
    return 0;
}

extern "C" void d3_sheet(const char * szJson)
{
    (void)szJson;
}
#endif

#else

#include <chrono>
#include <condition_variable>
#include <mutex>
#include <string>
#include <thread>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <winhttp.h>
#ifndef WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY
#define WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY 3
#endif
#else
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/types.h>
#include <unistd.h>
#endif

namespace d3_sheet_host
{

struct ParsedUrl
{
    bool bHttps;
    char szHost[256];
    int nPort;
    char szPath[1024];
};

inline bool BadByte(char ch)
{
    return static_cast<unsigned char>(ch) <= 0x20 || static_cast<unsigned char>(ch) == 0x7F;
}

inline bool ParseUrlNamed(const char * szUrl, ParsedUrl & tUrl, const char * szName, char * szWhy, size_t cbWhy)
{
    if (!szUrl || !*szUrl)
    {
        snprintf(szWhy, cbWhy, "%s is not set", szName);
        return false;
    }
    const char * p = szUrl;
    if (strncmp(p, "https://", 8) == 0)
    {
        tUrl.bHttps = true;
        tUrl.nPort = 443;
        p += 8;
    }
    else if (strncmp(p, "http://", 7) == 0)
    {
        tUrl.bHttps = false;
        tUrl.nPort = 80;
        p += 7;
    }
    else
    {
        snprintf(szWhy, cbWhy, "%s must start with https:// or http://", szName);
        return false;
    }
    for (const char * q = szUrl; *q; q++)
    {
        if (BadByte(*q))
        {
            snprintf(szWhy, cbWhy, "%s has a space or control character", szName);
            return false;
        }
    }
    const char * szSlash = strchr(p, '/');
    const char * szEnd = szSlash ? szSlash : p + strlen(p);
    if (szEnd == p)
    {
        snprintf(szWhy, cbWhy, "%s has no host", szName);
        return false;
    }
    const size_t cbAuth = static_cast<size_t>(szEnd - p);
    if (memchr(p, '@', cbAuth) || memchr(p, '[', cbAuth) || memchr(p, ']', cbAuth) ||
        memchr(p, '?', cbAuth) || memchr(p, '#', cbAuth))
    {
        snprintf(szWhy, cbWhy, "%s has a user name or a host this code does not take", szName);
        return false;
    }
    const char * szColon = static_cast<const char *>(memchr(p, ':', cbAuth));
    const char * szHostEnd = szColon ? szColon : szEnd;
    const size_t cbHost = static_cast<size_t>(szHostEnd - p);
    if (cbHost == 0 || cbHost >= sizeof tUrl.szHost)
    {
        snprintf(szWhy, cbWhy, "%s has a bad host", szName);
        return false;
    }
    memcpy(tUrl.szHost, p, cbHost);
    tUrl.szHost[cbHost] = 0;
    if (szColon)
    {
        if (memchr(szColon + 1, ':', static_cast<size_t>(szEnd - szColon - 1)))
        {
            snprintf(szWhy, cbWhy, "%s has a bad port", szName);
            return false;
        }
        int nPort = 0;
        for (const char * q = szColon + 1; q < szEnd; q++)
        {
            if (*q < '0' || *q > '9')
            {
                snprintf(szWhy, cbWhy, "%s has a bad port", szName);
                return false;
            }
            nPort = nPort * 10 + (*q - '0');
            if (nPort > 65535)
            {
                snprintf(szWhy, cbWhy, "%s has a bad port", szName);
                return false;
            }
        }
        if (nPort < 1)
        {
            snprintf(szWhy, cbWhy, "%s has a bad port", szName);
            return false;
        }
        tUrl.nPort = nPort;
    }
    if (!tUrl.bHttps && strcmp(tUrl.szHost, "localhost") != 0 && strcmp(tUrl.szHost, "127.0.0.1") != 0)
    {
        snprintf(szWhy, cbWhy, "%s must use https:// (http:// only for localhost)", szName);
        return false;
    }
    if (!szSlash)
    {
        snprintf(tUrl.szPath, sizeof tUrl.szPath, "/");
        return true;
    }
    if (strchr(szSlash, '?') || strchr(szSlash, '#'))
    {
        snprintf(szWhy, cbWhy, "%s must not have a query or a fragment", szName);
        return false;
    }
    if (strlen(szSlash) >= sizeof tUrl.szPath)
    {
        snprintf(szWhy, cbWhy, "%s has a long path", szName);
        return false;
    }
    snprintf(tUrl.szPath, sizeof tUrl.szPath, "%s", szSlash);
    return true;
}

inline bool ParseUrl(const char * szUrl, ParsedUrl & tUrl, char * szWhy, size_t cbWhy)
{
    return ParseUrlNamed(szUrl, tUrl, "sheet_url", szWhy, cbWhy);
}

inline bool KeyOkNamed(const char * szKey, const char * szName, char * szWhy, size_t cbWhy)
{
    if (!szKey || !*szKey)
    {
        snprintf(szWhy, cbWhy, "%s is not set", szName);
        return false;
    }
    size_t cbKey = 0;
    for (const char * p = szKey; *p; p++, cbKey++)
    {
        if (static_cast<unsigned char>(*p) < 0x20 || static_cast<unsigned char>(*p) == 0x7F)
        {
            snprintf(szWhy, cbWhy, "%s has a control character", szName);
            return false;
        }
    }
    if (cbKey > 512)
    {
        snprintf(szWhy, cbWhy, "%s is longer than 512 bytes", szName);
        return false;
    }
    return true;
}

inline bool KeyOk(const char * szKey, char * szWhy, size_t cbWhy)
{
    return KeyOkNamed(szKey, "sheet_key", szWhy, cbWhy);
}

inline uint32_t ShaRor(uint32_t x, unsigned n)
{
    return (x >> n) | (x << (32 - n));
}

struct Sha256
{
    uint32_t h[8];
    uint64_t bits;
    unsigned char buf[64];
    size_t len;

    void Init()
    {
        h[0] = 0x6a09e667u; h[1] = 0xbb67ae85u; h[2] = 0x3c6ef372u; h[3] = 0xa54ff53au;
        h[4] = 0x510e527fu; h[5] = 0x9b05688cu; h[6] = 0x1f83d9abu; h[7] = 0x5be0cd19u;
        bits = 0;
        len = 0;
    }

    void Block(const unsigned char * p)
    {
        static const uint32_t k[64] = {
            0x428a2f98u, 0x71374491u, 0xb5c0fbcfu, 0xe9b5dba5u, 0x3956c25bu, 0x59f111f1u,
            0x923f82a4u, 0xab1c5ed5u, 0xd807aa98u, 0x12835b01u, 0x243185beu, 0x550c7dc3u,
            0x72be5d74u, 0x80deb1feu, 0x9bdc06a7u, 0xc19bf174u, 0xe49b69c1u, 0xefbe4786u,
            0x0fc19dc6u, 0x240ca1ccu, 0x2de92c6fu, 0x4a7484aau, 0x5cb0a9dcu, 0x76f988dau,
            0x983e5152u, 0xa831c66du, 0xb00327c8u, 0xbf597fc7u, 0xc6e00bf3u, 0xd5a79147u,
            0x06ca6351u, 0x14292967u, 0x27b70a85u, 0x2e1b2138u, 0x4d2c6dfcu, 0x53380d13u,
            0x650a7354u, 0x766a0abbu, 0x81c2c92eu, 0x92722c85u, 0xa2bfe8a1u, 0xa81a664bu,
            0xc24b8b70u, 0xc76c51a3u, 0xd192e819u, 0xd6990624u, 0xf40e3585u, 0x106aa070u,
            0x19a4c116u, 0x1e376c08u, 0x2748774cu, 0x34b0bcb5u, 0x391c0cb3u, 0x4ed8aa4au,
            0x5b9cca4fu, 0x682e6ff3u, 0x748f82eeu, 0x78a5636fu, 0x84c87814u, 0x8cc70208u,
            0x90befffau, 0xa4506cebu, 0xbef9a3f7u, 0xc67178f2u,
        };
        uint32_t w[64];
        for (int i = 0; i < 16; i++)
        {
            w[i] = (static_cast<uint32_t>(p[i * 4]) << 24) |
                   (static_cast<uint32_t>(p[i * 4 + 1]) << 16) |
                   (static_cast<uint32_t>(p[i * 4 + 2]) << 8) |
                   static_cast<uint32_t>(p[i * 4 + 3]);
        }
        for (int i = 16; i < 64; i++)
        {
            const uint32_t s0 = ShaRor(w[i - 15], 7) ^ ShaRor(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const uint32_t s1 = ShaRor(w[i - 2], 17) ^ ShaRor(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        uint32_t a = h[0], b = h[1], c = h[2], d = h[3];
        uint32_t e = h[4], f = h[5], g = h[6], hh = h[7];
        for (int i = 0; i < 64; i++)
        {
            const uint32_t s1 = ShaRor(e, 6) ^ ShaRor(e, 11) ^ ShaRor(e, 25);
            const uint32_t ch = (e & f) ^ ((~e) & g);
            const uint32_t t1 = hh + s1 + ch + k[i] + w[i];
            const uint32_t s0 = ShaRor(a, 2) ^ ShaRor(a, 13) ^ ShaRor(a, 22);
            const uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
            const uint32_t t2 = s0 + maj;
            hh = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += d;
        h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }

    void Update(const void * data, size_t n)
    {
        const unsigned char * p = static_cast<const unsigned char *>(data);
        bits += static_cast<uint64_t>(n) * 8;
        while (n)
        {
            size_t take = 64 - len;
            if (take > n)
            {
                take = n;
            }
            memcpy(buf + len, p, take);
            len += take;
            p += take;
            n -= take;
            if (len == 64)
            {
                Block(buf);
                len = 0;
            }
        }
    }

    void Final(unsigned char out[32])
    {
        const uint64_t saved = bits;
        unsigned char pad[64];
        memset(pad, 0, sizeof pad);
        pad[0] = 0x80;
        Update(pad, len < 56 ? 56 - len : 120 - len);
        unsigned char tail[8];
        for (int i = 0; i < 8; i++)
        {
            tail[7 - i] = static_cast<unsigned char>(saved >> (8 * i));
        }
        Update(tail, 8);
        for (int i = 0; i < 8; i++)
        {
            out[i * 4] = static_cast<unsigned char>(h[i] >> 24);
            out[i * 4 + 1] = static_cast<unsigned char>(h[i] >> 16);
            out[i * 4 + 2] = static_cast<unsigned char>(h[i] >> 8);
            out[i * 4 + 3] = static_cast<unsigned char>(h[i]);
        }
    }
};

inline std::string Hex32(const unsigned char * p)
{
    static const char * const hex = "0123456789abcdef";
    std::string s(64, '0');
    for (int i = 0; i < 32; i++)
    {
        s[static_cast<size_t>(i * 2)] = hex[p[i] >> 4];
        s[static_cast<size_t>(i * 2 + 1)] = hex[p[i] & 15];
    }
    return s;
}

inline long long SheetTimeNow()
{
    return static_cast<long long>(std::chrono::duration_cast<std::chrono::seconds>(
        std::chrono::system_clock::now().time_since_epoch()).count());
}

inline std::string SheetSignature(const char * szKey, long long nTime, const char * szBody, size_t cbBody)
{
    unsigned char keyBlock[64];
    memset(keyBlock, 0, sizeof keyBlock);
    const size_t cbKey = strlen(szKey);
    if (cbKey > sizeof keyBlock)
    {
        Sha256 hash;
        hash.Init();
        hash.Update(szKey, cbKey);
        hash.Final(keyBlock);
    }
    else
    {
        memcpy(keyBlock, szKey, cbKey);
    }
    unsigned char innerKey[64];
    unsigned char outerKey[64];
    for (size_t i = 0; i < sizeof keyBlock; i++)
    {
        innerKey[i] = static_cast<unsigned char>(keyBlock[i] ^ 0x36);
        outerKey[i] = static_cast<unsigned char>(keyBlock[i] ^ 0x5c);
    }
    char szTime[32];
    snprintf(szTime, sizeof szTime, "%lld", nTime);
    Sha256 inner;
    inner.Init();
    inner.Update(innerKey, sizeof innerKey);
    inner.Update(szTime, strlen(szTime));
    inner.Update("\n", 1);
    if (cbBody)
    {
        inner.Update(szBody, cbBody);
    }
    unsigned char innerDigest[32];
    inner.Final(innerDigest);
    Sha256 outer;
    outer.Init();
    outer.Update(outerKey, sizeof outerKey);
    outer.Update(innerDigest, sizeof innerDigest);
    unsigned char digest[32];
    outer.Final(digest);
    return Hex32(digest);
}

inline std::string BuildHeaders(const ParsedUrl & tUrl, const char * szKey, const char * szBody, size_t cbBody)
{
    (void)tUrl;
    const long long nTime = SheetTimeNow();
    const std::string sSignature = SheetSignature(szKey, nTime, szBody, cbBody);
    char szTime[32];
    snprintf(szTime, sizeof szTime, "%lld", nTime);
    std::string sHeaders;
    sHeaders += "Content-Type: application/json\r\nX-Sheet-Key: ";
    sHeaders += szKey;
    sHeaders += "\r\nX-Sheet-Time: ";
    sHeaders += szTime;
    sHeaders += "\r\nX-Sheet-Signature: ";
    sHeaders += sSignature;
    sHeaders += "\r\n";
    return sHeaders;
}

inline std::string BuildRawRequest(const ParsedUrl & tUrl, const std::string & sHeaders, const char * szBody, size_t cbBody)
{
    char szHost[300];
    if ((tUrl.bHttps && tUrl.nPort == 443) || (!tUrl.bHttps && tUrl.nPort == 80))
    {
        snprintf(szHost, sizeof szHost, "%s", tUrl.szHost);
    }
    else
    {
        snprintf(szHost, sizeof szHost, "%s:%d", tUrl.szHost, tUrl.nPort);
    }
    char szNumber[32];
    snprintf(szNumber, sizeof szNumber, "%llu", static_cast<unsigned long long>(cbBody));
    std::string sRequest;
    sRequest += "POST ";
    sRequest += tUrl.szPath;
    sRequest += " HTTP/1.1\r\nHost: ";
    sRequest += szHost;
    sRequest += "\r\nUser-Agent: D3RPC\r\nAccept: application/json\r\n";
    sRequest += sHeaders;
    if (sHeaders.empty() || sHeaders[sHeaders.size() - 1] != '\n')
    {
        sRequest += "\r\n";
    }
    sRequest += "Content-Length: ";
    sRequest += szNumber;
    sRequest += "\r\nConnection: close\r\n\r\n";
    if (cbBody)
    {
        sRequest.append(szBody, cbBody);
    }
    return sRequest;
}

inline std::string BuildRequest(const ParsedUrl & tUrl, const char * szKey, const char * szBody, size_t cbBody)
{
    return BuildRawRequest(tUrl, BuildHeaders(tUrl, szKey, szBody, cbBody), szBody, cbBody);
}

inline bool HasFirstLine(const char * p, size_t n)
{
    for (size_t i = 0; i + 1 < n; i++)
    {
        if (p[i] == '\r' && p[i + 1] == '\n')
        {
            return true;
        }
    }
    return false;
}

inline int StatusOf(const char * p, size_t n)
{
    if (n < 12 || strncmp(p, "HTTP/", 5) != 0)
    {
        return 0;
    }
    const char * szSpace = static_cast<const char *>(memchr(p, ' ', n));
    if (!szSpace || static_cast<size_t>(szSpace - p) + 4 > n)
    {
        return 0;
    }
    const char * q = szSpace + 1;
    if (q[0] < '1' || q[0] > '5' || q[1] < '0' || q[1] > '9' || q[2] < '0' || q[2] > '9')
    {
        return 0;
    }
    if (static_cast<size_t>(q - p) + 3 < n && q[3] != ' ' && q[3] != '\r' && q[3] != '\n')
    {
        return 0;
    }
    return (q[0] - '0') * 100 + (q[1] - '0') * 10 + (q[2] - '0');
}

inline bool HeaderNumber(const std::string & sHeaders, const char * szName, size_t * pOut)
{
    const std::string sNeedle = std::string("\r\n") + szName + ":";
    const size_t at = sHeaders.find(sNeedle);
    if (at == std::string::npos)
    {
        return false;
    }
    const char * p = sHeaders.c_str() + at + sNeedle.size();
    while (*p == ' ' || *p == '\t')
    {
        p++;
    }
    if (*p < '0' || *p > '9')
    {
        return false;
    }
    size_t n = 0;
    while (*p >= '0' && *p <= '9')
    {
        n = n * 10 + static_cast<size_t>(*p - '0');
        p++;
    }
    *pOut = n;
    return true;
}

inline std::string LowerText(std::string s)
{
    for (char & c : s)
    {
        if (c >= 'A' && c <= 'Z')
        {
            c = static_cast<char>(c - 'A' + 'a');
        }
    }
    return s;
}

inline int ParseHttpResponse(const std::string & sReply, std::string * pBody, char * szWhy, size_t cbWhy)
{
    if (pBody)
    {
        pBody->clear();
    }
    const int nStatus = StatusOf(sReply.data(), sReply.size());
    if (!nStatus)
    {
        if (szWhy && cbWhy)
        {
            snprintf(szWhy, cbWhy, "no HTTP answer");
        }
        return 0;
    }
    const size_t nHeadersEnd = sReply.find("\r\n\r\n");
    if (nHeadersEnd == std::string::npos)
    {
        return nStatus;
    }
    const std::string sHeaders = LowerText(sReply.substr(0, nHeadersEnd));
    const std::string sRest = sReply.substr(nHeadersEnd + 4);
    if (!pBody)
    {
        return nStatus;
    }
    if (sHeaders.find("transfer-encoding: chunked") != std::string::npos)
    {
        size_t nAt = 0;
        while (nAt < sRest.size())
        {
            const size_t nLine = sRest.find("\r\n", nAt);
            if (nLine == std::string::npos)
            {
                break;
            }
            const unsigned long nSize = strtoul(sRest.c_str() + nAt, nullptr, 16);
            nAt = nLine + 2;
            if (nSize == 0)
            {
                break;
            }
            if (nSize > sRest.size() - nAt)
            {
                break;
            }
            pBody->append(sRest, nAt, nSize);
            nAt += nSize;
            if (sRest.compare(nAt, 2, "\r\n") == 0)
            {
                nAt += 2;
            }
        }
        return nStatus;
    }
    size_t cbLength = 0;
    if (HeaderNumber(sHeaders, "content-length", &cbLength))
    {
        *pBody = sRest.substr(0, cbLength < sRest.size() ? cbLength : sRest.size());
    }
    else
    {
        *pBody = sRest;
    }
    return nStatus;
}

inline bool ResponseComplete(const std::string & sReply)
{
    const size_t nHeadersEnd = sReply.find("\r\n\r\n");
    if (nHeadersEnd == std::string::npos)
    {
        return false;
    }
    const std::string sHeaders = LowerText(sReply.substr(0, nHeadersEnd));
    const size_t cbRest = sReply.size() - (nHeadersEnd + 4);
    if (sHeaders.find("transfer-encoding: chunked") != std::string::npos)
    {
        return sReply.size() >= 5 && sReply.compare(sReply.size() - 5, 5, "0\r\n\r\n") == 0;
    }
    size_t cbLength = 0;
    if (HeaderNumber(sHeaders, "content-length", &cbLength))
    {
        return cbRest >= cbLength;
    }
    return false;
}

template <class ReadFn>
inline int ReadHttpResponse(ReadFn fnRead, std::string * pBody, char * szWhy, size_t cbWhy)
{
    std::string sReply;
    char szBuffer[4096];
    for (;;)
    {
        const int nGot = fnRead(szBuffer, sizeof szBuffer);
        if (nGot <= 0)
        {
            break;
        }
        sReply.append(szBuffer, static_cast<size_t>(nGot));
        if (sReply.size() > 65536 || ResponseComplete(sReply))
        {
            break;
        }
    }
    return ParseHttpResponse(sReply, pBody, szWhy, cbWhy);
}

#ifdef _WIN32

struct WinHttpApi
{
    HMODULE hDll;
    HINTERNET (WINAPI *Open)(LPCWSTR, DWORD, LPCWSTR, LPCWSTR, DWORD);
    HINTERNET (WINAPI *Connect)(HINTERNET, LPCWSTR, INTERNET_PORT, DWORD);
    HINTERNET (WINAPI *OpenRequest)(HINTERNET, LPCWSTR, LPCWSTR, LPCWSTR, LPCWSTR, LPCWSTR *, DWORD);
    BOOL (WINAPI *SetTimeouts)(HINTERNET, int, int, int, int);
    BOOL (WINAPI *SendRequest)(HINTERNET, LPCWSTR, DWORD, LPVOID, DWORD, DWORD, DWORD_PTR);
    BOOL (WINAPI *ReceiveResponse)(HINTERNET, LPVOID);
    BOOL (WINAPI *QueryHeaders)(HINTERNET, DWORD, LPCWSTR, LPVOID, LPDWORD, LPDWORD);
    BOOL (WINAPI *QueryDataAvailable)(HINTERNET, LPDWORD);
    BOOL (WINAPI *ReadData)(HINTERNET, LPVOID, DWORD, LPDWORD);
    BOOL (WINAPI *Close)(HINTERNET);
};

template <class T>
inline bool WinProc(HMODULE hDll, const char * szName, T & fn)
{
    FARPROC p = GetProcAddress(hDll, szName);
    if (!p)
    {
        return false;
    }
    memcpy(&fn, &p, sizeof fn);
    return true;
}

inline WinHttpApi * WinHttp()
{
    static WinHttpApi * s_api = [] {
        HMODULE hDll = GetModuleHandleW(L"winhttp.dll");
        if (!hDll)
        {
            hDll = LoadLibraryW(L"winhttp.dll");
        }
        if (!hDll)
        {
            return static_cast<WinHttpApi *>(NULL);
        }
        WinHttpApi * p = new WinHttpApi();
        memset(p, 0, sizeof *p);
        p->hDll = hDll;
        if (!WinProc(hDll, "WinHttpOpen", p->Open) ||
            !WinProc(hDll, "WinHttpConnect", p->Connect) ||
            !WinProc(hDll, "WinHttpOpenRequest", p->OpenRequest) ||
            !WinProc(hDll, "WinHttpSetTimeouts", p->SetTimeouts) ||
            !WinProc(hDll, "WinHttpSendRequest", p->SendRequest) ||
            !WinProc(hDll, "WinHttpReceiveResponse", p->ReceiveResponse) ||
            !WinProc(hDll, "WinHttpQueryHeaders", p->QueryHeaders) ||
            !WinProc(hDll, "WinHttpQueryDataAvailable", p->QueryDataAvailable) ||
            !WinProc(hDll, "WinHttpReadData", p->ReadData) ||
            !WinProc(hDll, "WinHttpCloseHandle", p->Close))
        {
            return static_cast<WinHttpApi *>(NULL);
        }
        return p;
    }();
    return s_api;
}

inline std::wstring Wide(const char * szText)
{
    if (!szText || !*szText)
    {
        return std::wstring();
    }
    const int n = MultiByteToWideChar(CP_UTF8, 0, szText, -1, NULL, 0);
    if (n <= 1)
    {
        return std::wstring();
    }
    std::wstring sOut(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, szText, -1, &sOut[0], n);
    sOut.resize(static_cast<size_t>(n) - 1);
    return sOut;
}

inline void WinFail(const char * szStep, DWORD nError, char * szWhy, size_t cbWhy)
{
    snprintf(szWhy, cbWhy, "%s failed (error %u)", szStep, static_cast<unsigned>(nError));
}

inline int HttpPostRaw(const ParsedUrl & tUrl, const std::string & sHeaders, const char * szBody, size_t cbBody,
                       std::string * pBody, char * szWhy, size_t cbWhy)
{
    if (pBody)
    {
        pBody->clear();
    }
    WinHttpApi * ptApi = WinHttp();
    if (!ptApi)
    {
        snprintf(szWhy, cbWhy, "winhttp.dll is not available");
        return 0;
    }
    const std::wstring sHost = Wide(tUrl.szHost);
    const std::wstring sPath = Wide(tUrl.szPath);
    const std::wstring sHeadersW = Wide(sHeaders.c_str());
    if (sHost.empty() || sPath.empty() || sHeadersW.empty())
    {
        snprintf(szWhy, cbWhy, "the address or the headers are not text Windows can read");
        return 0;
    }
    HINTERNET hSession = ptApi->Open(L"D3RPC/1.0", WINHTTP_ACCESS_TYPE_AUTOMATIC_PROXY,
                                     WINHTTP_NO_PROXY_NAME, WINHTTP_NO_PROXY_BYPASS, 0);
    if (!hSession)
    {
        WinFail("WinHttpOpen", GetLastError(), szWhy, cbWhy);
        return 0;
    }
    HINTERNET hConnect = NULL;
    HINTERNET hRequest = NULL;
    DWORD nStatus = 0;
    bool bOk = ptApi->SetTimeouts(hSession, 10000, 10000, 10000, 30000) != FALSE;
    if (bOk)
    {
        hConnect = ptApi->Connect(hSession, sHost.c_str(), static_cast<INTERNET_PORT>(tUrl.nPort), 0);
        bOk = hConnect != NULL;
        if (!bOk)
        {
            WinFail("WinHttpConnect", GetLastError(), szWhy, cbWhy);
        }
    }
    else
    {
        WinFail("WinHttpSetTimeouts", GetLastError(), szWhy, cbWhy);
    }
    if (bOk)
    {
        hRequest = ptApi->OpenRequest(hConnect, L"POST", sPath.c_str(), NULL, WINHTTP_NO_REFERER,
                                      WINHTTP_DEFAULT_ACCEPT_TYPES,
                                      tUrl.bHttps ? WINHTTP_FLAG_SECURE : 0);
        bOk = hRequest != NULL;
        if (!bOk)
        {
            WinFail("WinHttpOpenRequest", GetLastError(), szWhy, cbWhy);
        }
    }
    if (bOk)
    {
        bOk = ptApi->SendRequest(hRequest, sHeadersW.c_str(), static_cast<DWORD>(-1),
                                 const_cast<char *>(szBody), static_cast<DWORD>(cbBody),
                                 static_cast<DWORD>(cbBody), 0) != FALSE;
        if (!bOk)
        {
            WinFail("WinHttpSendRequest", GetLastError(), szWhy, cbWhy);
        }
    }
    if (bOk)
    {
        bOk = ptApi->ReceiveResponse(hRequest, NULL) != FALSE;
        if (!bOk)
        {
            WinFail("WinHttpReceiveResponse", GetLastError(), szWhy, cbWhy);
        }
    }
    if (bOk)
    {
        DWORD cbStatus = sizeof nStatus;
        bOk = ptApi->QueryHeaders(hRequest, WINHTTP_QUERY_STATUS_CODE | WINHTTP_QUERY_FLAG_NUMBER,
                                  WINHTTP_HEADER_NAME_BY_INDEX, &nStatus, &cbStatus,
                                  WINHTTP_NO_HEADER_INDEX) != FALSE;
        if (!bOk)
        {
            WinFail("WinHttpQueryHeaders", GetLastError(), szWhy, cbWhy);
        }
    }
    if (bOk && pBody)
    {
        DWORD cbSize = 0;
        while (ptApi->QueryDataAvailable(hRequest, &cbSize) && cbSize > 0)
        {
            char szBuffer[4096];
            DWORD cbGot = 0;
            const DWORD cbWant = cbSize < sizeof szBuffer ? cbSize : static_cast<DWORD>(sizeof szBuffer);
            if (!ptApi->ReadData(hRequest, szBuffer, cbWant, &cbGot) || cbGot == 0)
            {
                break;
            }
            pBody->append(szBuffer, cbGot);
            if (pBody->size() > 65536)
            {
                break;
            }
        }
    }
    if (hRequest)
    {
        ptApi->Close(hRequest);
    }
    if (hConnect)
    {
        ptApi->Close(hConnect);
    }
    ptApi->Close(hSession);
    return bOk && nStatus >= 100 && nStatus <= 599 ? static_cast<int>(nStatus) : 0;
}

#else

struct ssl_ctx_st;
struct ssl_st;
struct ssl_method_st;
struct x509_verify_param_st;

typedef int (*VerifyCallback)(int, void *);

struct TlsApi
{
    void * hSsl;
    void * hCrypto;
    ssl_ctx_st * (*CtxNew)(const ssl_method_st *);
    const ssl_method_st * (*ClientMethod)();
    int (*SetDefaultVerifyPaths)(ssl_ctx_st *);
    void (*SetVerify)(ssl_ctx_st *, int, VerifyCallback);
    void (*CtxFree)(ssl_ctx_st *);
    ssl_st * (*NewSsl)(ssl_ctx_st *);
    void (*FreeSsl)(ssl_st *);
    int (*SetFd)(ssl_st *, int);
    long (*Ctrl)(ssl_st *, int, long, void *);
    x509_verify_param_st * (*Get0Param)(ssl_st *);
    int (*Set1Host)(x509_verify_param_st *, const char *, size_t);
    int (*Set1IpAsc)(x509_verify_param_st *, const char *);
    int (*Connect)(ssl_st *);
    int (*Write)(ssl_st *, const void *, int);
    int (*Read)(ssl_st *, void *, int);
    long (*GetVerifyResult)(const ssl_st *);
};

template <class T>
inline bool LoadSym(void * hLib, const char * szName, T & fn)
{
    void * p = dlsym(hLib, szName);
    if (!p)
    {
        return false;
    }
    memcpy(&fn, &p, sizeof fn);
    return true;
}

inline TlsApi * LoadTls()
{
    static const char * const kPairs[][2] = {
        {"libssl.so.3", "libcrypto.so.3"},
        {"libssl.so.1.1", "libcrypto.so.1.1"},
        {"libssl.so", "libcrypto.so"},
    };
    for (const auto & pair : kPairs)
    {
        void * hSsl = dlopen(pair[0], RTLD_NOW | RTLD_LOCAL);
        if (!hSsl)
        {
            continue;
        }
        void * hCrypto = dlopen(pair[1], RTLD_NOW | RTLD_LOCAL);
        if (!hCrypto)
        {
            dlclose(hSsl);
            continue;
        }
        TlsApi * p = new TlsApi();
        memset(p, 0, sizeof *p);
        p->hSsl = hSsl;
        p->hCrypto = hCrypto;
        if (LoadSym(hSsl, "SSL_CTX_new", p->CtxNew) &&
            LoadSym(hSsl, "TLS_client_method", p->ClientMethod) &&
            LoadSym(hSsl, "SSL_CTX_set_default_verify_paths", p->SetDefaultVerifyPaths) &&
            LoadSym(hSsl, "SSL_CTX_set_verify", p->SetVerify) &&
            LoadSym(hSsl, "SSL_CTX_free", p->CtxFree) &&
            LoadSym(hSsl, "SSL_new", p->NewSsl) &&
            LoadSym(hSsl, "SSL_free", p->FreeSsl) &&
            LoadSym(hSsl, "SSL_set_fd", p->SetFd) &&
            LoadSym(hSsl, "SSL_ctrl", p->Ctrl) &&
            LoadSym(hSsl, "SSL_get0_param", p->Get0Param) &&
            LoadSym(hCrypto, "X509_VERIFY_PARAM_set1_host", p->Set1Host) &&
            LoadSym(hCrypto, "X509_VERIFY_PARAM_set1_ip_asc", p->Set1IpAsc) &&
            LoadSym(hSsl, "SSL_connect", p->Connect) &&
            LoadSym(hSsl, "SSL_write", p->Write) &&
            LoadSym(hSsl, "SSL_read", p->Read) &&
            LoadSym(hSsl, "SSL_get_verify_result", p->GetVerifyResult))
        {
            return p;
        }
        dlclose(hCrypto);
        dlclose(hSsl);
    }
    return static_cast<TlsApi *>(NULL);
}

inline TlsApi * Tls()
{
    static TlsApi * s_api = LoadTls();
    return s_api;
}

inline bool IsIpLiteral(const char * szHost)
{
    bool bDot = false;
    for (const char * p = szHost; *p; p++)
    {
        if (*p == '.')
        {
            bDot = true;
        }
        else if (*p < '0' || *p > '9')
        {
            return false;
        }
    }
    return bDot;
}

inline int ConnectTcp(const ParsedUrl & tUrl, char * szWhy, size_t cbWhy)
{
    char szPort[16];
    snprintf(szPort, sizeof szPort, "%d", tUrl.nPort);
    struct addrinfo tHints;
    memset(&tHints, 0, sizeof tHints);
    tHints.ai_family = AF_UNSPEC;
    tHints.ai_socktype = SOCK_STREAM;
    struct addrinfo * ptList = NULL;
    if (getaddrinfo(tUrl.szHost, szPort, &tHints, &ptList) != 0 || !ptList)
    {
        snprintf(szWhy, cbWhy, "cannot find %s", tUrl.szHost);
        return -1;
    }
    int fd = -1;
    for (struct addrinfo * pt = ptList; pt; pt = pt->ai_next)
    {
        const int s = socket(pt->ai_family, pt->ai_socktype, pt->ai_protocol);
        if (s < 0)
        {
            continue;
        }
        bool bConnected = false;
        const int nFlags = fcntl(s, F_GETFL, 0);
        if (nFlags >= 0 && fcntl(s, F_SETFL, nFlags | O_NONBLOCK) == 0)
        {
            if (connect(s, pt->ai_addr, pt->ai_addrlen) == 0)
            {
                bConnected = true;
            }
            else if (errno == EINPROGRESS || errno == EALREADY)
            {
                fd_set tWrite;
                FD_ZERO(&tWrite);
                FD_SET(s, &tWrite);
                struct timeval tWait;
                tWait.tv_sec = 10;
                tWait.tv_usec = 0;
                if (select(s + 1, NULL, &tWrite, NULL, &tWait) > 0)
                {
                    int nError = 0;
                    socklen_t cbError = sizeof nError;
                    if (getsockopt(s, SOL_SOCKET, SO_ERROR, &nError, &cbError) == 0 && nError == 0)
                    {
                        bConnected = true;
                    }
                }
            }
            fcntl(s, F_SETFL, nFlags);
        }
        if (bConnected)
        {
            struct timeval tWait;
            tWait.tv_sec = 30;
            tWait.tv_usec = 0;
            setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tWait, sizeof tWait);
            struct timeval tSend;
            tSend.tv_sec = 10;
            tSend.tv_usec = 0;
            setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tSend, sizeof tSend);
            fd = s;
            break;
        }
        close(s);
    }
    freeaddrinfo(ptList);
    if (fd < 0)
    {
        snprintf(szWhy, cbWhy, "cannot connect to %s", tUrl.szHost);
    }
    return fd;
}

inline bool SendAll(int fd, const char * p, size_t n)
{
    while (n)
    {
#ifdef MSG_NOSIGNAL
        const ssize_t nSent = send(fd, p, n, MSG_NOSIGNAL);
#else
        const ssize_t nSent = send(fd, p, n, 0);
#endif
        if (nSent < 0 && errno == EINTR)
        {
            continue;
        }
        if (nSent <= 0)
        {
            return false;
        }
        p += nSent;
        n -= static_cast<size_t>(nSent);
    }
    return true;
}

inline int ReadAnswer(int fd, char * szAnswer, size_t cbAnswer, ssize_t (*pfnRead)(int, void *, size_t))
{
    size_t nHave = 0;
    while (nHave < cbAnswer)
    {
        const ssize_t nGot = pfnRead(fd, szAnswer + nHave, cbAnswer - nHave);
        if (nGot < 0 && errno == EINTR)
        {
            continue;
        }
        if (nGot <= 0)
        {
            break;
        }
        nHave += static_cast<size_t>(nGot);
        if (HasFirstLine(szAnswer, nHave))
        {
            break;
        }
    }
    return StatusOf(szAnswer, nHave);
}

inline ssize_t ReadPlain(int fd, void * p, size_t cb)
{
    return recv(fd, p, cb, 0);
}

inline int HttpsPostRaw(const ParsedUrl & tUrl, const std::string & sRequest, std::string * pBody, char * szWhy, size_t cbWhy)
{
    if (pBody)
    {
        pBody->clear();
    }
    const int fd = ConnectTcp(tUrl, szWhy, cbWhy);
    if (fd < 0)
    {
        return 0;
    }
    TlsApi * ptApi = Tls();
    if (!ptApi)
    {
        close(fd);
        snprintf(szWhy, cbWhy, "libssl is not installed (libssl.so.3); the request is not sent");
        return 0;
    }
    ssl_ctx_st * ptCtx = ptApi->CtxNew(ptApi->ClientMethod());
    if (!ptCtx)
    {
        close(fd);
        snprintf(szWhy, cbWhy, "OpenSSL could not start a TLS context");
        return 0;
    }
    ptApi->SetDefaultVerifyPaths(ptCtx);
    ptApi->SetVerify(ptCtx, 1, (VerifyCallback)0);
    ssl_st * ptSsl = ptApi->NewSsl(ptCtx);
    if (!ptSsl)
    {
        ptApi->CtxFree(ptCtx);
        close(fd);
        snprintf(szWhy, cbWhy, "OpenSSL could not start TLS");
        return 0;
    }
    ptApi->SetFd(ptSsl, fd);
    x509_verify_param_st * ptParam = ptApi->Get0Param(ptSsl);
    if (ptParam)
    {
        if (IsIpLiteral(tUrl.szHost))
        {
            ptApi->Set1IpAsc(ptParam, tUrl.szHost);
        }
        else
        {
            ptApi->Set1Host(ptParam, tUrl.szHost, 0);

            ptApi->Ctrl(ptSsl, 55, 0, const_cast<char *>(tUrl.szHost));
        }
    }
    int nStatus = 0;
    if (ptApi->Connect(ptSsl) != 1)
    {

        if (ptApi->GetVerifyResult(ptSsl) != 0)
        {
            snprintf(szWhy, cbWhy, "the TLS certificate of %s did not check out", tUrl.szHost);
        }
        else
        {
            snprintf(szWhy, cbWhy, "the TLS handshake with %s failed", tUrl.szHost);
        }
    }
    else if (ptApi->GetVerifyResult(ptSsl) != 0)
    {
        snprintf(szWhy, cbWhy, "the TLS certificate of %s did not check out", tUrl.szHost);
    }
    else
    {
        size_t nAt = 0;
        bool bSent = true;
        while (nAt < sRequest.size())
        {
            const size_t cbLeft = sRequest.size() - nAt;
            const int nChunk = static_cast<int>(cbLeft > 16384 ? 16384 : cbLeft);
            const int nSent = ptApi->Write(ptSsl, sRequest.data() + nAt, nChunk);
            if (nSent <= 0)
            {
                bSent = false;
                break;
            }
            nAt += static_cast<size_t>(nSent);
        }
        if (!bSent)
        {
            snprintf(szWhy, cbWhy, "the connection to %s closed while sending", tUrl.szHost);
        }
        else
        {
            auto readTls = [ptApi, ptSsl](char * szBuffer, size_t cbBuffer) -> int
            {
                return ptApi->Read(ptSsl, szBuffer, static_cast<int>(cbBuffer));
            };
            nStatus = ReadHttpResponse(readTls, pBody, szWhy, cbWhy);
            if (!nStatus)
            {
                snprintf(szWhy, cbWhy, "%s did not answer with HTTP", tUrl.szHost);
            }
        }
    }
    ptApi->FreeSsl(ptSsl);
    ptApi->CtxFree(ptCtx);
    close(fd);
    return nStatus;
}

inline int HttpPostRaw(const ParsedUrl & tUrl, const std::string & sHeaders, const char * szBody, size_t cbBody,
                       std::string * pBody, char * szWhy, size_t cbWhy)
{
    if (pBody)
    {
        pBody->clear();
    }
    const std::string sRequest = BuildRawRequest(tUrl, sHeaders, szBody, cbBody);
    if (tUrl.bHttps)
    {
        return HttpsPostRaw(tUrl, sRequest, pBody, szWhy, cbWhy);
    }
    const int fd = ConnectTcp(tUrl, szWhy, cbWhy);
    if (fd < 0)
    {
        return 0;
    }
    int nStatus = 0;
    if (!SendAll(fd, sRequest.data(), sRequest.size()))
    {
        snprintf(szWhy, cbWhy, "the connection to %s closed while sending", tUrl.szHost);
    }
    else
    {
        auto readPlain = [fd](char * szBuffer, size_t cbBuffer) -> int
        {
            for (;;)
            {
                const ssize_t nGot = recv(fd, szBuffer, cbBuffer, 0);
                if (nGot < 0 && errno == EINTR)
                {
                    continue;
                }
                return static_cast<int>(nGot);
            }
        };
        nStatus = ReadHttpResponse(readPlain, pBody, szWhy, cbWhy);
        if (!nStatus)
        {
            snprintf(szWhy, cbWhy, "%s did not answer with HTTP", tUrl.szHost);
        }
    }
    close(fd);
    return nStatus;
}

#endif

inline int HttpPost(const ParsedUrl & tUrl, const char * szKey, const char * szBody, size_t cbBody,
                    char * szWhy, size_t cbWhy)
{
    std::string sBody;
    return HttpPostRaw(tUrl, BuildHeaders(tUrl, szKey, szBody, cbBody), szBody, cbBody, &sBody, szWhy, cbWhy);
}

inline std::mutex & SheetMutex()
{
    static std::mutex * p = new std::mutex;
    return *p;
}

inline std::condition_variable & SheetWake()
{
    static std::condition_variable * p = new std::condition_variable;
    return *p;
}

inline std::string & WantedJson()
{
    static std::string * p = new std::string;
    return *p;
}

inline std::string & DiscordUserId()
{
    static std::string * p = new std::string;
    return *p;
}

inline bool & ThreadStarted()
{
    static bool * p = new bool(false);
    return *p;
}

inline unsigned long long & SheetVersion()
{
    static unsigned long long * p = new unsigned long long(0);
    return *p;
}

inline void RememberUser(const char * szReply)
{
    if (!szReply)
    {
        return;
    }
    const char * szUser = strstr(szReply, "\"user\"");
    if (!szUser)
    {
        return;
    }
    const char * p = szUser + 6;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
    {
        p++;
    }
    if (*p != ':')
    {
        return;
    }
    p++;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
    {
        p++;
    }
    if (*p != '{')
    {
        return;
    }
    const char * szUserEnd = strchr(p, '}');
    const char * szId = strstr(p, "\"id\"");
    if (!szId || (szUserEnd && szId > szUserEnd))
    {
        return;
    }
    p = szId + 4;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
    {
        p++;
    }
    if (*p != ':')
    {
        return;
    }
    p++;
    while (*p == ' ' || *p == '\t' || *p == '\r' || *p == '\n')
    {
        p++;
    }
    if (*p != '"')
    {
        return;
    }
    p++;
    char szIdOut[24];
    size_t n = 0;
    while (*p >= '0' && *p <= '9' && n + 1 < sizeof szIdOut)
    {
        szIdOut[n++] = *p++;
    }
    if (*p != '"' || n == 0 || n > 20)
    {
        return;
    }
    szIdOut[n] = 0;
    std::lock_guard<std::mutex> lock(SheetMutex());
    DiscordUserId() = szIdOut;
}

inline void SheetRun()
{
    using Clock = std::chrono::steady_clock;
    std::string sSent;
    Clock::time_point tLastSent = Clock::now() - std::chrono::seconds(3600);
    bool bFailing = false;
    bool bSaid = false;
    std::unique_lock<std::mutex> lock(SheetMutex());
    for (;;)
    {
        const unsigned long long nSeen = SheetVersion();
        std::string sWanted = WantedJson();
        lock.unlock();
        const char * szEnabled = d3_mod_str("sheet_enabled");
        const char * szUrl = d3_mod_str("sheet_url");
        const char * szKey = d3_mod_str("sheet_key");
        const bool bSheetOn = !szEnabled || !*szEnabled || d3_mod_text_on(szEnabled) != 0;
        bool bClearing = false;
        if (!bSheetOn || !szUrl || !*szUrl || !szKey || !*szKey || (sWanted.empty() && sSent.empty()))
        {

            sSent.clear();
            tLastSent = Clock::now() - std::chrono::seconds(3600);
            bFailing = false;
            lock.lock();
            SheetWake().wait_for(lock, std::chrono::seconds(30),
                                 [nSeen] { return SheetVersion() != nSeen; });
            continue;
        }
        if (sWanted.empty())
        {
            char szUser[24] = "";
            if (d3_discord_user_id(szUser, sizeof szUser) == 0)
            {
                sSent.clear();
                tLastSent = Clock::now() - std::chrono::seconds(3600);
                bFailing = false;
                lock.lock();
                SheetWake().wait_for(lock, std::chrono::seconds(30),
                                     [nSeen] { return SheetVersion() != nSeen; });
                continue;
            }
            sWanted = "{\"v\":2,\"user\":\"";
            sWanted += szUser;
            sWanted += "\",\"clear\":true}";
            bClearing = true;
        }
        if (sWanted == sSent && Clock::now() - tLastSent < std::chrono::seconds(60))
        {
            lock.lock();
            SheetWake().wait_for(lock, std::chrono::seconds(30),
                                 [nSeen] { return SheetVersion() != nSeen; });
            continue;
        }
        char szWhy[160] = "";
        ParsedUrl tUrl = {};
        int nStatus = 0;
        if (ParseUrl(szUrl, tUrl, szWhy, sizeof szWhy) && KeyOk(szKey, szWhy, sizeof szWhy))
        {
            nStatus = HttpPost(tUrl, szKey, sWanted.data(), sWanted.size(), szWhy, sizeof szWhy);
            if (!bClearing && (nStatus == 0 || nStatus >= 500))
            {

                std::this_thread::sleep_for(std::chrono::seconds(5));
                const char * szEnabledNow = d3_mod_str("sheet_enabled");
                const char * szUrlNow = d3_mod_str("sheet_url");
                const char * szKeyNow = d3_mod_str("sheet_key");
                const bool bSheetOnNow = !szEnabledNow || !*szEnabledNow ||
                                         d3_mod_text_on(szEnabledNow) != 0;
                std::string sNewest;
                {
                    std::lock_guard<std::mutex> lock(SheetMutex());
                    sNewest = WantedJson();
                }
                ParsedUrl tUrlNow = {};
                char szWhyNow[160] = "";
                if (!bSheetOnNow || !szUrlNow || !*szUrlNow || !szKeyNow || !*szKeyNow || sNewest.empty())
                {
                    snprintf(szWhy, sizeof szWhy, "the sheet went off during the first try");
                    nStatus = 0;
                }
                else if (!ParseUrl(szUrlNow, tUrlNow, szWhyNow, sizeof szWhyNow) ||
                         !KeyOk(szKeyNow, szWhyNow, sizeof szWhyNow))
                {
                    snprintf(szWhy, sizeof szWhy, "%s", szWhyNow);
                    nStatus = 0;
                }
                else
                {
                    sWanted = sNewest;
                    nStatus = HttpPost(tUrlNow, szKeyNow, sWanted.data(), sWanted.size(), szWhy,
                                       sizeof szWhy);
                }
            }
        }
        if (nStatus >= 200 && nStatus < 300)
        {
            if (bClearing)
            {
                sSent.clear();
                tLastSent = Clock::now() - std::chrono::seconds(3600);
            }
            else
            {
                sSent = sWanted;
                tLastSent = Clock::now();
            }
            if (!bSaid || bFailing)
            {
                fprintf(stderr, "sheet: %s (HTTP %d)%s\n",
                        bClearing ? "cleared the sheet" : "posted the sheet", nStatus,
                        bFailing ? "; the endpoint answers again" : "");
            }
            bSaid = true;
            bFailing = false;
        }
        else if (!bFailing)
        {
            if (nStatus)
            {
                fprintf(stderr, "sheet: the endpoint answered HTTP %d%s\n", nStatus,
                        nStatus == 403 ? " (check sheet_key against BOARD_SHEET_KEY on the bot)" : "");
            }
            else
            {
                fprintf(stderr, "sheet: not posted: %s\n", szWhy[0] ? szWhy : "no answer");
            }
            bFailing = true;
        }
        lock.lock();
        SheetWake().wait_for(lock, std::chrono::seconds(30),
                             [nSeen] { return SheetVersion() != nSeen; });
    }
}

}

#ifndef D3_SHEET_POST_NO_API
extern "C" size_t d3_discord_user_id(char * szOut, size_t cbOut)
{
    if (!szOut || cbOut < 1)
    {
        return 0;
    }
    szOut[0] = 0;
    std::lock_guard<std::mutex> lock(d3_sheet_host::SheetMutex());
    const std::string & sId = d3_sheet_host::DiscordUserId();
    if (sId.empty() || sId.size() + 1 > cbOut)
    {
        return 0;
    }
    memcpy(szOut, sId.c_str(), sId.size() + 1);
    return sId.size();
}

extern "C" void d3_sheet(const char * szJson)
{
    if (szJson && (strlen(szJson) > D3_SHEET_MAX))
    {
        szJson = NULL;
    }
    {
        std::lock_guard<std::mutex> lock(d3_sheet_host::SheetMutex());
        std::string sNew = (szJson && *szJson) ? std::string(szJson) : std::string();
        if (d3_sheet_host::WantedJson() == sNew && (d3_sheet_host::ThreadStarted() || sNew.empty()))
        {
            return;
        }
        d3_sheet_host::WantedJson() = sNew;
        d3_sheet_host::SheetVersion()++;
        if (!d3_sheet_host::ThreadStarted() && !sNew.empty())
        {
            d3_sheet_host::ThreadStarted() = true;
            std::thread(d3_sheet_host::SheetRun).detach();
        }
    }
    d3_sheet_host::SheetWake().notify_all();
}
#endif

#endif

#endif
