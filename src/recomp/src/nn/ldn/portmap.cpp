// Router port opening: UPnP first, then PCP and NAT-PMP on the default gateway
// (portmap.h, host-changes-plan.txt section 1). Plain UDP to the gateway on port 5351;
// nothing here talks to any other computer.
#include "portmap.h"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <ws2ipdef.h>
#include <windows.h>
#include <netioapi.h>
#include <iphlpapi.h>
typedef SOCKET RawSocket;
static const RawSocket kNoSocket = INVALID_SOCKET;
#define d3_close_socket closesocket
#else
#include <arpa/inet.h>
#include <errno.h>
#include <netinet/in.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>
#ifdef __APPLE__
#include <net/route.h>
#include <sys/sysctl.h>
#endif
#ifdef __linux__
#include <linux/netlink.h>
#include <linux/rtnetlink.h>
#endif
typedef int RawSocket;
static const RawSocket kNoSocket = -1;
#define d3_close_socket close
#endif

#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <random>
#include <string>
#include <thread>
#include <vector>

namespace d3portmap {

namespace {

typedef std::chrono::steady_clock Clock;

const uint16_t kPcpNatPmpPort = 5351;
const unsigned kDefaultLeaseS = 20 * 60;
const unsigned kNatPmpLeaseS = 7200;
const int kDefaultTimeoutMs = 1500;

bool EnsureSockets()
{
#ifdef _WIN32
    static bool started = [] {
        WSADATA data;
        return WSAStartup(MAKEWORD(2, 2), &data) == 0;
    }();
    return started;
#else
    return true;
#endif
}

void CloseSocket(RawSocket & s)
{
    if (s != kNoSocket)
    {
        d3_close_socket(s);
        s = kNoSocket;
    }
}

bool ParseIpv4(const std::string & text, in_addr * out)
{
    unsigned parts[4];
    char extra;
    if (sscanf(text.c_str(), "%u.%u.%u.%u%c", &parts[0], &parts[1], &parts[2], &parts[3], &extra) != 4)
    {
        return false;
    }
    uint32_t ip = 0;
    for (unsigned p : parts)
    {
        if (p > 255)
        {
            return false;
        }
        ip = ip << 8 | p;
    }
    out->s_addr = htonl(ip);
    return true;
}

std::string Ipv4Text(in_addr a)
{
    const uint32_t ip = ntohl(a.s_addr);
    char text[16];
    snprintf(text, sizeof(text), "%u.%u.%u.%u", ip >> 24, ip >> 16 & 255, ip >> 8 & 255, ip & 255);
    return text;
}

std::string EnvString(const char * name)
{
    const char * value = getenv(name);
    return value ? value : "";
}

long EnvInt(const char * name, long fallback)
{
    const char * value = getenv(name);
    if (!value || !*value)
    {
        return fallback;
    }
    char * end = nullptr;
    const long n = strtol(value, &end, 10);
    return end && *end == '\0' && n > 0 ? n : fallback;
}

int TimeoutMs()
{
    long t = EnvInt("D3_PORTMAP_TIMEOUT_MS", kDefaultTimeoutMs);
    if (t < 50)
    {
        t = 50;
    }
    if (t > 10000)
    {
        t = 10000;
    }
    return static_cast<int>(t);
}

unsigned LeaseSeconds()
{
    long t = EnvInt("D3_PORTMAP_LEASE_SECONDS", kDefaultLeaseS);
    if (t < 2)
    {
        t = 2;
    }
    if (t > 86400)
    {
        t = 86400;
    }
    return static_cast<unsigned>(t);
}

std::string PortName(const Port & p)
{
    return std::string(p.tcp ? "TCP " : "UDP ") + std::to_string(p.port);
}

bool WaitReadable(RawSocket s, int timeoutMs)
{
    fd_set set;
    FD_ZERO(&set);
    FD_SET(s, &set);
    timeval wait;
    wait.tv_sec = timeoutMs / 1000;
    wait.tv_usec = (timeoutMs % 1000) * 1000;
    const int n = select(static_cast<int>(s) + 1, &set, nullptr, nullptr, &wait);
    return n > 0 && FD_ISSET(s, &set);
}

// Our IPv4 address on the interface that reaches the gateway.
std::string LocalAddressFor(const std::string & gateway, uint16_t gatewayPort)
{
    if (!EnsureSockets())
    {
        return std::string();
    }
    in_addr toAddr;
    if (!ParseIpv4(gateway, &toAddr))
    {
        return std::string();
    }
    RawSocket s = socket(AF_INET, SOCK_DGRAM, 0);
    if (s == kNoSocket)
    {
        return std::string();
    }
    sockaddr_in to = {};
    to.sin_family = AF_INET;
    to.sin_port = htons(gatewayPort);
    to.sin_addr = toAddr;
    std::string result;
    if (connect(s, reinterpret_cast<sockaddr *>(&to), sizeof(to)) == 0)
    {
        sockaddr_in me = {};
        socklen_t length = sizeof(me);
        if (getsockname(s, reinterpret_cast<sockaddr *>(&me), &length) == 0 && me.sin_family == AF_INET)
        {
            result = Ipv4Text(me.sin_addr);
        }
    }
    CloseSocket(s);
    return result;
}

bool UdpExchange(const std::string & gateway, uint16_t gatewayPort, const std::string & localAddress,
                 const std::vector<uint8_t> & request, std::vector<uint8_t> & response, int timeoutMs,
                 std::string * why)
{
    response.clear();
    if (!EnsureSockets())
    {
        *why = "the network is not available";
        return false;
    }
    in_addr gatewayAddr;
    if (!ParseIpv4(gateway, &gatewayAddr))
    {
        *why = "bad gateway address";
        return false;
    }
    RawSocket s = socket(AF_INET, SOCK_DGRAM, 0);
    if (s == kNoSocket)
    {
        *why = "cannot open a UDP socket";
        return false;
    }
    sockaddr_in local = {};
    local.sin_family = AF_INET;
    local.sin_port = 0;
    local.sin_addr.s_addr = htonl(INADDR_ANY);
    if (!localAddress.empty() && !ParseIpv4(localAddress, &local.sin_addr))
    {
        CloseSocket(s);
        *why = "bad local address";
        return false;
    }
    if (bind(s, reinterpret_cast<sockaddr *>(&local), sizeof(local)) != 0)
    {
        CloseSocket(s);
        *why = "cannot bind the local address";
        return false;
    }
    sockaddr_in to = {};
    to.sin_family = AF_INET;
    to.sin_port = htons(gatewayPort);
    to.sin_addr = gatewayAddr;
    if (connect(s, reinterpret_cast<sockaddr *>(&to), sizeof(to)) != 0)
    {
        CloseSocket(s);
        *why = "cannot reach the gateway";
        return false;
    }
    const int sent = send(s, reinterpret_cast<const char *>(request.data()), static_cast<int>(request.size()), 0);
    if (sent != static_cast<int>(request.size()))
    {
        CloseSocket(s);
        *why = "cannot send to the gateway";
        return false;
    }
    if (!WaitReadable(s, timeoutMs))
    {
        CloseSocket(s);
        *why = "no answer";
        return false;
    }
    uint8_t buffer[512];
    const int n = recv(s, reinterpret_cast<char *>(buffer), sizeof(buffer), 0);
    CloseSocket(s);
    if (n <= 0)
    {
        *why = "no answer";
        return false;
    }
    response.assign(buffer, buffer + n);
    return true;
}

void Put16(std::vector<uint8_t> & bytes, uint16_t value)
{
    bytes.push_back(static_cast<uint8_t>(value >> 8));
    bytes.push_back(static_cast<uint8_t>(value & 255));
}

void Put32(std::vector<uint8_t> & bytes, uint32_t value)
{
    bytes.push_back(static_cast<uint8_t>(value >> 24));
    bytes.push_back(static_cast<uint8_t>(value >> 16 & 255));
    bytes.push_back(static_cast<uint8_t>(value >> 8 & 255));
    bytes.push_back(static_cast<uint8_t>(value & 255));
}

uint16_t Get16(const uint8_t * p)
{
    return static_cast<uint16_t>(p[0] << 8 | p[1]);
}

uint32_t Get32(const uint8_t * p)
{
    return static_cast<uint32_t>(p[0]) << 24 | static_cast<uint32_t>(p[1]) << 16 |
           static_cast<uint32_t>(p[2]) << 8 | static_cast<uint32_t>(p[3]);
}

void PutMappedIpv4(uint8_t out[16], in_addr address)
{
    memset(out, 0, 10);
    out[10] = 0xff;
    out[11] = 0xff;
    memcpy(out + 12, &address.s_addr, 4);
}

void MakeNonce(uint8_t nonce[12])
{
    static std::mutex lock;
    static std::random_device random;
    static uint64_t counter = 0;
    std::lock_guard<std::mutex> guard(lock);
    const uint64_t now = static_cast<uint64_t>(time(nullptr));
    const uint64_t count = ++counter;
    uint32_t words[3] = {random(), random(), random()};
    memcpy(nonce, words, 12);
    for (int i = 0; i < 12; ++i)
    {
        nonce[i] ^= static_cast<uint8_t>(now >> ((i % 8) * 8));
        nonce[i] ^= static_cast<uint8_t>(count >> ((i % 8) * 8));
    }
}

uint8_t ProtocolOf(const Port & p)
{
    return p.tcp ? 6 : 17;
}

std::vector<uint8_t> PcpRequest(const Port & port, uint16_t suggestedExternalPort, in_addr clientIp,
                                const uint8_t nonce[12], uint32_t lifetime)
{
    std::vector<uint8_t> bytes;
    bytes.push_back(2);       // version
    bytes.push_back(1);       // R=0, opcode MAP
    bytes.push_back(0);
    bytes.push_back(0);
    Put32(bytes, lifetime);
    uint8_t ip[16];
    PutMappedIpv4(ip, clientIp);
    bytes.insert(bytes.end(), ip, ip + 16);
    bytes.insert(bytes.end(), nonce, nonce + 12);
    bytes.push_back(ProtocolOf(port));
    bytes.push_back(0);
    bytes.push_back(0);
    bytes.push_back(0);
    Put16(bytes, port.port);
    Put16(bytes, suggestedExternalPort);
    in_addr any = {};
    PutMappedIpv4(ip, any);
    bytes.insert(bytes.end(), ip, ip + 16);
    return bytes;
}

std::vector<uint8_t> NatPmpRequest(const Port & port, uint16_t suggestedExternalPort, uint32_t lifetime)
{
    std::vector<uint8_t> bytes;
    bytes.push_back(0);       // version
    bytes.push_back(port.tcp ? 2 : 1);
    bytes.push_back(0);
    bytes.push_back(0);
    Put16(bytes, port.port);
    Put16(bytes, suggestedExternalPort);
    Put32(bytes, lifetime);
    return bytes;
}

}  // namespace

std::string DefaultGatewayIpv4()
{
#ifdef _WIN32
    HMODULE dll = LoadLibraryW(L"iphlpapi.dll");
    if (!dll)
    {
        return std::string();
    }
    typedef DWORD (WINAPI * GetIpForwardTable2Fn)(ADDRESS_FAMILY, PMIB_IPFORWARD_TABLE2 *);
    typedef VOID (WINAPI * FreeMibTableFn)(PVOID);
    GetIpForwardTable2Fn getTable = reinterpret_cast<GetIpForwardTable2Fn>(GetProcAddress(dll, "GetIpForwardTable2"));
    FreeMibTableFn freeTable = reinterpret_cast<FreeMibTableFn>(GetProcAddress(dll, "FreeMibTable"));
    std::string result;
    if (getTable && freeTable)
    {
        PMIB_IPFORWARD_TABLE2 table = nullptr;
        if (getTable(AF_INET, &table) == NO_ERROR && table)
        {
            for (ULONG i = 0; i < table->NumEntries; i++)
            {
                const MIB_IPFORWARD_ROW2 & row = table->Table[i];
                if (row.DestinationPrefix.PrefixLength == 0 && row.NextHop.si_family == AF_INET)
                {
                    result = Ipv4Text(row.NextHop.Ipv4.sin_addr);
                    break;
                }
            }
            freeTable(table);
        }
    }
    FreeLibrary(dll);
    return result;
#elif defined(__APPLE__)
    int mib[6] = {CTL_NET, PF_ROUTE, 0, AF_INET, NET_RT_FLAGS, RTF_GATEWAY};
    size_t length = 0;
    if (sysctl(mib, 6, nullptr, &length, nullptr, 0) != 0 || length == 0)
    {
        return std::string();
    }
    std::vector<char> buffer(length);
    if (sysctl(mib, 6, buffer.data(), &length, nullptr, 0) != 0)
    {
        return std::string();
    }
    for (char * p = buffer.data(); p + sizeof(rt_msghdr) <= buffer.data() + length;)
    {
        const rt_msghdr * header = reinterpret_cast<const rt_msghdr *>(p);
        if (header->rtm_msglen == 0)
        {
            break;
        }
        if ((header->rtm_flags & RTF_GATEWAY) && (header->rtm_addrs & RTA_DST) && (header->rtm_addrs & RTA_GATEWAY))
        {
            const sockaddr * sa = reinterpret_cast<const sockaddr *>(header + 1);
            const sockaddr * dst = nullptr;
            const sockaddr * gateway = nullptr;
            for (int i = 1; i < RTAX_MAX; i++)
            {
                if (header->rtm_addrs & (1 << i))
                {
                    if (i == RTAX_DST)
                    {
                        dst = sa;
                    }
                    if (i == RTAX_GATEWAY)
                    {
                        gateway = sa;
                    }
                    const size_t step = (static_cast<size_t>(sa->sa_len) + 3) & ~static_cast<size_t>(3);
                    sa = reinterpret_cast<const sockaddr *>(reinterpret_cast<const char *>(sa) + step);
                }
            }
            if (dst && gateway && dst->sa_family == AF_INET && gateway->sa_family == AF_INET)
            {
                const sockaddr_in * d = reinterpret_cast<const sockaddr_in *>(dst);
                const sockaddr_in * g = reinterpret_cast<const sockaddr_in *>(gateway);
                if (d->sin_addr.s_addr == 0)
                {
                    return Ipv4Text(g->sin_addr);
                }
            }
        }
        p += header->rtm_msglen;
    }
    return std::string();
#else
#ifdef __linux__
    {
        const int fd = socket(AF_NETLINK, SOCK_RAW, NETLINK_ROUTE);
        if (fd >= 0)
        {
            struct
            {
                nlmsghdr header;
                rtmsg route;
            } request = {};
            request.header.nlmsg_len = NLMSG_LENGTH(sizeof(rtmsg));
            request.header.nlmsg_type = RTM_GETROUTE;
            request.header.nlmsg_flags = NLM_F_REQUEST;
            request.header.nlmsg_seq = 1;
            request.route.rtm_family = AF_INET;
            request.route.rtm_dst_len = 0;
            if (send(fd, &request, request.header.nlmsg_len, 0) >= 0)
            {
                char buffer[4096];
                const ssize_t n = recv(fd, buffer, sizeof(buffer), 0);
                if (n > 0)
                {
                    const char * at = buffer;
                    unsigned int left = static_cast<unsigned int>(n);
                    while (left >= sizeof(nlmsghdr))
                    {
                        const nlmsghdr * header = reinterpret_cast<const nlmsghdr *>(at);
                        if (header->nlmsg_len < sizeof(nlmsghdr) || header->nlmsg_len > left)
                        {
                            break;
                        }
                        if (header->nlmsg_type == RTM_NEWROUTE)
                        {
                            const rtmsg * route = reinterpret_cast<const rtmsg *>(NLMSG_DATA(header));
                            if (route->rtm_family == AF_INET && route->rtm_dst_len == 0 && route->rtm_type == RTN_UNICAST)
                            {
                                int length = static_cast<int>(header->nlmsg_len) - NLMSG_LENGTH(sizeof(rtmsg));
                                for (rtattr * attr = RTM_RTA(const_cast<rtmsg *>(route)); RTA_OK(attr, length);
                                     attr = RTA_NEXT(attr, length))
                                {
                                    if (attr->rta_type == RTA_GATEWAY && RTA_PAYLOAD(attr) >= 4)
                                    {
                                        in_addr address;
                                        memcpy(&address.s_addr, RTA_DATA(attr), 4);
                                        close(fd);
                                        return Ipv4Text(address);
                                    }
                                }
                            }
                        }
                        const unsigned int step = NLMSG_ALIGN(header->nlmsg_len);
                        if (step == 0 || step > left)
                        {
                            break;
                        }
                        at += step;
                        left -= step;
                    }
                }
            }
            close(fd);
        }
    }
#endif
    FILE * f = fopen("/proc/net/route", "r");
    if (f)
    {
        char line[256];
        if (fgets(line, sizeof(line), f))
        {
            while (fgets(line, sizeof(line), f))
            {
                char iface[32];
                unsigned long destination = 0, gateway = 0, flags = 0;
                if (sscanf(line, "%31s %lx %lx %lx", iface, &destination, &gateway, &flags) == 4 &&
                    destination == 0 && (flags & 0x3) == 0x3 && gateway != 0)
                {
                    in_addr address;
                    address.s_addr = static_cast<uint32_t>(gateway);
                    fclose(f);
                    return Ipv4Text(address);
                }
            }
        }
        fclose(f);
    }
    return std::string();
#endif
}

MapResult PcpMapAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                   const std::string & localAddress, const std::string & description, unsigned lifetime,
                   const uint8_t * nonceArg)
{
    (void)description;
    MapResult result;
    const std::string local = localAddress.empty() ? LocalAddressFor(gateway, gatewayPort) : localAddress;
    in_addr clientIp;
    if (!ParseIpv4(local, &clientIp))
    {
        result.why = "no local IPv4 address";
        return result;
    }
    uint8_t nonce[12];
    if (nonceArg)
    {
        memcpy(nonce, nonceArg, 12);
    }
    else
    {
        MakeNonce(nonce);
    }
    memcpy(result.nonce, nonce, 12);
    const std::vector<uint8_t> request = PcpRequest(port, port.port, clientIp, nonce, lifetime);
    std::vector<uint8_t> reply;
    std::string why;
    if (!UdpExchange(gateway, gatewayPort, local, request, reply, TimeoutMs(), &why))
    {
        result.why = why;
        return result;
    }
    result.answered = true;
    if (reply.size() < 60 || reply[0] != 2 || (reply[1] & 0x80) == 0 || (reply[1] & 0x7f) != 1)
    {
        result.why = "bad PCP reply";
        return result;
    }
    const uint8_t code = reply[3];
    const uint32_t granted = Get32(reply.data() + 4);
    if (memcmp(reply.data() + 24, nonce, 12) != 0 || reply[36] != ProtocolOf(port) ||
        Get16(reply.data() + 40) != port.port)
    {
        result.why = "PCP reply does not match the request";
        return result;
    }
    const uint16_t assigned = Get16(reply.data() + 42);
    result.externalPort = assigned;
    result.lifetime = granted;
    if (code != 0)
    {
        result.why = "refused (code " + std::to_string(code) + ")";
        return result;
    }
    if (granted == 0)
    {
        result.why = "router granted no lifetime";
        return result;
    }
    if (assigned != port.port)
    {
        result.why = "router assigned external port " + std::to_string(assigned) + ", not " + std::to_string(port.port);
        PcpDeleteAt(gateway, gatewayPort, port, local, nonce);
        return result;
    }
    result.ok = true;
    return result;
}

