// Host and join an online server from Network Settings (D3_MOD_HOST_SERVER). See
// host-changes-plan.txt section 3.
//
// The game starts the headless server copy as a hidden child process with a small,
// explicit environment. It reads the child's ldn: lines for the join port, key,
// fingerprint and router result. The passcode stays in memory and in the server-save
// files; it is never written to the game log or put on a command line.
#include "server_host.h"
#include "host_session.h"

#include "../nn/ldn/online.h"
#include "../compat/d3_replace_file.h"

#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <atomic>
#include <chrono>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <direct.h>
#include <io.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <wchar.h>
#else
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <spawn.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
extern char ** environ;
#endif

extern "C" const char * d3_save_dir(void);
extern "C" void d3_at_quit(void (*handler)(void));

// src/mods/name_entry.cpp
bool D3TextPromptShow(int32_t nUserIndex, const char * szTitle, const char * szMessage, const char * szInitial,
                      int nMaxChars, bool bSecret, void (*done)(bool accepted, const char * text));
// Patched UIConsoleNetworkOptionsNX64.cpp (D3_MOD_ONLINE_MENU)
void D3OnlineUseLocalCommunication();

namespace {

#ifdef _WIN32
const char kSep = '\\';
const char * const kServerExe = "d3.exe";
#else
const char kSep = '/';
const char * const kServerExe = "d3";
#endif

std::mutex g_lock;
int g_state = D3_HOST_SERVER_OFF;
int g_controller = 0;
unsigned g_generation = 0;
std::string g_name;
std::string g_passcode;
std::string g_publicAddress;
std::string g_localAddress;
std::string g_fingerprint;
std::string g_publicKey;
std::string g_router;
const size_t kRouterMax = sizeof(D3HostServerInfo::router) - 1;
std::string g_error;
std::string g_joinCode;
bool g_sessionStarted = false;
bool g_sessionRetryRunning = false;
std::chrono::steady_clock::time_point g_sessionRetryAt = std::chrono::steady_clock::time_point();
bool g_routerDone = false;
int g_port = 0;
bool g_childRunning = false;
bool g_joinPending = false;
std::string g_joinServer;
std::string g_joinPasscode;
bool g_quitRegistered = false;

#ifdef _WIN32
HANDLE g_process = NULL;
HANDLE g_inWrite = NULL;
HANDLE g_outRead = NULL;
HANDLE g_errRead = NULL;
#else
pid_t g_pid = -1;
int g_inWrite = -1;
int g_outRead = -1;
int g_errRead = -1;
#endif
std::thread g_outThread;
std::thread g_errThread;

std::string SaveDir()
{
    const char * p = d3_save_dir();
    return p ? std::string(p) : std::string();
}

std::string ParentDir(const std::string & path)
{
    size_t end = path.find_last_not_of("/\\");
    if (end == std::string::npos)
    {
        return path;
    }
    size_t cut = path.find_last_of("/\\", end);
    if (cut == std::string::npos)
    {
        return ".";
    }
    if (cut == 0)
    {
        return path.substr(0, 1);
    }
#ifdef _WIN32
    if (cut == 2 && path.size() > 1 && path[1] == ':')
    {
        return path.substr(0, 3);
    }
#endif
    return path.substr(0, cut);
}

std::string JoinPath(const std::string & a, const std::string & b)
{
    if (a.empty())
    {
        return b;
    }
    if (b.empty())
    {
        return a;
    }
    if (a[a.size() - 1] == '/' || a[a.size() - 1] == '\\')
    {
        return a + b;
    }
    return a + kSep + b;
}

bool FileExists(const std::string & path)
{
    FILE * f = std::fopen(path.c_str(), "rb");
    if (!f)
    {
        return false;
    }
    std::fclose(f);
    return true;
}

bool DirExists(const std::string & path)
{
#ifdef _WIN32
    const DWORD attr = GetFileAttributesA(path.c_str());
    return attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY) != 0;
#else
    struct stat st;
    if (stat(path.c_str(), &st) != 0)
    {
        return false;
    }
    return S_ISDIR(st.st_mode);
#endif
}

bool MakeDir(const std::string & path)
{
#ifdef _WIN32
    if (_mkdir(path.c_str()) == 0)
    {
        return true;
    }
#else
    if (mkdir(path.c_str(), 0755) == 0)
    {
        return true;
    }
#endif
    return errno == EEXIST && DirExists(path);
}

std::string CleanText(const char * text, size_t maxLen)
{
    std::string s;
    for (const char * p = text ? text : ""; *p; ++p)
    {
        if (*p == '\r' || *p == '\n' || *p == '\t')
        {
            continue;
        }
        s += *p;
    }
    while (!s.empty() && s[0] == ' ')
    {
        s.erase(0, 1);
    }
    while (!s.empty() && s[s.size() - 1] == ' ')
    {
        s.erase(s.size() - 1);
    }
    if (s.size() > maxLen)
    {
        size_t cut = maxLen;
        while (cut > 0 && ((unsigned char)s[cut] & 0xc0) == 0x80)
        {
            cut--;
        }
        s.resize(cut);
    }
    return s;
}

bool ReadFirstLine(const std::string & path, std::string * out)
{
    out->clear();
    FILE * f = std::fopen(path.c_str(), "rb");
    if (!f)
    {
        return false;
    }
    char buffer[1024];
    if (std::fgets(buffer, sizeof buffer, f))
    {
        *out = buffer;
    }
    std::fclose(f);
    while (!out->empty() && ((*out)[out->size() - 1] == '\n' || (*out)[out->size() - 1] == '\r'))
    {
        out->erase(out->size() - 1);
    }
    size_t first = out->find_first_not_of(" \t");
    size_t last = out->find_last_not_of(" \t");
    if (first == std::string::npos)
    {
        out->clear();
    }
    else
    {
        *out = out->substr(first, last - first + 1);
    }
    return true;
}

