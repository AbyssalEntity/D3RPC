// An online server asks the home router to open its two ports (UPnP first, then PCP and
// NAT-PMP, portmap.h), so its owner need not forward them by hand; D3_SERVER_UPNP=0 leaves
// the router alone.
void OpenRouterPorts(uint16_t controlPort, uint16_t dataPort)
{
    const char * upnp = getenv("D3_SERVER_UPNP");
    if (upnp && strcmp(upnp, "0") == 0)
    {
        Log("router: not asked to open ports (D3_SERVER_UPNP=0); forward TCP %u and UDP %u yourself", controlPort, dataPort);
        return;
    }
    Log("router: asking it to open TCP %u and UDP %u (UPnP, PCP, NAT-PMP)", controlPort, dataPort);
    const std::string key = g_secureHost ? "#" + d3secure::Hex(g_serverPublic, 32) : std::string();
    d3portmap::Start({{true, controlPort}, {false, dataPort}}, "Diablo III server",
                     [controlPort, dataPort, key](const d3portmap::Outcome & o) {
                         if (!o.found)
                         {
                             Log("router: no router with UPnP, PCP or NAT-PMP answered; forward TCP %u and UDP %u to this computer yourself",
                                 controlPort, dataPort);
                             return;
                         }
                         uint16_t outsideControl = controlPort;
                         uint16_t outsideData = dataPort;
                         for (const d3portmap::Port & p : o.mapped)
                         {
                             if (p.tcp && p.port == controlPort)
                             {
                                 outsideControl = d3upnp::ExternalPort(p);
                             }
                             if (!p.tcp && p.port == dataPort)
                             {
                                 outsideData = d3upnp::ExternalPort(p);
                             }
                         }
                         if (!o.failures.empty())
                         {
                             Log("router: it refused %s; forward those to this computer (%s) yourself", o.failures.c_str(),
                                 o.localAddress.c_str());
                         }
                         if (!o.mapped.empty())
                         {
                             std::string opened;
                             for (const d3portmap::Port & p : o.mapped)
                             {
                                 opened += (opened.empty() ? "" : " and ") + std::string(p.tcp ? "TCP " : "UDP ") +
                                           std::to_string(p.port);
                                 const uint16_t outside = d3upnp::ExternalPort(p);
                                 if (outside != p.port)
                                 {
                                     opened += " (outside " + std::to_string(outside) + ")";
                                 }
                             }
                             Log("router: opened %s to %s; closed again when the server stops", opened.c_str(), o.localAddress.c_str());
                         }
                         if (o.publicAddress.empty())
                         {
                             Log("router: it did not give its public address; players use yours (search \"what is my IP\")");
                         }
                         else if (o.publicIsPrivate)
                         {
                             Log("router: its own internet address %s is private: another router, or your provider's NAT, is in "
                                 "front of it, and players cannot reach this server through it",
                                 o.publicAddress.c_str());
                         }
                         else
                         {
                             Log("router: players add %s:%u%s", o.publicAddress.c_str(), outsideControl, key.c_str());
                         }
                         {
                             std::lock_guard<std::recursive_mutex> lock(g_lock);
                             const uint16_t want = htons(outsideData);
                             if (g_state == State_AccessPointCreated && g_outsideDataPort != want)
                             {
                                 g_outsideDataPort = want;
                                 SendUpdate();
                             }
                         }
                     });
}