bool PcpDeleteAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                 const std::string & localAddress, const uint8_t * nonceArg)
{
    const std::string local = localAddress.empty() ? LocalAddressFor(gateway, gatewayPort) : localAddress;
    in_addr clientIp;
    if (!ParseIpv4(local, &clientIp))
    {
        return false;
    }
    uint8_t generated[12];
    const uint8_t * nonce = nonceArg;
    if (!nonce)
    {
        MakeNonce(generated);
        nonce = generated;
    }
    const std::vector<uint8_t> request = PcpRequest(port, 0, clientIp, nonce, 0);
    std::vector<uint8_t> reply;
    std::string why;
    if (!UdpExchange(gateway, gatewayPort, local, request, reply, TimeoutMs(), &why))
    {
        return false;
    }
    if (reply.size() < 60 || reply[0] != 2 || (reply[1] & 0x80) == 0 || (reply[1] & 0x7f) != 1 ||
        memcmp(reply.data() + 24, nonce, 12) != 0 || reply[36] != ProtocolOf(port) ||
        Get16(reply.data() + 40) != port.port)
    {
        return false;
    }
    return reply[3] == 0;
}

MapResult NatPmpMapAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                      const std::string & localAddress, unsigned lifetime)
{
    MapResult result;
    const std::string local = localAddress.empty() ? LocalAddressFor(gateway, gatewayPort) : localAddress;
    in_addr clientIp;
    if (!ParseIpv4(local, &clientIp))
    {
        result.why = "no local IPv4 address";
        return result;
    }
    const uint32_t requested = lifetime ? lifetime : kNatPmpLeaseS;
    const std::vector<uint8_t> request = NatPmpRequest(port, port.port, requested);
    std::vector<uint8_t> reply;
    std::string why;
    if (!UdpExchange(gateway, gatewayPort, local, request, reply, TimeoutMs(), &why))
    {
        result.why = why;
        return result;
    }
    result.answered = true;
    if (reply.size() < 16 || reply[0] != 0 || reply[1] != (port.tcp ? 130 : 129))
    {
        result.why = "bad NAT-PMP reply";
        return result;
    }
    const uint16_t code = Get16(reply.data() + 2);
    const uint16_t internal = Get16(reply.data() + 8);
    const uint16_t assigned = Get16(reply.data() + 10);
    const uint32_t granted = std::min<uint32_t>(requested, Get32(reply.data() + 12));
    if (internal != port.port)
    {
        result.why = "NAT-PMP reply does not match the request";
        return result;
    }
    result.externalPort = assigned;
    result.lifetime = granted;
    if (code != 0)
    {
        result.why = "refused (code " + std::to_string(code) + ")";
        return result;
    }
    if (granted == 0)
    {
        result.why = "router granted no lifetime";
        return result;
    }
    if (assigned != port.port)
    {
        result.why = "router assigned external port " + std::to_string(assigned) + ", not " + std::to_string(port.port);
        NatPmpDeleteAt(gateway, gatewayPort, port, local);
        return result;
    }
    result.ok = true;
    return result;
}