bool WriteTextFile(const std::string & path, const std::string & text, bool secret)
{
    const std::string temp = path + ".tmp";
    FILE * f = std::fopen(temp.c_str(), "wb");
    if (!f)
    {
        return false;
    }
    bool written = text.empty() || std::fwrite(text.data(), 1, text.size(), f) == text.size();
    if (std::fputc('\n', f) == EOF)
    {
        written = false;
    }
    if (std::fclose(f) != 0)
    {
        written = false;
    }
    if (!written)
    {
        std::remove(temp.c_str());
        return false;
    }
#ifndef _WIN32
    if (secret)
    {
        chmod(temp.c_str(), 0600);
    }
#else
    (void)secret;
#endif
    if (!d3_replace_file(temp.c_str(), path.c_str()))
    {
        std::remove(temp.c_str());
        return false;
    }
    return true;
}

void CopyTo(char * out, size_t size, const std::string & text)
{
    if (!out || size == 0)
    {
        return;
    }
    size_t n = text.size();
    if (n >= size)
    {
        n = size - 1;
    }
    if (n)
    {
        memcpy(out, text.data(), n);
    }
    out[n] = '\0';
}

void SetErrorLocked(const std::string & error)
{
    g_error = error;
    g_state = D3_HOST_SERVER_ERROR;
}

void SetError(const std::string & error)
{
    std::lock_guard<std::mutex> lock(g_lock);
    SetErrorLocked(error);
}

std::string After(const std::string & line, const char * marker)
{
    const size_t at = line.find(marker);
    if (at == std::string::npos)
    {
        return std::string();
    }
    return line.substr(at + strlen(marker));
}

void HandleLine(const std::string & raw)
{
    std::string line = raw;
    while (!line.empty() && (line[line.size() - 1] == '\r' || line[line.size() - 1] == '\n'))
    {
        line.erase(line.size() - 1);
    }
    if (line.empty())
    {
        return;
    }
    std::lock_guard<std::mutex> lock(g_lock);
    if (!g_childRunning || g_state == D3_HOST_SERVER_OFF)
    {
        return;
    }
    if (line.compare(0, 14, "ldn: hosting '") == 0)
    {
        const size_t close = line.rfind('\'');
        if (close != std::string::npos && close > 14)
        {
            g_name = line.substr(14, close - 14);
        }
        const std::string portText = After(line, " on port ");
        if (!portText.empty())
        {
            const long port = strtol(portText.c_str(), NULL, 10);
            if (port > 0 && port < 65536)
            {
                g_port = static_cast<int>(port);
            }
        }
        if (g_state == D3_HOST_SERVER_STARTING)
        {
            g_state = D3_HOST_SERVER_READY;
            std::fprintf(stderr, "server: hosting '%s' on port %d\n", g_name.c_str(), g_port);
        }
        return;
    }
    if (line.find("Key fingerprint ") != std::string::npos)
    {
        g_fingerprint = CleanText(After(line, "Key fingerprint ").c_str(), 23);
        return;
    }
    if (line.find("players join with D3_ONLINE_SERVER=") != std::string::npos)
    {
        std::string join = After(line, "D3_ONLINE_SERVER=");
        const size_t space = join.find(' ');
        if (space != std::string::npos)
        {
            join = join.substr(0, space);
        }
        const size_t hash = join.find('#');
        if (hash != std::string::npos)
        {
            g_publicKey = CleanText(join.substr(hash + 1).c_str(), 64);
        }
        return;
    }
    if (line.compare(0, 25, "ldn: router: players add ") == 0)
    {
        g_publicAddress = CleanText(line.substr(25).c_str(), 159);
        const size_t hash = g_publicAddress.find('#');
        if (hash != std::string::npos)
        {
            g_publicKey = CleanText(g_publicAddress.substr(hash + 1).c_str(), 64);
        }
        g_routerDone = true;
        return;
    }
    if (line.compare(0, 20, "ldn: router: opened ") == 0)
    {
        const size_t to = line.find(" to ");
        if (to != std::string::npos)
        {
            std::string rest = line.substr(to + 4);
            const size_t semi = rest.find(';');
            if (semi != std::string::npos)
            {
                rest = rest.substr(0, semi);
            }
            g_localAddress = CleanText(rest.c_str(), 63);
        }
        return;
    }
    if (line.compare(0, 12, "ldn: router:") == 0)
    {
        if (line.find("asking it to open") != std::string::npos || line.find("closed the ports") != std::string::npos ||
            line.find("renewed its ports") != std::string::npos || line.find("stopped managing") != std::string::npos)
        {
            return;
        }
        const std::string where = "to this computer (";
        const size_t hint = line.find(where);
        if (hint != std::string::npos && g_localAddress.empty())
        {
            const size_t start = hint + where.size();
            const size_t end = line.find(')', start);
            if (end != std::string::npos && end > start)
            {
                g_localAddress = CleanText(line.substr(start, end - start).c_str(), 63);
            }
        }
        // The line starts with "ldn: router:"; keep the result as one display line.
        const std::string text = CleanText(line.c_str() + 12, kRouterMax);
        if (!text.empty() && g_router.size() < kRouterMax)
        {
            const size_t sep = g_router.empty() ? 0 : 1;
            const size_t room = kRouterMax - g_router.size() - sep;
            if (room > 0)
            {
                if (sep)
                {
                    g_router += " ";
                }
                g_router += text.substr(0, room);
            }
        }
        if (line.find("did not give its public address") != std::string::npos ||
            line.find("its own internet address") != std::string::npos ||
            line.find("no router with") != std::string::npos || line.find("not asked to open ports") != std::string::npos)
        {
            g_routerDone = true;
        }
        return;
    }
    if (line.compare(0, 20, "ldn: stopped hosting") == 0 || line.compare(0, 15, "server: stopped") == 0)
    {
        if (g_state == D3_HOST_SERVER_READY)
        {
            g_state = D3_HOST_SERVER_STOPPING;
        }
        return;
    }
    if (line.compare(0, 16, "ldn: cannot host") == 0)
    {
        SetErrorLocked(line);
        return;
    }
}

