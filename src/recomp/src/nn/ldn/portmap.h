// Router port opening for an online server: UPnP first, then PCP and NAT-PMP on the
// default gateway (host-changes-plan.txt section 1). Only a server that players reach
// over the internet asks; D3_SERVER_UPNP=0 turns it off in ldn.cpp.
//
// d3upnp::Start() maps what it can and renews those mappings itself. For each port it
// did not map, this tries PCP on <gateway>:5351 UDP, then NAT-PMP on the same port.
// A mapping counts only when the router assigns the same outside port as the port on
// this computer. PCP and NAT-PMP mappings are renewed at half their lifetime and
// removed when Stop() runs.
#pragma once

#include <stdint.h>

#include <functional>
#include <string>
#include <vector>

#include "upnp.h"

namespace d3portmap {

using Port = d3upnp::Port;

// What the router did, for the log and for ldn.cpp.
struct Outcome {
    bool found = false;               // a router answered (UPnP, PCP or NAT-PMP)
    std::string router;               // its description address or gateway address
    std::vector<Port> mapped;         // the ports it opened
    std::string failures;             // the ports it refused, and why
    std::string publicAddress;        // empty if it would not say
    bool publicIsPrivate = false;     // another router (or the provider's NAT) is in front
    std::string localAddress;         // our address on the interface that reaches it
};

// One PCP or NAT-PMP mapping result. answered is true when the gateway sent a reply
// (even a refusal); false when it did not answer in time.
struct MapResult {
    bool ok = false;
    bool answered = false;
    uint16_t externalPort = 0;
    unsigned lifetime = 0;
    uint8_t nonce[12] = {};           // PCP nonce used for this mapping (zero for NAT-PMP)
    std::string why;
};

// Maps the ports on a thread of its own, renewing PCP and NAT-PMP mappings until Stop;
// calls done with the first answer (from that thread), and again when a UPnP renewal
// changes or loses an outside port. Returns at once.
void Start(const std::vector<Port> & ports, const std::string & description,
           std::function<void(const Outcome &)> done);
// Removes the PCP and NAT-PMP mappings and stops UPnP (waits a few seconds at most).
void Stop();

// ---- The pieces, for tools/test_portmap.cpp ----

// The IPv4 default gateway as "a.b.c.d", or empty when there is none.
std::string DefaultGatewayIpv4();

// One PCP MAP request to gateway:gatewayPort (usually 5351). localAddress is our IPv4
// address on that interface (empty: ask the system). lifetime is in seconds.
MapResult PcpMapAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                   const std::string & localAddress, const std::string & description,
                   unsigned lifetime, const uint8_t * nonce = nullptr);
// One NAT-PMP map request to gateway:gatewayPort. lifetime is the requested lease
// in seconds (Start() asks for 7200 s by default); the reply's granted lifetime is used.
MapResult NatPmpMapAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                      const std::string & localAddress, unsigned lifetime);
// Remove one PCP or NAT-PMP mapping (PCP lifetime 0; NAT-PMP suggested outside port 0).
bool PcpDeleteAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                 const std::string & localAddress, const uint8_t * nonce = nullptr);
bool NatPmpDeleteAt(const std::string & gateway, uint16_t gatewayPort, const Port & port,
                    const std::string & localAddress);

}  // namespace d3portmap
