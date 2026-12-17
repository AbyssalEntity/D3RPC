#include "presence_activity.h"
#include "../compat/d3_mod_settings.h"
#include "sheet_post.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include <atomic>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <string>
#include <thread>

#if defined(__ANDROID__) || defined(D3_IOS) || defined(D3_HEADLESS_HOST) || defined(D3_DEDICATED_PROBE)
#define D3_NO_DISCORD 1
#endif

#ifndef D3_DISCORD_IDLE_SECONDS
#define D3_DISCORD_IDLE_SECONDS 15
#endif

#ifndef D3_DISCORD_SEND_SECONDS
#define D3_DISCORD_SEND_SECONDS 15
#endif

#ifndef D3_DISCORD_RECHECK_SECONDS
#define D3_DISCORD_RECHECK_SECONDS 900
#endif

#ifndef D3_DISCORD_RETRY_SECONDS
#define D3_DISCORD_RETRY_SECONDS 15
#endif

#ifndef D3_NO_DISCORD
#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/un.h>
#include <unistd.h>
#endif
#endif

namespace {

#ifndef D3_NO_DISCORD

std::mutex & g_mutex = *new std::mutex;
std::condition_variable & g_wake = *new std::condition_variable;
std::string g_wanted;
bool g_started;
std::atomic<long long> g_since{0};

std::string Escape(const char * s);

std::string ButtonJson(const char * sSetting, const char * sName, bool * bTold)
{
    const std::string text = sSetting ? sSetting : "";
    if (text.empty())
    {
        return "";
    }
    auto trim = [](std::string s) {
        const char * ws = " \t\r\n";
        const size_t a = s.find_first_not_of(ws);
        if (a == std::string::npos)
        {
            return std::string();
        }
        const size_t b = s.find_last_not_of(ws);
        return s.substr(a, b - a + 1);
    };
    const size_t bar = text.find('|');
    const std::string label = bar == std::string::npos ? std::string() : trim(text.substr(0, bar));
    const std::string url = bar == std::string::npos ? std::string() : trim(text.substr(bar + 1));
    bool ok = !label.empty() && label.size() <= 32 && url.size() > 8 && url.size() <= 512 &&
              url.compare(0, 8, "https://") == 0;
    for (size_t i = 0; ok && i < label.size(); i++)
    {
        const unsigned char c = static_cast<unsigned char>(label[i]);
        if (c < 0x20 || c == 0x7f)
        {
            ok = false;
        }
    }
    for (size_t i = 0; ok && i < url.size(); i++)
    {
        const unsigned char c = static_cast<unsigned char>(url[i]);
        if (c <= 0x20 || c == 0x7f || c == '"' || c == '\\')
        {
            ok = false;
        }
    }
    if (!ok)
    {
        if (!*bTold)
        {
            *bTold = true;
            fprintf(stderr, "discord: %s must be \"Label | https://url\" (label 1..32 bytes, "
                    "https URL at most 512 bytes); no button from it\n", sName);
        }
        return "";
    }
    return "{\"label\":\"" + Escape(label.c_str()) + "\",\"url\":\"" + Escape(url.c_str()) + "\"}";
}

std::string Escape(const char * s)
{
    std::string out;
    for (; s && *s; s++)
    {
        const unsigned char c = static_cast<unsigned char>(*s);
        if (c == '"' || c == '\\')
        {
            out += '\\';
            out += static_cast<char>(c);
        }
        else if (c < 0x20)
        {
            char hex[8];
            snprintf(hex, sizeof hex, "\\u%04x", c);
            out += hex;
        }
        else
        {
            out += static_cast<char>(c);
        }
    }
    return out;
}

enum ConnectFailure
{
    kConnectedOk = 0,
    kNoSocket,
    kRefused,
    kTaken,
    kEmpty,
    kClosedByDiscord,
};

void LogConnectFailure(int reason, const std::string & reply)
{
    switch (reason)
    {
    case kNoSocket:
        fputs("discord: cannot connect: no Discord socket found (is Discord open?); trying again every 15 seconds\n", stderr);
        break;
    case kRefused:
        fputs("discord: cannot connect: the Discord socket refused the connection (stale socket file); quit and reopen Discord; trying again every 15 seconds\n", stderr);
        break;
    case kTaken:
        fputs("discord: cannot connect: the Discord socket is taken or busy (another program may hold it); restart Discord; trying again every 15 seconds\n", stderr);
        break;
    case kEmpty:
        fputs("discord: cannot connect: the Discord socket gave no answer (empty reply); restart Discord; trying again every 15 seconds\n", stderr);
        break;
    default:
    {
        std::string text = reply;
        if (text.size() > 200)
        {
            text.resize(200);
        }
        for (char & ch : text)
        {
            if (static_cast<unsigned char>(ch) < 0x20 || ch == 0x7f)
            {
                ch = ' ';
            }
        }
        fprintf(stderr, "discord: cannot connect: Discord closed the handshake: %s; check discord_app and restart Discord; trying again every 15 seconds\n",
                text.c_str());
        break;
    }
    }
}

#ifdef _WIN32

#ifndef D3_DISCORD_PIPE_FIRST
#define D3_DISCORD_PIPE_FIRST 0
#endif

using Connection = HANDLE;
const Connection kNone = INVALID_HANDLE_VALUE;

HANDLE IoEvent()
{
    static HANDLE s_event = CreateEventW(NULL, TRUE, FALSE, NULL);
    return s_event;
}

bool WaitForIo(Connection c, OVERLAPPED & ov, DWORD ms)
{
    if (WaitForSingleObject(ov.hEvent, ms) == WAIT_OBJECT_0)
    {
        return true;
    }
    CancelIoEx(c, &ov);
    return false;
}

Connection Open(int & failure)
{
    failure = kNoSocket;
    bool sawTaken = false;

    const ULONGLONG deadline = GetTickCount64() + 2000;
    for (int i = D3_DISCORD_PIPE_FIRST; i < D3_DISCORD_PIPE_FIRST + 10; i++)
    {
        wchar_t name[64];
        swprintf(name, 64, L"\\\\.\\pipe\\discord-ipc-%d", i);
        for (;;)
        {
            HANDLE h = CreateFileW(name, GENERIC_READ | GENERIC_WRITE, 0, NULL, OPEN_EXISTING,
                                   FILE_FLAG_OVERLAPPED, NULL);
            if (h != INVALID_HANDLE_VALUE)
            {
                return h;
            }
            const DWORD err = GetLastError();
            if (err != ERROR_FILE_NOT_FOUND)
            {
                sawTaken = true;
            }
            if (err != ERROR_PIPE_BUSY || GetTickCount64() > deadline ||
                !WaitNamedPipeW(name, 200))
            {
                break;
            }
        }
    }
    if (sawTaken)
    {
        failure = kTaken;
    }
    return kNone;
}

bool WriteAll(Connection c, const void * data, size_t n)
{

    const char * p = static_cast<const char *>(data);
    while (n)
    {
        OVERLAPPED ov{};
        ov.hEvent = IoEvent();
        ResetEvent(ov.hEvent);
        if (!WriteFile(c, p, static_cast<DWORD>(n), NULL, &ov) && GetLastError() != ERROR_IO_PENDING)
        {
            return false;
        }
        if (!WaitForIo(c, ov, 5000))
        {
            return false;
        }
        DWORD sent = 0;
        if (!GetOverlappedResult(c, &ov, &sent, FALSE) || sent == 0)
        {
            return false;
        }
        p += sent;
        n -= sent;
    }
    return true;
}

bool ReadAll(Connection c, void * data, size_t n)
{

    char * p = static_cast<char *>(data);
    const ULONGLONG deadline = GetTickCount64() + 5000;
    while (n)
    {
        OVERLAPPED ov{};
        ov.hEvent = IoEvent();
        ResetEvent(ov.hEvent);
        if (!ReadFile(c, p, static_cast<DWORD>(n), NULL, &ov) && GetLastError() != ERROR_IO_PENDING)
        {
            return false;
        }
        const ULONGLONG now = GetTickCount64();
        if (now >= deadline || !WaitForIo(c, ov, static_cast<DWORD>(deadline - now)))
        {
            return false;
        }
        DWORD got = 0;
        if (!GetOverlappedResult(c, &ov, &got, FALSE) || got == 0)
        {
            return false;
        }
        p += got;
        n -= got;
    }
    return true;
}

void Close(Connection c)
{
    CloseHandle(c);
}

bool IdleWait(Connection c, bool & bReadable)
{
    DWORD available = 0;
    if (!PeekNamedPipe(c, NULL, 0, NULL, &available, NULL))
    {
        return false;
    }
    bReadable = available > 0;
    return true;
}
#else
using Connection = int;
const Connection kNone = -1;

Connection Open(int & failure)
{
    failure = kNoSocket;
    bool sawRefused = false;
    bool sawTaken = false;
    const char * vars[] = {"XDG_RUNTIME_DIR", "TMPDIR", "TMP", "TEMP"};
    std::string dirs[5];
    int count = 0;
    for (const char * var : vars)
    {
        const char * dir = getenv(var);
        if (dir && *dir)
        {
            dirs[count++] = dir;
        }
    }
    dirs[count++] = "/tmp";
    const char * subs[] = {"", "/app/com.discordapp.Discord", "/snap.discord"};
    for (int d = 0; d < count; d++)
    {
        for (const char * sub : subs)
        {
            for (int i = 0; i < 10; i++)
            {
                sockaddr_un address;
                memset(&address, 0, sizeof address);
                address.sun_family = AF_UNIX;
                int n = snprintf(address.sun_path, sizeof address.sun_path, "%s%s/discord-ipc-%d", dirs[d].c_str(), sub, i);
                if (n <= 0 || n >= static_cast<int>(sizeof address.sun_path))
                {
                    continue;
                }
                int s = socket(AF_UNIX, SOCK_STREAM, 0);
                if (s < 0)
                {
                    failure = kTaken;
                    return kNone;
                }
#ifdef SO_NOSIGPIPE
                int one = 1;
                setsockopt(s, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof one);
#endif

                const int flags = fcntl(s, F_GETFL, 0);
                bool connected = false;
                if (flags >= 0 && fcntl(s, F_SETFL, flags | O_NONBLOCK) == 0)
                {
                    const int nResult = connect(s, reinterpret_cast<sockaddr *>(&address), sizeof address);
                    if (nResult == 0)
                    {
                        connected = true;
                    }
                    else if (errno == EINPROGRESS || errno == EALREADY)
                    {
                        fd_set write;
                        FD_ZERO(&write);
                        FD_SET(s, &write);
                        struct timeval wait;
                        wait.tv_sec = 2;
                        wait.tv_usec = 0;
                        const int ready = select(s + 1, NULL, &write, NULL, &wait);
                        if (ready > 0)
                        {
                            int err = 0;
                            socklen_t len = sizeof err;
                            if (getsockopt(s, SOL_SOCKET, SO_ERROR, static_cast<void *>(&err), &len) == 0 && err == 0)
                            {
                                connected = true;
                            }
                            else if (err == ECONNREFUSED)
                            {
                                sawRefused = true;
                            }
                            else
                            {
                                sawTaken = true;
                            }
                        }
                        else
                        {
                            sawTaken = true;
                        }
                    }
                    else if (errno == ECONNREFUSED)
                    {
                        sawRefused = true;
                    }
                    else if (errno != ENOENT && errno != ENOTDIR)
                    {
                        sawTaken = true;
                    }
                    fcntl(s, F_SETFL, flags);
                }
                if (connected)
                {

                    struct timeval tv;
                    tv.tv_sec = 5;
                    tv.tv_usec = 0;
                    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
                    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
                    return s;
                }
                close(s);
            }
        }
    }
    failure = sawTaken ? kTaken : (sawRefused ? kRefused : kNoSocket);
    return kNone;
}

bool WriteAll(Connection c, const void * data, size_t n)
{
    const char * p = static_cast<const char *>(data);
    while (n)
    {
#ifdef MSG_NOSIGNAL
        ssize_t sent = send(c, p, n, MSG_NOSIGNAL);
#else
        ssize_t sent = send(c, p, n, 0);
#endif
        if (sent <= 0)
        {
            return false;
        }
        p += sent;
        n -= static_cast<size_t>(sent);
    }
    return true;
}

bool ReadAll(Connection c, void * data, size_t n)
{
    char * p = static_cast<char *>(data);
    while (n)
    {
        ssize_t got = recv(c, p, n, 0);
        if (got <= 0)
        {
            return false;
        }
        p += got;
        n -= static_cast<size_t>(got);
    }
    return true;
}

void Close(Connection c)
{
    close(c);
}

bool IdleWait(Connection c, bool & bReadable)
{
    struct pollfd pfd;
    pfd.fd = c;
    pfd.events = POLLIN;
    pfd.revents = 0;
    for (;;)
    {
        const int result = poll(&pfd, 1, 0);
        if (result < 0)
        {
            if (errno == EINTR)
            {
                continue;
            }
            return false;
        }
        if (result == 0)
        {
            bReadable = false;
            return true;
        }
        if (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))
        {
            return false;
        }
        bReadable = (pfd.revents & POLLIN) != 0;
        return true;
    }
}
#endif