// Registers the ready server with the D3RPC board bot (host_session.h). Called from the
// child's pipe thread after each ldn: line, so it never runs under g_lock.
void MaybeStartHostSession()
{
    if (!d3_host_session_configured())
    {
        return;
    }
    D3HostSessionStart start;
    memset(&start, 0, sizeof start);
    std::string name, address, key, fingerprint, passcode;
    int port = 0;
    unsigned generation = 0;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_sessionStarted || g_state != D3_HOST_SERVER_READY)
        {
            return;
        }
        if (g_name.empty() || g_port <= 0 || g_publicKey.empty() || g_fingerprint.empty())
        {
            return;
        }
        if (!g_routerDone)
        {
            return;     // wait for the router result or its error
        }
        name = g_name;
        key = g_publicKey;
        fingerprint = g_fingerprint;
        passcode = g_passcode;
        port = g_port;
        if (!g_publicAddress.empty())
        {
            std::string shown = g_publicAddress;
            const size_t hash = shown.find('#');
            if (hash != std::string::npos)
            {
                shown = shown.substr(0, hash);
            }
            const size_t colon = shown.rfind(':');
            if (colon != std::string::npos)
            {
                const long p = strtol(shown.c_str() + colon + 1, NULL, 10);
                if (p > 0 && p < 65536)
                {
                    port = static_cast<int>(p);
                }
                address = shown.substr(0, colon);
            }
            else
            {
                address = shown;
            }
        }
        if (address.empty())
        {
            address = g_localAddress;
        }
        if (address.empty())
        {
            g_sessionStarted = true;
            fprintf(stderr, "host: no public or local address; not registered with the bot\n");
            return;
        }
        generation = g_generation;
        g_sessionStarted = true;
        g_sessionRetryAt = std::chrono::steady_clock::now();
    }
    start.szName = name.c_str();
    start.szAddress = address.c_str();
    start.nPort = port;
    start.szKey = key.c_str();
    start.szFingerprint = fingerprint.c_str();
    start.szPasscode = passcode.c_str();
    D3HostSessionInfo info;
    memset(&info, 0, sizeof info);
    if (d3_host_session_start(&start, &info))
    {
        bool stale = false;
        {
            std::lock_guard<std::mutex> lock(g_lock);
            stale = g_generation != generation || g_state == D3_HOST_SERVER_OFF ||
                    g_state == D3_HOST_SERVER_STOPPING;
            if (!stale)
            {
                g_joinCode = info.szCode;
                if (info.szCode[0])
                {
                    fprintf(stderr, "host: join code %s\n", info.szCode);
                }
            }
        }
        if (stale)
        {
            d3_host_session_stop();
        }
    }
    else
    {
        {
            std::lock_guard<std::mutex> lock(g_lock);
            if (g_generation == generation)
            {
                g_sessionStarted = false;
                g_sessionRetryAt = std::chrono::steady_clock::now() + std::chrono::seconds(5);
            }
        }
        fprintf(stderr, "host: %s\n", info.szError[0] ? info.szError : "cannot register with the bot");
    }
}

void ReadPipePosix(int fd)
{
    char buffer[4096];
    std::string line;
    for (;;)
    {
        const ssize_t n = read(fd, buffer, sizeof buffer);
        if (n < 0 && errno == EINTR)
        {
            continue;
        }
        if (n <= 0)
        {
            break;
        }
        for (ssize_t i = 0; i < n; ++i)
        {
            if (buffer[i] == '\n')
            {
                HandleLine(line);
                line.clear();
                MaybeStartHostSession();
            }
            else if (buffer[i] != '\r')
            {
                if (line.size() < 64 * 1024)
                {
                    line += buffer[i];
                }
            }
        }
    }
    if (!line.empty())
    {
        HandleLine(line);
        MaybeStartHostSession();
    }
}

#ifdef _WIN32
void ReadPipeWin(HANDLE handle)
{
    char buffer[4096];
    std::string line;
    for (;;)
    {
        DWORD got = 0;
        if (!ReadFile(handle, buffer, sizeof buffer, &got, NULL) || got == 0)
        {
            break;
        }
        for (DWORD i = 0; i < got; ++i)
        {
            if (buffer[i] == '\n')
            {
                HandleLine(line);
                line.clear();
                MaybeStartHostSession();
            }
            else if (buffer[i] != '\r')
            {
                if (line.size() < 64 * 1024)
                {
                    line += buffer[i];
                }
            }
        }
    }
    if (!line.empty())
    {
        HandleLine(line);
        MaybeStartHostSession();
    }
}
#endif

void OnPasscodePrompt(bool accepted, const char * text);
void StartChild();

void OnNamePrompt(bool accepted, const char * text)
{
    unsigned generation;
    int controller;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        generation = g_generation;
        controller = g_controller;
    }
    if (!accepted)
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation == generation)
        {
            SetErrorLocked("Server start cancelled.");
        }
        return;
    }
    const std::string name = CleanText(text, 32).empty() ? std::string("Diablo Server") : CleanText(text, 32);
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation != generation)
        {
            return;
        }
    }
    const std::string serverSave = JoinPath(ParentDir(SaveDir()), "server-save");
    if (!WriteTextFile(JoinPath(serverSave, "server-name.txt"), name, false))
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation == generation)
        {
            SetErrorLocked("Cannot save the server name.");
        }
        return;
    }
    bool havePasscode = false;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation != generation)
        {
            return;
        }
        g_name = name;
        havePasscode = !g_passcode.empty();
    }
    if (havePasscode)
    {
        StartChild();
        return;
    }
    if (!D3TextPromptShow(controller, "Passcode",
                          "Choose a passcode players must type to join. Share it only with them.", "", 64, true,
                          OnPasscodePrompt))
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation == generation)
        {
            SetErrorLocked("Cannot show the passcode dialog now.");
        }
    }
}

