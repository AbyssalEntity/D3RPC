// Opening an online server's ports on the home router with UPnP (docs/HOSTING.md), so its
// owner need not forward them by hand. Only a server that players reach over the internet
// (D3_SERVER_CODE or D3_SERVER_RELAY) asks; D3_SERVER_UPNP=0 turns it off.
//
// The router is found with SSDP (a multicast search on the local network); its description
// names the WANIPConnection (or WANPPPConnection) service, whose AddPortMapping maps each
// port to this computer for 20 minutes at a time, renewed while the server runs and removed
// when it stops. A WANIPConnection:2 router uses AddAnyPortMapping instead, so it may give
// a different outside port when the requested one is taken. GetExternalIPAddress gives the
// public address to tell players.

#include <stdint.h>

#include <functional>
#include <string>
#include <vector>

namespace d3upnp {

struct Port {
    bool tcp;
    uint16_t port;              // on this computer (and the outside port when externalPort is 0)
    uint16_t externalPort = 0;  // the outside port the router gave, or 0 for the same as port
};

// The outside port of a mapping: externalPort when the router gave one, else port.
inline uint16_t ExternalPort(const Port & p)
{
    return p.externalPort ? p.externalPort : p.port;
}

struct Url {
    std::string host;
    uint16_t port = 80;
    std::string path = "/";
};

// One router description found by SSDP, and our address on the interface that heard
// its answer.
struct Candidate {
    std::string location;       // router description URL
    std::string localAddress;   // our address on the interface that heard it
};

// What the router said, for the log.
struct Outcome {
    bool found = false;               // a router with UPnP answered
    std::string router;               // its description's address
    std::vector<Port> mapped;         // the ports it opened
    std::string failures;             // the ports it refused, and why
    std::string publicAddress;        // empty if it would not say
    bool publicIsPrivate = false;     // another router (or the provider's NAT) is in front
    // For renewing and removing them.
    Url control;
    std::string serviceType;
    std::string localAddress;
};

// Maps the ports on a thread of its own, renewing them until Stop; calls done with the
// first answer (from that thread), and calls changed again when a renewal changes or
// loses an outside port. Returns at once. D3_UPNP_RENEW_SECONDS changes the renewal
// interval, for the tests.
void Start(const std::vector<Port> & ports, const std::string & description,
           std::function<void(const Outcome &)> done,
           std::function<void(const Outcome &)> changed = nullptr);
// Removes the mappings (waits a few seconds at most).
void Stop();

// ---- The pieces, for tools/test_upnp.cpp ----

struct MappingEntry {
    std::string internalClient;
    uint16_t internalPort = 0;
    std::string description;
    unsigned lease = 0;
};

bool ParseUrl(const std::string & text, Url * out);
// The LOCATION of an SSDP answer, or empty.
std::string SsdpLocation(const std::string & answer);
// The control URL and service type of the first WAN connection service in a device
// description fetched from base.
bool FindService(const std::string & xml, const Url & base, Url * control, std::string * serviceType);
// One request's SOAP body.
std::string SoapBody(const std::string & serviceType, const std::string & action,
                     const std::vector<std::pair<std::string, std::string>> & arguments);
// An element's text in a reply (first match, namespace prefixes ignored), or empty.
std::string XmlValue(const std::string & xml, const std::string & name);
// The body of an HTTP reply, chunked or not; its status in *status.
bool HttpBody(const std::string & reply, int * status, std::string * body);
bool IsPrivate(const std::string & address);

// Everything after discovery against a router whose description is at location (the
// tests' fake router); ports mapped to localAddress (empty: the address that reaches the
// router).
Outcome MapAt(const std::string & location, const std::vector<Port> & ports, const std::string & description,
              const std::string & localAddress, unsigned lease);
// Tries every candidate in turn. Keeps the router that mapped the most ports (then one
// with a public, non-private address), removes partial mappings from the others, and stops
// early only when one router mapped every port and gave a public, non-private address.
Outcome MapCandidates(const std::vector<Candidate> & candidates, const std::vector<Port> & ports,
                      const std::string & description, unsigned lease);
bool UnmapAt(const Url & control, const std::string & serviceType, const std::vector<Port> & ports);
// Removes only maps that GetSpecificPortMappingEntry proves belong to this server. A port
// with no map is already gone. A port with another owner is left alone and put in lost;
// a port whose owner cannot be checked is left alone. Returns true when no owned map is left.
bool UnmapOwned(const Outcome & o, const std::string & description, const std::vector<Port> & ports,
                std::vector<Port> * lost = nullptr);
// Renews each given port once. failures gets the failed ports and reasons; lost gets the
// ports that belong to another computer now (never delete those). A port's externalPort is
// updated when the router gives a new outside port.
bool Renew(const Outcome & o, std::vector<Port> & ports, const std::string & description,
           unsigned lease, std::string * failures, std::vector<Port> * lost = nullptr);

}  // namespace d3upnp