bool Send(Connection c, uint32_t op, const std::string & json)
{
    unsigned char head[8];
    const uint32_t n = static_cast<uint32_t>(json.size());
    for (int i = 0; i < 4; i++)
    {
        head[i] = static_cast<unsigned char>(op >> (8 * i));
        head[4 + i] = static_cast<unsigned char>(n >> (8 * i));
    }
    return WriteAll(c, head, 8) && WriteAll(c, json.data(), json.size());
}

bool Receive(Connection c, uint32_t & op, std::string & json)
{
    unsigned char head[8];
    if (!ReadAll(c, head, 8))
    {
        return false;
    }
    op = head[0] | head[1] << 8 | head[2] << 16 | static_cast<uint32_t>(head[3]) << 24;
    const uint32_t n = head[4] | head[5] << 8 | head[6] << 16 | static_cast<uint32_t>(head[7]) << 24;
    if (n > (1u << 20))
    {
        return false;
    }
    json.assign(n, '\0');
    return n == 0 || ReadAll(c, &json[0], n);
}

bool ConnectionAlive(Connection c)
{
    for (;;)
    {
        bool bReadable = false;
        if (!IdleWait(c, bReadable))
        {
            return false;
        }
        if (!bReadable)
        {
            return true;
        }
        uint32_t op = 0;
        std::string json;
        if (!Receive(c, op, json) || op == 2)
        {
            return false;
        }
        if (op == 3 && !Send(c, 4, json))
        {
            return false;
        }
    }
}