void OnPasscodePrompt(bool accepted, const char * text)
{
    unsigned generation;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        generation = g_generation;
    }
    if (!accepted)
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation == generation)
        {
            SetErrorLocked("Server start cancelled.");
        }
        return;
    }
    const std::string code = CleanText(text, 64);
    if (code.empty())
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation == generation)
        {
            SetErrorLocked("A passcode is needed.");
        }
        return;
    }
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation != generation)
        {
            return;
        }
    }
    const std::string serverSave = JoinPath(ParentDir(SaveDir()), "server-save");
    if (!WriteTextFile(JoinPath(serverSave, "passcode.txt"), code, true))
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation == generation)
        {
            SetErrorLocked("Cannot save the passcode.");
        }
        return;
    }
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_generation != generation)
        {
            return;
        }
        g_passcode = code;
    }
    StartChild();
}

#ifdef _WIN32
std::wstring WideFromUtf8(const std::string & text)
{
    if (text.empty())
    {
        return std::wstring();
    }
    const int n = MultiByteToWideChar(CP_UTF8, 0, text.c_str(), -1, NULL, 0);
    if (n <= 0)
    {
        return std::wstring();
    }
    std::vector<wchar_t> out(static_cast<size_t>(n));
    MultiByteToWideChar(CP_UTF8, 0, text.c_str(), -1, &out[0], n);
    return std::wstring(&out[0]);
}

bool IsRemovedEnvName(const std::wstring & name)
{
    static const wchar_t * const kNames[] = {
        L"D3_ONLINE_SERVER", L"D3_ONLINE_CODE", L"D3_LDN_PEERS", L"D3_SERVER_RELAY", L"D3_SERVER_UPNP",
        L"D3_UPNP_ROUTER", L"D3_SAVE_DIR", L"D3_SERVER_NO_HERO", L"D3_PLAYER_NAME", L"D3_SERVER_CODE",
        L"D3_LDN_DATA_PORT", L"D3_GAME_DIR", L"D3_SNO_DIR", L"D3_SERVER_LOG",
    };
    for (size_t i = 0; i < sizeof(kNames) / sizeof(kNames[0]); ++i)
    {
        if (_wcsicmp(name.c_str(), kNames[i]) == 0)
        {
            return true;
        }
    }
    return false;
}

std::vector<wchar_t> BuildEnvBlock(const std::string & data, const std::string & save, const std::string & name,
                                   const std::string & passcode, const std::string & logPath)
{
    std::vector<std::wstring> entries;
    LPWCH block = GetEnvironmentStringsW();
    if (block)
    {
        for (const wchar_t * p = block; *p; p += wcslen(p) + 1)
        {
            std::wstring entry(p);
            const size_t eq = entry.find(L'=');
            if (eq == std::wstring::npos)
            {
                continue;
            }
            const std::wstring key = entry.substr(0, eq);
            if (!IsRemovedEnvName(key))
            {
                entries.push_back(entry);
            }
        }
        FreeEnvironmentStringsW(block);
    }
    const char * game = getenv("D3_GAME_DIR");
    const char * sno = getenv("D3_SNO_DIR");
    const std::string gameDir = game && *game ? std::string(game) : JoinPath(data, "work/game");
    const std::string snoDir = sno && *sno ? std::string(sno) : JoinPath(data, "pack");
    entries.push_back(WideFromUtf8("D3_SAVE_DIR=" + save));
    entries.push_back(L"D3_SERVER_NO_HERO=1");
    entries.push_back(WideFromUtf8("D3_PLAYER_NAME=" + name));
    entries.push_back(WideFromUtf8("D3_SERVER_CODE=" + passcode));
    entries.push_back(L"D3_LDN_DATA_PORT=41758");
    entries.push_back(WideFromUtf8("D3_GAME_DIR=" + gameDir));
    entries.push_back(WideFromUtf8("D3_SNO_DIR=" + snoDir));
    entries.push_back(WideFromUtf8("D3_SERVER_LOG=" + logPath));
    std::vector<wchar_t> out;
    for (size_t i = 0; i < entries.size(); ++i)
    {
        out.insert(out.end(), entries[i].begin(), entries[i].end());
        out.push_back(L'\0');
    }
    out.push_back(L'\0');
    return out;
}
#else
std::vector<std::string> BuildEnvList(const std::string & data, const std::string & save, const std::string & name,
                                      const std::string & passcode, const std::string & logPath)
{
    static const char * const kRemoved[] = {
        "D3_ONLINE_SERVER", "D3_ONLINE_CODE", "D3_LDN_PEERS", "D3_SERVER_RELAY", "D3_SERVER_UPNP",
        "D3_UPNP_ROUTER", "D3_SAVE_DIR", "D3_SERVER_NO_HERO", "D3_PLAYER_NAME", "D3_SERVER_CODE",
        "D3_LDN_DATA_PORT", "D3_GAME_DIR", "D3_SNO_DIR", "D3_SERVER_LOG",
    };
    std::vector<std::string> out;
    for (char ** e = environ; e && *e; ++e)
    {
        const char * eq = strchr(*e, '=');
        if (!eq)
        {
            continue;
        }
        const std::string key(*e, static_cast<size_t>(eq - *e));
        bool removed = false;
        for (size_t i = 0; i < sizeof(kRemoved) / sizeof(kRemoved[0]); ++i)
        {
            if (key == kRemoved[i])
            {
                removed = true;
                break;
            }
        }
        if (!removed)
        {
            out.push_back(*e);
        }
    }
    const char * game = getenv("D3_GAME_DIR");
    const char * sno = getenv("D3_SNO_DIR");
    const std::string gameDir = game && *game ? std::string(game) : JoinPath(data, "work/game");
    const std::string snoDir = sno && *sno ? std::string(sno) : JoinPath(data, "pack");
    out.push_back("D3_SAVE_DIR=" + save);
    out.push_back("D3_SERVER_NO_HERO=1");
    out.push_back("D3_PLAYER_NAME=" + name);
    out.push_back("D3_SERVER_CODE=" + passcode);
    out.push_back("D3_LDN_DATA_PORT=41758");
    out.push_back("D3_GAME_DIR=" + gameDir);
    out.push_back("D3_SNO_DIR=" + snoDir);
    out.push_back("D3_SERVER_LOG=" + logPath);
    return out;
}