bool NatPmpDeleteAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                    const std::string & localAddress)
{
    const std::string local = localAddress.empty() ? LocalAddressFor(gateway, gatewayPort) : localAddress;
    in_addr clientIp;
    if (!ParseIpv4(local, &clientIp))
    {
        return false;
    }
    const std::vector<uint8_t> request = NatPmpRequest(port, 0, 0);
    std::vector<uint8_t> reply;
    std::string why;
    if (!UdpExchange(gateway, gatewayPort, local, request, reply, TimeoutMs(), &why))
    {
        return false;
    }
    if (reply.size() < 16 || reply[0] != 0 || reply[1] != (port.tcp ? 130 : 129))
    {
        return false;
    }
    return Get16(reply.data() + 2) == 0;
}

namespace {

struct Mapping {
    Port port;
    enum Method { PCP, NATPMP } method;
    unsigned lifetime;
    Clock::time_point nextRenew;
    uint8_t nonce[12] = {};
};

std::mutex g_lock;
std::condition_variable g_wake;
std::thread * g_thread = nullptr;
bool g_stop = false;
volatile sig_atomic_t g_signal = 0;
std::mutex g_upnpCall;

bool g_caught = false;
#ifdef _WIN32
BOOL WINAPI OnConsoleClose(DWORD)
{
    Stop();
    Sleep(300);
    return FALSE;
}
#else
void OnSignal(int signal)
{
    g_signal = signal;
}
struct sigaction g_oldActions[3];
const int kSignals[3] = {SIGINT, SIGTERM, SIGHUP};
#endif

// Installs our handler only while PCP/NAT-PMP mappings exist. RestoreStop puts back
// whatever was there before (d3upnp's handler, or the default), so a later UPnP-only
// server still gets its own Ctrl-C handling.
void CatchStop()
{
    if (g_caught)
    {
        return;
    }
    g_caught = true;
#ifdef _WIN32
    SetConsoleCtrlHandler(OnConsoleClose, TRUE);
#else
    for (int i = 0; i < 3; i++)
    {
        struct sigaction action = {};
        action.sa_handler = OnSignal;
        sigemptyset(&action.sa_mask);
        sigaction(kSignals[i], &action, &g_oldActions[i]);
    }
#endif
}

void RestoreStop(bool forSignal)
{
    if (!g_caught)
    {
        return;
    }
    g_caught = false;
#ifdef _WIN32
    (void)forSignal;
    SetConsoleCtrlHandler(OnConsoleClose, FALSE);
#else
    for (int i = 0; i < 3; i++)
    {
        if (forSignal)
        {
            struct sigaction action = {};
            action.sa_handler = SIG_DFL;
            sigemptyset(&action.sa_mask);
            sigaction(kSignals[i], &action, nullptr);
        }
        else
        {
            sigaction(kSignals[i], &g_oldActions[i], nullptr);
        }
    }
#endif
}

struct UpnpCallbacks {
    std::mutex lock;
    std::condition_variable wake;
    bool answered = false;
    d3upnp::Outcome upnp;
    std::mutex stateLock;
    Outcome out;
    std::vector<Port> pcpPorts;
    bool ready = false;
    bool stopped = false;
    std::function<void(const Outcome &)> done;
};

void Run(std::vector<Port> ports, std::string description, std::function<void(const Outcome &)> done)
{
    if (g_stop)
    {
        return;
    }
    std::vector<Mapping> mine;
    // The UPnP thread keeps these callbacks after this thread returns: when UPnP mapped
    // every port, no PCP or NAT-PMP mapping keeps this thread running.
    auto state = std::make_shared<UpnpCallbacks>();
    state->done = done;
    auto onUpnp = [state](const d3upnp::Outcome & o) {
        bool first = false;
        {
            std::lock_guard<std::mutex> guard(state->lock);
            if (!state->answered)
            {
                state->upnp = o;
                state->answered = true;
                first = true;
                state->wake.notify_all();
            }
        }
        if (first || !state->done)
        {
            return;
        }
        Outcome merged;
        {
            std::lock_guard<std::mutex> guard(state->stateLock);
            if (!state->ready || state->stopped)
            {
                return;
            }
            merged = state->out;
            merged.mapped = o.mapped;
            for (const Port & p : state->pcpPorts)
            {
                bool present = false;
                for (const Port & m : merged.mapped)
                {
                    if (p.tcp == m.tcp && p.port == m.port)
                    {
                        present = true;
                        break;
                    }
                }
                if (!present)
                {
                    merged.mapped.push_back(p);
                }
            }
        }
        merged.failures = o.failures;
        merged.publicAddress = o.publicAddress;
        merged.publicIsPrivate = o.publicIsPrivate;
        if (!o.localAddress.empty())
        {
            merged.localAddress = o.localAddress;
        }
        state->done(merged);
    };
    {
        std::lock_guard<std::mutex> call(g_upnpCall);
        d3upnp::Start(ports, description, onUpnp, onUpnp);
    }
    d3upnp::Outcome upnp;
    {
        std::unique_lock<std::mutex> guard(state->lock);
        state->wake.wait(guard, [&] { return state->answered; });
        upnp = state->upnp;
    }
    if (g_stop || g_signal)
    {
        return;
    }

    Outcome out;
    out.found = upnp.found;
    out.router = upnp.router;
    out.mapped = upnp.mapped;
    out.failures = upnp.failures;
    out.publicAddress = upnp.publicAddress;
    out.publicIsPrivate = upnp.publicIsPrivate;
    out.localAddress = upnp.localAddress;

    std::string gateway = EnvString("D3_PORTMAP_GATEWAY");
    if (gateway.empty())
    {
        gateway = DefaultGatewayIpv4();
    }
    long gatewayPortValue = EnvInt("D3_PORTMAP_GATEWAY_PORT", kPcpNatPmpPort);
    if (gatewayPortValue < 1 || gatewayPortValue > 65535)
    {
        gatewayPortValue = kPcpNatPmpPort;
    }
    const uint16_t gatewayPort = static_cast<uint16_t>(gatewayPortValue);
    const unsigned lease = LeaseSeconds();
    const unsigned natLease = static_cast<unsigned>(std::max(2L, EnvInt("D3_PORTMAP_NATPMP_LIFETIME_SECONDS", kNatPmpLeaseS)));
    std::string local = gateway.empty() ? std::string() : LocalAddressFor(gateway, gatewayPort);
    if (local.empty())
    {
        local = upnp.localAddress;
    }
    bool answered = false;
    if (!gateway.empty() && !local.empty())
    {
        for (const Port & p : ports)
        {
            bool already = false;
            for (const Port & m : upnp.mapped)
            {
                if (m.tcp == p.tcp && m.port == p.port)
                {
                    already = true;
                }
            }
            if (already)
            {
                continue;
            }
            const MapResult pcp = PcpMapAt(gateway, gatewayPort, p, local, description, lease);
            answered = answered || pcp.answered;
            if (pcp.ok)
            {
                Mapping m = {};
                m.port = p;
                m.method = Mapping::PCP;
                memcpy(m.nonce, pcp.nonce, 12);
                m.lifetime = pcp.lifetime;
                const unsigned half = std::max(1u, pcp.lifetime / 2);
                m.nextRenew = Clock::now() + std::chrono::seconds(half);
                mine.push_back(m);
                out.mapped.push_back(p);
                continue;
            }
            const MapResult natpmp = NatPmpMapAt(gateway, gatewayPort, p, local, natLease);
            answered = answered || natpmp.answered;
            if (natpmp.ok)
            {
                Mapping m = {};
                m.port = p;
                m.method = Mapping::NATPMP;
                m.lifetime = natpmp.lifetime;
                const unsigned half = std::max(1u, natpmp.lifetime / 2);
                m.nextRenew = Clock::now() + std::chrono::seconds(half);
                mine.push_back(m);
                out.mapped.push_back(p);
                continue;
            }
            const std::string why = PortName(p) + ": PCP " + pcp.why + "; NAT-PMP " + natpmp.why;
            out.failures += (out.failures.empty() ? "" : "; ") + why;
        }
    }
    if (!upnp.found && (answered || !mine.empty()))
    {
        out.found = true;
        out.router = gateway;
        out.localAddress = local;
    }

    std::vector<Port> pcpPorts;
    for (const Mapping & m : mine)
    {
        pcpPorts.push_back(m.port);
    }
    {
        std::lock_guard<std::mutex> guard(state->stateLock);
        state->out = out;
        state->pcpPorts = pcpPorts;
        state->ready = true;
    }
    if (!g_stop && !g_signal && state->done)
    {
        state->done(out);
    }
    if (mine.empty())
    {
        // UPnP keeps renewing on its own thread; wait here so Stop() closes the callbacks
        // before the UPnP thread is stopped.
        std::unique_lock<std::mutex> lock(g_lock);
        g_wake.wait(lock, [] { return g_stop || g_signal; });
        lock.unlock();
        {
            std::lock_guard<std::mutex> guard(state->stateLock);
            state->stopped = true;
        }
        return;
    }
    CatchStop();
    int renewFailures = 0;
    while (!g_stop && !g_signal)
    {
        const Clock::time_point now = Clock::now();
        Clock::time_point next = now + std::chrono::seconds(1);
        for (const Mapping & m : mine)
        {
            if (m.nextRenew < next)
            {
                next = m.nextRenew;
            }
        }
        {
            std::unique_lock<std::mutex> lock(g_lock);
            g_wake.wait_until(lock, next, [] { return g_stop || g_signal; });
        }
        if (g_stop || g_signal)
        {
            break;
        }
        const Clock::time_point after = Clock::now();
        for (Mapping & m : mine)
        {
            if (after < m.nextRenew)
            {
                continue;
            }
            const MapResult r = m.method == Mapping::PCP
                                    ? PcpMapAt(gateway, gatewayPort, m.port, local, description, lease, m.nonce)
                                    : NatPmpMapAt(gateway, gatewayPort, m.port, local, natLease);
            if (r.ok)
            {
                m.lifetime = r.lifetime;
                const unsigned half = std::max(1u, m.lifetime / 2);
                m.nextRenew = after + std::chrono::seconds(half);
                renewFailures = 0;
            }
            else
            {
                renewFailures++;
                unsigned delay = renewFailures == 1 ? 60 : renewFailures == 2 ? 120 : std::max(1u, m.lifetime / 2);
                if (lease <= 10 && delay > 2)
                {
                    delay = 2;
                }
                fprintf(stderr, "ldn: router: could not renew %s with %s: %s; trying again in %u s\n",
                        PortName(m.port).c_str(), m.method == Mapping::PCP ? "PCP" : "NAT-PMP", r.why.c_str(), delay);
                m.nextRenew = after + std::chrono::seconds(delay);
            }
        }
    }
    {
        std::lock_guard<std::mutex> guard(state->stateLock);
        state->stopped = true;
    }
    bool allClosed = true;
    for (const Mapping & m : mine)
    {
        const bool ok = m.method == Mapping::PCP ? PcpDeleteAt(gateway, gatewayPort, m.port, local, m.nonce)
                                                 : NatPmpDeleteAt(gateway, gatewayPort, m.port, local);
        if (!ok)
        {
            allClosed = false;
            fprintf(stderr, "ldn: router: could not close %s with %s\n", PortName(m.port).c_str(),
                    m.method == Mapping::PCP ? "PCP" : "NAT-PMP");
        }
    }
    fprintf(stderr, "ldn: router: %s the PCP/NAT-PMP ports it opened\n", allClosed ? "closed" : "could not close all of");
    RestoreStop(g_signal != 0);
    if (g_signal)
    {
        {
            std::lock_guard<std::mutex> call(g_upnpCall);
            d3upnp::Stop();
        }
#ifndef _WIN32
        raise(g_signal);
#endif
    }
}

}  // namespace

void Start(const std::vector<Port> & ports, const std::string & description,
           std::function<void(const Outcome &)> done)
{
    Stop();
    std::lock_guard<std::mutex> lock(g_lock);
    g_stop = false;
    g_signal = 0;
    g_thread = new std::thread([ports, description, done]() { Run(ports, description, done); });
}

void Stop()
{
    static std::mutex stopLock;
    std::lock_guard<std::mutex> serial(stopLock);
    std::thread * t;
    {
        std::lock_guard<std::mutex> lock(g_lock);
        g_stop = true;
        t = g_thread;
        g_thread = nullptr;
    }
    g_wake.notify_all();
    if (t)
    {
        t->join();
        delete t;
    }
    std::lock_guard<std::mutex> call(g_upnpCall);
    d3upnp::Stop();
}

}  // namespace d3portmap