void Run()
{
    Connection c = kNone;
    std::string sent;
    int nonce = 0;
    int toldFailure = -1;
    bool toldApp = false;
    auto lastSent = std::chrono::steady_clock::now() - std::chrono::seconds(D3_DISCORD_SEND_SECONDS);
    auto lastRecheck = std::chrono::steady_clock::now();
    for (;;)
    {
        std::string wanted;
        {
            std::unique_lock<std::mutex> lock(g_mutex);
            g_wake.wait_for(lock, std::chrono::seconds(D3_DISCORD_IDLE_SECONDS), [&] { return g_wanted != sent; });
            wanted = g_wanted;
        }
        std::string app = d3_mod_str("discord_app");
        bool appOk = !app.empty();
        for (char ch : app)
        {
            if (ch < '0' || ch > '9')
            {
                appOk = false;
            }
        }
        if (!appOk)
        {
            if (c != kNone)
            {
                Close(c);
                c = kNone;
                sent.clear();
            }
            if (!toldApp)
            {
                fputs("discord: discord_app is empty or not a number; waiting for a valid id\n", stderr);
                toldApp = true;
            }
            std::unique_lock<std::mutex> lock(g_mutex);
            g_wake.wait_for(lock, std::chrono::seconds(D3_DISCORD_RETRY_SECONDS));
            continue;
        }
        toldApp = false;
        if (c != kNone && wanted == sent && !ConnectionAlive(c))
        {

            fputs("discord: the connection closed; reconnecting\n", stderr);
            Close(c);
            c = kNone;
            sent.clear();
            d3_sheet(NULL);
            continue;
        }
        if (c != kNone && wanted != "null" &&
            std::chrono::steady_clock::now() - lastRecheck >= std::chrono::seconds(D3_DISCORD_RECHECK_SECONDS))
        {

            fputs("discord: rechecking for Discord\n", stderr);
            Close(c);
            c = kNone;
            sent.clear();
            lastRecheck = std::chrono::steady_clock::now();
            continue;
        }
        if (c == kNone)
        {
            if (wanted == "null")
            {
                sent = wanted;
                continue;
            }
            int failure = kConnectedOk;
            c = Open(failure);
            if (c == kNone)
            {
                if (failure != toldFailure)
                {
                    LogConnectFailure(failure, "");
                    toldFailure = failure;
                }
                std::unique_lock<std::mutex> lock(g_mutex);
                g_wake.wait_for(lock, std::chrono::seconds(D3_DISCORD_RETRY_SECONDS));
                continue;
            }
            uint32_t op = 0;
            std::string reply;
            const bool bSent = Send(c, 0, "{\"v\":1,\"client_id\":\"" + Escape(app.c_str()) + "\"}");
            const bool bGot = bSent && Receive(c, op, reply);
            if (!bGot || reply.empty() || op != 1)
            {
                const int handshakeFailure = (!bGot || reply.empty()) ? kEmpty : (op == 2 ? kClosedByDiscord : kTaken);
                if (handshakeFailure != toldFailure)
                {
                    LogConnectFailure(handshakeFailure, reply);
                    toldFailure = handshakeFailure;
                }
                Close(c);
                c = kNone;
                d3_sheet(NULL);
                std::unique_lock<std::mutex> lock(g_mutex);
                g_wake.wait_for(lock, std::chrono::seconds(D3_DISCORD_RETRY_SECONDS));
                continue;
            }
            d3_sheet_host::RememberUser(reply.c_str());
            fputs("discord: connected\n", stderr);
            toldFailure = -1;
            lastRecheck = std::chrono::steady_clock::now();
            sent.clear();
        }
        if (wanted == sent)
        {
            continue;
        }
#ifdef _WIN32
        const unsigned pid = static_cast<unsigned>(GetCurrentProcessId());
#else
        const unsigned pid = static_cast<unsigned>(getpid());
#endif
        char head[96];
        snprintf(head, sizeof head, "{\"cmd\":\"SET_ACTIVITY\",\"nonce\":\"%d\",\"args\":{\"pid\":%u,\"activity\":", ++nonce,
                 pid);

        const auto due = lastSent + std::chrono::seconds(D3_DISCORD_SEND_SECONDS);
        if (std::chrono::steady_clock::now() < due)
        {
            std::this_thread::sleep_until(due);
        }
        lastSent = std::chrono::steady_clock::now();
        uint32_t op = 0;
        std::string reply;
        if (!Send(c, 1, head + wanted + "}}") || !Receive(c, op, reply))
        {

            fputs("discord: the connection closed or Discord stopped answering; this update is "
                  "dropped, trying again in 15 seconds\n",
                  stderr);
            Close(c);
            c = kNone;
            sent.clear();
            d3_sheet(NULL);
            continue;
        }
        if (reply.find("\"evt\":\"ERROR\"") != std::string::npos)
        {
            fprintf(stderr, "discord: %s\n", reply.c_str());
            sent.clear();
            continue;
        }
        sent = wanted;
    }
}