void WriteNoSigpipe(int fd, const char * data, size_t size)
{
    sigset_t set;
    sigset_t old;
    sigemptyset(&set);
    sigaddset(&set, SIGPIPE);
    pthread_sigmask(SIG_BLOCK, &set, &old);
    ssize_t n = write(fd, data, size);
    if (n < 0 && errno == EPIPE)
    {
        sigset_t pending;
        sigpending(&pending);
        if (sigismember(&pending, SIGPIPE))
        {
            int sig = 0;
            sigwait(&set, &sig);
        }
    }
    pthread_sigmask(SIG_SETMASK, &old, NULL);
}
#endif

void StartChild()
{
    std::lock_guard<std::mutex> lock(g_lock);
    if (g_state != D3_HOST_SERVER_STARTING)
    {
        return;
    }
    const std::string save = SaveDir();
    const std::string data = ParentDir(save);
    const std::string serverSave = JoinPath(data, "server-save");
    const std::string exe = JoinPath(JoinPath(data, "build-server"), kServerExe);
    const std::string logs = JoinPath(data, "logs");
    const std::string logPath = JoinPath(logs, "server.log");
    MakeDir(logs);
    std::remove(JoinPath(logs, "server-1.log").c_str());
    std::rename(logPath.c_str(), JoinPath(logs, "server-1.log").c_str());
    if (g_name.empty() || g_passcode.empty())
    {
        SetErrorLocked("The server name or passcode is missing.");
        return;
    }
#ifdef _WIN32
    SECURITY_ATTRIBUTES sa;
    ZeroMemory(&sa, sizeof(sa));
    sa.nLength = sizeof(sa);
    sa.bInheritHandle = TRUE;
    HANDLE inRead = NULL, inWrite = NULL, outRead = NULL, outWrite = NULL, errRead = NULL, errWrite = NULL;
    if (!CreatePipe(&inRead, &inWrite, &sa, 0) || !CreatePipe(&outRead, &outWrite, &sa, 0) ||
        !CreatePipe(&errRead, &errWrite, &sa, 0))
    {
        if (inRead) CloseHandle(inRead);
        if (inWrite) CloseHandle(inWrite);
        if (outRead) CloseHandle(outRead);
        if (outWrite) CloseHandle(outWrite);
        if (errRead) CloseHandle(errRead);
        if (errWrite) CloseHandle(errWrite);
        SetErrorLocked("Cannot make the server's pipes.");
        return;
    }
    SetHandleInformation(inWrite, HANDLE_FLAG_INHERIT, 0);
    SetHandleInformation(outRead, HANDLE_FLAG_INHERIT, 0);
    SetHandleInformation(errRead, HANDLE_FLAG_INHERIT, 0);
    std::vector<wchar_t> envBlock = BuildEnvBlock(data, serverSave, g_name, g_passcode, logPath);
    std::wstring exeW = WideFromUtf8(exe);
    std::wstring cmd = L"\"" + exeW + L"\"";
    std::wstring cwdW = WideFromUtf8(data);
    STARTUPINFOW si;
    ZeroMemory(&si, sizeof(si));
    si.cb = sizeof(si);
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = inRead;
    si.hStdOutput = outWrite;
    si.hStdError = errWrite;
    PROCESS_INFORMATION pi;
    ZeroMemory(&pi, sizeof(pi));
    const BOOL ok = CreateProcessW(exeW.c_str(), &cmd[0], NULL, NULL, TRUE, CREATE_NO_WINDOW, &envBlock[0],
                                   cwdW.c_str(), &si, &pi);
    CloseHandle(inRead);
    CloseHandle(outWrite);
    CloseHandle(errWrite);
    if (!ok)
    {
        const DWORD err = GetLastError();
        CloseHandle(inWrite);
        CloseHandle(outRead);
        CloseHandle(errRead);
        char text[128];
        snprintf(text, sizeof text, "Cannot start the server (Windows error %lu).", static_cast<unsigned long>(err));
        SetErrorLocked(text);
        return;
    }
    CloseHandle(pi.hThread);
    g_process = pi.hProcess;
    g_inWrite = inWrite;
    g_outRead = outRead;
    g_errRead = errRead;
    g_childRunning = true;
    g_outThread = std::thread(ReadPipeWin, g_outRead);
    g_errThread = std::thread(ReadPipeWin, g_errRead);
#else
    int inPipe[2] = {-1, -1};
    int outPipe[2] = {-1, -1};
    int errPipe[2] = {-1, -1};
    if (pipe(inPipe) != 0 || pipe(outPipe) != 0 || pipe(errPipe) != 0)
    {
        if (inPipe[0] >= 0) close(inPipe[0]);
        if (inPipe[1] >= 0) close(inPipe[1]);
        if (outPipe[0] >= 0) close(outPipe[0]);
        if (outPipe[1] >= 0) close(outPipe[1]);
        if (errPipe[0] >= 0) close(errPipe[0]);
        if (errPipe[1] >= 0) close(errPipe[1]);
        SetErrorLocked("Cannot make the server's pipes.");
        return;
    }
    for (int i = 0; i < 2; ++i)
    {
        fcntl(inPipe[i], F_SETFD, FD_CLOEXEC);
        fcntl(outPipe[i], F_SETFD, FD_CLOEXEC);
        fcntl(errPipe[i], F_SETFD, FD_CLOEXEC);
    }
    posix_spawn_file_actions_t actions;
    posix_spawn_file_actions_init(&actions);
    posix_spawn_file_actions_adddup2(&actions, inPipe[0], STDIN_FILENO);
    posix_spawn_file_actions_adddup2(&actions, outPipe[1], STDOUT_FILENO);
    posix_spawn_file_actions_adddup2(&actions, errPipe[1], STDERR_FILENO);
#if defined(__GLIBC__) && (__GLIBC__ > 2 || (__GLIBC__ == 2 && __GLIBC_MINOR__ >= 34))
    posix_spawn_file_actions_addclosefrom_np(&actions, 3);
#endif
    std::vector<std::string> envList = BuildEnvList(data, serverSave, g_name, g_passcode, logPath);
    std::vector<char *> envp;
    for (size_t i = 0; i < envList.size(); ++i)
    {
        envp.push_back(const_cast<char *>(envList[i].c_str()));
    }
    envp.push_back(NULL);
    char * argv[] = {const_cast<char *>(exe.c_str()), NULL};
    pid_t pid = -1;
    const int rc = posix_spawn(&pid, exe.c_str(), &actions, NULL, argv, &envp[0]);
    posix_spawn_file_actions_destroy(&actions);
    if (rc != 0)
    {
        close(inPipe[0]);
        close(inPipe[1]);
        close(outPipe[0]);
        close(outPipe[1]);
        close(errPipe[0]);
        close(errPipe[1]);
        SetErrorLocked("Cannot start the server: " + std::string(strerror(rc)));
        return;
    }
    close(inPipe[0]);
    close(outPipe[1]);
    close(errPipe[1]);
    g_pid = pid;
    g_inWrite = inPipe[1];
    g_outRead = outPipe[0];
    g_errRead = errPipe[0];
    g_childRunning = true;
    g_outThread = std::thread(ReadPipePosix, g_outRead);
    g_errThread = std::thread(ReadPipePosix, g_errRead);
#endif
}

