// Host server menu helpers (added by the network glue overlay).
#ifdef D3_MOD_HOST_SERVER
enum HostAction {
    HOST_ACTION_NONE = 0,
    HOST_ACTION_START,
    HOST_ACTION_DETAILS,
    HOST_ACTION_STOP,
    HOST_ACTION_JOIN_LOCAL,
    HOST_ACTION_JOIN_BOT,
};

int HostBase(int n)
{
    return n + (n > 0 ? 2 : 1);
}

int HostRows(int state)
{
    return state == D3_HOST_SERVER_READY ? 4 : 2;
}

int HostActionAt(int index)
{
    D3HostServerInfo info;
    memset(&info, 0, sizeof info);
    D3HostServerStatus(&info);
    const int base = HostBase((int)g_list.size());
    if (info.state == D3_HOST_SERVER_READY)
    {
        if (index == base) return HOST_ACTION_DETAILS;
        if (index == base + 1) return HOST_ACTION_STOP;
        if (index == base + 2) return HOST_ACTION_JOIN_LOCAL;
        if (index == base + 3) return HOST_ACTION_JOIN_BOT;
    }
    else
    {
        if (index == base)
        {
            return (info.state == D3_HOST_SERVER_OFF || info.state == D3_HOST_SERVER_ERROR) ? HOST_ACTION_START
                                                                                           : HOST_ACTION_DETAILS;
        }
        if (index == base + 1) return HOST_ACTION_JOIN_BOT;
    }
    return HOST_ACTION_NONE;
}

void ShowHostDetails()
{
    D3HostServerInfo info;
    memset(&info, 0, sizeof info);
    D3HostServerStatus(&info);
    std::string msg;
    const char * state = info.state == D3_HOST_SERVER_READY ? "ready"
                        : info.state == D3_HOST_SERVER_STARTING ? "starting"
                        : info.state == D3_HOST_SERVER_STOPPING ? "stopping" : "off";
    msg += "State: " + std::string(state) + "\n";
    msg += "Name: " + std::string(info.name[0] ? info.name : "(not set)") + "\n";
    msg += "Public address: " + std::string(info.publicAddress[0] ? info.publicAddress : "(not known)") + "\n";
    msg += "Local address: " + std::string(info.localAddress[0] ? info.localAddress : "(not known)") + "\n";
    msg += "Fingerprint: " + std::string(info.fingerprint[0] ? info.fingerprint : "(not known)") + "\n";
    msg += "Passcode: " + std::string(info.passcode[0] ? info.passcode : "(not set)") + "\n";
    if (info.joinCode[0])
    {
        msg += "Join code: " + std::string(info.joinCode) + "\n";
    }
    if (info.router[0])
    {
        msg += "Router: " + std::string(info.router) + "\n";
    }
    if (info.error[0])
    {
        msg += "Error: " + std::string(info.error) + "\n";
    }
    Tell("Server details", msg, Button<Nothing>(), NULL);
}

void OnBotTrust(const UIID &);
void OnBotCode(bool accepted, const char * text);

void StartHostAction()
{
    const int action = g.pendingHostAction;
    g.pendingHostAction = HOST_ACTION_NONE;
    switch (action)
    {
    case HOST_ACTION_START:
        if (!D3HostServerStart(g.controller))
        {
            D3HostServerInfo info;
            memset(&info, 0, sizeof info);
            D3HostServerStatus(&info);
            Tell("Cannot host", info.error[0] ? info.error : "Cannot start the online server.", Button<Nothing>(), NULL);
        }
        break;
    case HOST_ACTION_DETAILS:
        ShowHostDetails();
        break;
    case HOST_ACTION_STOP:
        D3HostServerStop();
        Tell("Online server", "The online server stopped.", Button<Nothing>(), NULL);
        break;
    case HOST_ACTION_JOIN_LOCAL:
        if (!D3HostServerJoin(g.controller))
        {
            D3HostServerInfo info;
            memset(&info, 0, sizeof info);
            D3HostServerStatus(&info);
            Tell("Cannot join", info.error[0] ? info.error : "Cannot join this server.", Button<Nothing>(), NULL);
        }
        else
        {
            Tell("Online", "Connecting to this server on this PC...", Button<Nothing>(), NULL);
        }
        break;
    case HOST_ACTION_JOIN_BOT:
        if (!D3TextPromptShow(g.controller, "Join with bot code",
                              "Type the short join code from the server's owner.", "", 16, false, OnBotCode))
        {
            fprintf(stderr, "online: cannot ask for the bot join code now\n");
        }
        break;
    default:
        break;
    }
}

void OnBotTrust(const UIID &)
{
    g.address = g_botAddress;
    g.passcode = g_botPasscode;
    g.editing = -1;
    g.probing = false;
    if (g.passcode.empty())
    {
        AskPasscode();
        return;
    }
    StartCheck();
}

void OnBotCode(bool accepted, const char * text)
{
    if (!accepted)
    {
        return;
    }
    const std::string code = Clean(text);
    if (code.empty())
    {
        return;
    }
    D3HostJoin join;
    memset(&join, 0, sizeof join);
    if (!d3_host_session_join(code.c_str(), NULL, &join))
    {
        Tell("Join with bot code", join.szError[0] ? join.szError : "Cannot get the server details.", Button<Nothing>(),
             NULL);
        return;
    }
    char portText[16];
    snprintf(portText, sizeof portText, "%d", join.nPort);
    const std::string address = std::string(join.szAddress) + ":" + portText + "#" + join.szKey;
    g_botAddress = address;
    g_botPasscode = join.szPasscode;
    g_list = Load();
    int at = -1;
    for (size_t i = 0; i < g_list.size(); i++)
    {
        if (Shown(g_list[i].address) == Shown(address))
        {
            at = (int)i;
            break;
        }
    }
    if (at >= 0)
    {
        const size_t hash = g_list[at].address.find('#');
        const std::string oldKey = hash == std::string::npos ? std::string() : g_list[at].address.substr(hash + 1);
        if (!oldKey.empty() && oldKey != join.szKey)
        {
            Tell("Server key changed",
                 "The server at " + Shown(address) + " is not the one you trusted before. Its key's fingerprint is now " +
                     std::string(join.szFingerprint) + ". The server was refused.",
                 Button<Nothing>(), NULL);
            return;
        }
        if (!oldKey.empty())
        {
            g.address = address;
            g.passcode = join.szPasscode;
            g.editing = at;
            g.probing = false;
            if (g.passcode.empty())
            {
                AskPasscode();
            }
            else
            {
                StartCheck();
            }
            return;
        }
    }
    const NotificationCallback kCancel = Button<Nothing>();
    Tell("New server",
         "This is the first visit to " + Shown(address) + ". Its key's fingerprint is " + std::string(join.szFingerprint) +
             ". Check it with the server's owner. Trust this server?",
         Button<OnBotTrust>(), &kCancel);
}
#endif