#endif

}

extern "C" void d3_presence(const D3PresenceActivity * ptActivity)
{
#ifdef D3_NO_DISCORD
    (void)ptActivity;
#else
    const char * details = ptActivity ? ptActivity->szDetails : NULL;
    const char * state = ptActivity ? ptActivity->szState : NULL;
    const int party = ptActivity ? ptActivity->nParty : 0;
    const int partyMax = ptActivity ? ptActivity->nPartyMax : 0;
    const char * largeImage = ptActivity ? ptActivity->szLargeImage : NULL;
    const char * largeText = ptActivity ? ptActivity->szLargeText : NULL;
    const char * smallImage = ptActivity ? ptActivity->szSmallImage : NULL;
    const char * smallText = ptActivity ? ptActivity->szSmallText : NULL;
    std::string app = d3_mod_str("discord_app");
    if (app.empty())
    {
        return;
    }
    for (char ch : app)
    {
        if (ch < '0' || ch > '9')
        {
            static bool s_told;
            if (!s_told)
            {
                fprintf(stderr, "discord: discord_app \"%s\" isn't an application id (a number)\n", app.c_str());
                s_told = true;
            }
            return;
        }
    }
    if (!g_since)
    {
        g_since = static_cast<long long>(time(NULL));
    }
    std::string activity = "null";
    if (details)
    {
        activity = "{\"details\":\"" + Escape(details) + "\"";
        if (state && *state)
        {
            activity += ",\"state\":\"" + Escape(state) + "\"";
        }
        if (partyMax > 0 && party >= 0 && partyMax >= party)
        {

            activity += ",\"party\":{\"id\":\"d3\",\"size\":[" + std::to_string(party) + "," + std::to_string(partyMax) + "]}";
        }

        std::string assets;

        const char * image = largeImage && *largeImage ? largeImage : d3_mod_str("discord_image");
        if (*image)
        {
            assets += "\"large_image\":\"" + Escape(image) + "\"";
            if (largeText && *largeText)
            {
                assets += ",\"large_text\":\"" + Escape(largeText) + "\"";
            }
        }
        if (smallImage && *smallImage)
        {
            if (!assets.empty())
            {
                assets += ',';
            }
            assets += "\"small_image\":\"" + Escape(smallImage) + "\"";
            if (smallText && *smallText)
            {
                assets += ",\"small_text\":\"" + Escape(smallText) + "\"";
            }
        }
        if (!assets.empty())
        {
            activity += ",\"assets\":{" + assets + "}";
        }
        activity += ",\"timestamps\":{\"start\":" + std::to_string(g_since.load()) + "}";
        static bool s_toldButton1, s_toldButton2;
        const std::string button1 = ButtonJson(d3_mod_str("discord_button1"), "discord_button1", &s_toldButton1);
        const std::string button2 = ButtonJson(d3_mod_str("discord_button2"), "discord_button2", &s_toldButton2);
        if (!button1.empty() || !button2.empty())
        {
            activity += ",\"buttons\":[";
            if (!button1.empty())
            {
                activity += button1;
            }
            if (!button2.empty())
            {
                if (!button1.empty())
                {
                    activity += ',';
                }
                activity += button2;
            }
            activity += ']';
        }
        activity += '}';
    }
    std::lock_guard<std::mutex> lock(g_mutex);
    if (!g_started)
    {
        if (activity == "null")
        {
            return;
        }
        g_started = true;
        std::thread(Run).detach();
    }
    if (activity != g_wanted)
    {
        g_wanted = activity;
        g_wake.notify_all();
    }
#endif
}