void CleanupHandlesLocked()
{
#ifdef _WIN32
    if (g_process)
    {
        CloseHandle(g_process);
        g_process = NULL;
    }
    if (g_inWrite)
    {
        CloseHandle(g_inWrite);
        g_inWrite = NULL;
    }
    if (g_outRead)
    {
        CloseHandle(g_outRead);
        g_outRead = NULL;
    }
    if (g_errRead)
    {
        CloseHandle(g_errRead);
        g_errRead = NULL;
    }
#else
    if (g_inWrite >= 0)
    {
        close(g_inWrite);
        g_inWrite = -1;
    }
    if (g_outRead >= 0)
    {
        close(g_outRead);
        g_outRead = -1;
    }
    if (g_errRead >= 0)
    {
        close(g_errRead);
        g_errRead = -1;
    }
    g_pid = -1;
#endif
}

void RegisterQuitLocked()
{
    if (!g_quitRegistered)
    {
        g_quitRegistered = true;
        d3_at_quit(D3HostServerShutdown);
        atexit(D3HostServerShutdown);
    }
}

}  // namespace

extern "C" int D3HostServerStart(int controllerIndex)
{
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_state == D3_HOST_SERVER_STARTING || g_state == D3_HOST_SERVER_READY ||
            g_state == D3_HOST_SERVER_STOPPING)
        {
            return 0;
        }
    }
    D3HostServerStop();
    const std::string save = SaveDir();
    if (save.empty())
    {
        SetError("Cannot find the save folder.");
        return 0;
    }
    const std::string data = ParentDir(save);
    const std::string serverSave = JoinPath(data, "server-save");
    const std::string exe = JoinPath(JoinPath(data, "build-server"), kServerExe);
    const std::string stamp = JoinPath(data, "built-server.txt");
    if (!FileExists(exe) || !FileExists(stamp) || !DirExists(serverSave))
    {
        SetError("The server is not set up. Run Host Server setup again, then try again.");
        return 0;
    }
    std::string name;
    std::string passcode;
    ReadFirstLine(JoinPath(serverSave, "server-name.txt"), &name);
    ReadFirstLine(JoinPath(serverSave, "passcode.txt"), &passcode);
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_controller = controllerIndex;
        g_generation++;
        g_error.clear();
        g_router.clear();
        g_publicAddress.clear();
        g_localAddress.clear();
        g_fingerprint.clear();
        g_publicKey.clear();
        g_joinCode.clear();
        g_sessionStarted = false;
        g_sessionRetryAt = std::chrono::steady_clock::now();
        g_routerDone = false;
        g_port = 0;
        g_name = name;
        g_passcode = passcode;
        g_state = D3_HOST_SERVER_STARTING;
        RegisterQuitLocked();
    }
    if (name.empty())
    {
        if (!D3TextPromptShow(controllerIndex, "Server name",
                              "Type the name players see in their list of games.", "Diablo Server", 32, false,
                              OnNamePrompt))
        {
            SetError("Cannot show the server name dialog now.");
            return 0;
        }
        return 1;
    }
    if (passcode.empty())
    {
        if (!D3TextPromptShow(controllerIndex, "Passcode",
                              "Choose a passcode players must type to join. Share it only with them.", "", 64, true,
                              OnPasscodePrompt))
        {
            SetError("Cannot show the passcode dialog now.");
            return 0;
        }
        return 1;
    }
    StartChild();
    std::lock_guard<std::mutex> lock(g_lock);
    return g_state == D3_HOST_SERVER_ERROR ? 0 : 1;
}

extern "C" int D3HostServerEdit(int controllerIndex, const char * name, const char * passcode, char * szError, int nErrorSize)
{
    if (szError && nErrorSize > 0)
    {
        szError[0] = 0;
    }
    auto fail = [&](const std::string & why)
    {
        if (szError && nErrorSize > 0)
        {
            std::snprintf(szError, static_cast<size_t>(nErrorSize), "%s", why.c_str());
        }
        return 0;
    };
    const std::string newName = CleanText(name, 32);
    const std::string editedPasscode = CleanText(passcode, 64);
    if (newName.empty())
    {
        return fail("A server name is needed.");
    }
    std::string oldName;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_state != D3_HOST_SERVER_READY || !g_childRunning)
        {
            return fail("The server is not ready.");
        }
        const bool nameChanged = newName != g_name;
        const bool passcodeChanged = !editedPasscode.empty() && editedPasscode != g_passcode;
        if (!passcodeChanged)
        {
            if (g_passcode.empty())
            {
                return fail("A passcode is needed.");
            }
        }
        if (!nameChanged && !passcodeChanged)
        {
            return 1;
        }
        oldName = g_name;
        const std::string serverSave = JoinPath(ParentDir(SaveDir()), "server-save");
        if (nameChanged && !WriteTextFile(JoinPath(serverSave, "server-name.txt"), newName, false))
        {
            return fail("Cannot save the server name.");
        }
        if (passcodeChanged && !WriteTextFile(JoinPath(serverSave, "passcode.txt"), editedPasscode, true))
        {
            if (nameChanged)
            {
                WriteTextFile(JoinPath(serverSave, "server-name.txt"), oldName, false);
            }
            return fail("Cannot save the passcode.");
        }
    }
    D3HostServerStop();
    std::string why;
    if (!D3HostServerStart(controllerIndex))
    {
        std::lock_guard<std::mutex> lock(g_lock);
        why = g_error.empty() ? std::string("The server did not start.") : g_error;
    }
    else
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_state == D3_HOST_SERVER_ERROR && !g_error.empty())
        {
            why = g_error;
        }
    }
    return why.empty() ? 1 : fail(why);
}

extern "C" void D3HostServerStop()
{
    d3_host_session_stop();
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_sessionStarted = false;
        g_routerDone = false;
        g_joinCode.clear();
    }
    bool wasRunning = false;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_state == D3_HOST_SERVER_STARTING && !g_childRunning)
        {
            g_generation++;
            g_state = D3_HOST_SERVER_OFF;
            g_error.clear();
            return;
        }
#ifdef _WIN32
        const bool hasChild = g_childRunning || g_process != NULL;
#else
        const bool hasChild = g_childRunning || g_pid > 0;
#endif
        if (!hasChild)
        {
            g_generation++;
            g_state = D3_HOST_SERVER_OFF;
            g_error.clear();
            return;
        }
        wasRunning = g_childRunning;
        g_generation++;
        g_state = wasRunning ? D3_HOST_SERVER_STOPPING : D3_HOST_SERVER_OFF;
    }
#ifdef _WIN32
    HANDLE inWrite = NULL;
    HANDLE process = NULL;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        inWrite = g_inWrite;
        g_inWrite = NULL;
        process = g_process;
    }
    if (wasRunning && inWrite)
    {
        DWORD written = 0;
        WriteFile(inWrite, "stop\n", 5, &written, NULL);
    }
    if (inWrite)
    {
        CloseHandle(inWrite);
    }
    if (wasRunning && process)
    {
        if (WaitForSingleObject(process, 10000) == WAIT_TIMEOUT)
        {
            TerminateProcess(process, 1);
            WaitForSingleObject(process, 5000);
        }
    }
    std::thread outThread;
    std::thread errThread;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_childRunning = false;
        outThread = std::move(g_outThread);
        errThread = std::move(g_errThread);
    }
    if (outThread.joinable())
    {
        outThread.join();
    }
    if (errThread.joinable())
    {
        errThread.join();
    }
    {
        std::lock_guard<std::mutex> lock(g_lock);
        CleanupHandlesLocked();
        g_state = D3_HOST_SERVER_OFF;
        g_error.clear();
        g_publicAddress.clear();
        g_localAddress.clear();
        g_fingerprint.clear();
        g_publicKey.clear();
        g_router.clear();
        g_port = 0;
        g_joinPending = false;
    }
#else
    int inWrite = -1;
    pid_t pid = -1;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        inWrite = g_inWrite;
        g_inWrite = -1;
        pid = g_pid;
    }
    if (wasRunning && inWrite >= 0)
    {
        WriteNoSigpipe(inWrite, "stop\n", 5);
    }
    if (inWrite >= 0)
    {
        close(inWrite);
    }
    bool exited = !wasRunning;
    if (wasRunning && pid > 0)
    {
        const std::chrono::steady_clock::time_point end =
            std::chrono::steady_clock::now() + std::chrono::seconds(10);
        for (;;)
        {
            int status = 0;
            const pid_t got = waitpid(pid, &status, WNOHANG);
            if (got == pid || (got < 0 && errno == ECHILD))
            {
                exited = true;
                break;
            }
            if (std::chrono::steady_clock::now() >= end)
            {
                break;
            }
            std::this_thread::sleep_for(std::chrono::milliseconds(50));
        }
        if (!exited)
        {
            kill(pid, SIGTERM);
            const std::chrono::steady_clock::time_point end2 =
                std::chrono::steady_clock::now() + std::chrono::seconds(2);
            while (std::chrono::steady_clock::now() < end2)
            {
                int status = 0;
                const pid_t got = waitpid(pid, &status, WNOHANG);
                if (got == pid || (got < 0 && errno == ECHILD))
                {
                    exited = true;
                    break;
                }
                std::this_thread::sleep_for(std::chrono::milliseconds(50));
            }
        }
        if (!exited)
        {
            kill(pid, SIGKILL);
            int status = 0;
            waitpid(pid, &status, 0);
        }
    }
    std::thread outThread;
    std::thread errThread;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_childRunning = false;
        outThread = std::move(g_outThread);
        errThread = std::move(g_errThread);
    }
    if (outThread.joinable())
    {
        outThread.join();
    }
    if (errThread.joinable())
    {
        errThread.join();
    }
    {
        std::lock_guard<std::mutex> lock(g_lock);
        CleanupHandlesLocked();
        g_state = D3_HOST_SERVER_OFF;
        g_error.clear();
        g_publicAddress.clear();
        g_localAddress.clear();
        g_fingerprint.clear();
        g_publicKey.clear();
        g_router.clear();
        g_port = 0;
        g_joinPending = false;
    }
#endif
    d3_host_session_stop();
}

extern "C" void D3HostServerPoll()
{
    bool joinPending = false;
    std::string joinServer;
    std::string joinPasscode;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        joinPending = g_joinPending;
        joinServer = g_joinServer;
        joinPasscode = g_joinPasscode;
    }
    if (joinPending)
    {
        d3_online_result result;
        memset(&result, 0, sizeof result);
        if (d3_online_check_poll(&result))
        {
            if (result.status == D3_ONLINE_OK)
            {
                d3_online_select(joinServer.c_str(), joinPasscode.c_str());
                D3OnlineUseLocalCommunication();
                std::lock_guard<std::mutex> lock(g_lock);
                g_joinPending = false;
                g_error.clear();
            }
            else
            {
                std::lock_guard<std::mutex> lock(g_lock);
                g_joinPending = false;
                g_error = result.message[0] ? result.message : "Cannot join the server.";
            }
        }
    }
    bool exited = false;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (!g_childRunning)
        {
            return;
        }
#ifdef _WIN32
        if (g_process && WaitForSingleObject(g_process, 0) == WAIT_OBJECT_0)
        {
            exited = true;
        }
#else
        if (g_pid > 0)
        {
            int status = 0;
            const pid_t got = waitpid(g_pid, &status, WNOHANG);
            if (got == g_pid || (got < 0 && errno == ECHILD))
            {
                exited = true;
            }
        }
#endif
        if (exited)
        {
            g_childRunning = false;
            if (g_state == D3_HOST_SERVER_READY || g_state == D3_HOST_SERVER_STARTING)
            {
                SetErrorLocked("The server stopped.");
            }
            else if (g_state == D3_HOST_SERVER_STOPPING)
            {
                g_state = D3_HOST_SERVER_OFF;
            }
        }
    }
    if (exited)
    {
        d3_host_session_stop();
        std::lock_guard<std::mutex> lock(g_lock);
        g_sessionStarted = false;
        g_routerDone = false;
        g_joinCode.clear();
    }
    bool retry = false;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_state == D3_HOST_SERVER_READY && g_childRunning)
        {
            if (g_sessionStarted && !d3_host_session_active())
            {
                g_sessionStarted = false;
                g_joinCode.clear();
                if (d3_host_session_configured())
                {
                    g_sessionRetryAt = std::chrono::steady_clock::now() + std::chrono::seconds(3);
                    fprintf(stderr, "host: bot session ended; will try to register again\n");
                }
            }
            if (!g_sessionStarted && !g_sessionRetryRunning && d3_host_session_configured() &&
                std::chrono::steady_clock::now() >= g_sessionRetryAt)
            {
                g_sessionRetryRunning = true;
                retry = true;
            }
        }
    }
    if (retry)
    {
        std::thread([] {
            MaybeStartHostSession();
            std::lock_guard<std::mutex> lock(g_lock);
            g_sessionRetryRunning = false;
            if (!g_sessionStarted)
            {
                g_sessionRetryAt = std::chrono::steady_clock::now() + std::chrono::seconds(5);
            }
        }).detach();
    }
}

extern "C" int D3HostServerStatus(struct D3HostServerInfo * out)
{
    if (!out)
    {
        return 0;
    }
    memset(out, 0, sizeof *out);
    std::lock_guard<std::mutex> lock(g_lock);
    out->state = g_state;
    out->port = g_port;
    CopyTo(out->name, sizeof out->name, g_name);
    CopyTo(out->publicAddress, sizeof out->publicAddress, g_publicAddress);
    CopyTo(out->localAddress, sizeof out->localAddress, g_localAddress);
    CopyTo(out->fingerprint, sizeof out->fingerprint, g_fingerprint);
    CopyTo(out->passcode, sizeof out->passcode, g_passcode);
    CopyTo(out->joinCode, sizeof out->joinCode, g_joinCode);
    CopyTo(out->router, sizeof out->router, g_router);
    CopyTo(out->error, sizeof out->error, g_error);
    return 1;
}

extern "C" void D3HostServerShutdown()
{
    D3HostServerStop();
    std::lock_guard<std::mutex> lock(g_lock);
    CleanupHandlesLocked();
    g_state = D3_HOST_SERVER_OFF;
}

extern "C" int D3HostServerJoin(int controllerIndex)
{
    (void)controllerIndex;
    std::string server;
    std::string passcode;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        if (g_state != D3_HOST_SERVER_READY || g_port <= 0 || g_publicKey.empty() || g_passcode.empty())
        {
            g_error = "The server is not ready.";
            return 0;
        }
        char portText[16];
        snprintf(portText, sizeof portText, "%d", g_port);
        server = std::string("127.0.0.1:") + portText + "#" + g_publicKey;
        passcode = g_passcode;
        g_error.clear();
    }
    if (!d3_online_check_start(server.c_str(), passcode.c_str()))
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_error = "Another connection check is running.";
        return 0;
    }
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_joinPending = true;
        g_joinServer = server;
        g_joinPasscode = passcode;
    }
    return 1;
}
