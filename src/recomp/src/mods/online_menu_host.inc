// Host server menu helpers (added by the network glue overlay).
#ifdef D3_MOD_HOST_SERVER
enum HostAction {
    HOST_ACTION_NONE = 0,
    HOST_ACTION_START,
    HOST_ACTION_DETAILS,
    HOST_ACTION_EDIT,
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
    return state == D3_HOST_SERVER_READY ? 5 : 2;
}

Kind HostRowKind(int row, int state)
{
    if (state == D3_HOST_SERVER_READY)
    {
        return row < 3 ? KIND_HOST_SERVER : KIND_HOST_JOIN;
    }
    return row == 0 ? KIND_HOST_SERVER : KIND_HOST_JOIN;
}

int HostRowAction(int row, const D3HostServerInfo & info)
{
    if (info.state == D3_HOST_SERVER_READY)
    {
        switch (row)
        {
        case 0: return HOST_ACTION_DETAILS;
        case 1: return HOST_ACTION_EDIT;
        case 2: return HOST_ACTION_STOP;
        case 3: return HOST_ACTION_JOIN_LOCAL;
        case 4: return HOST_ACTION_JOIN_BOT;
        default: return HOST_ACTION_NONE;
        }
    }
    if (row == 0)
    {
        return (info.state == D3_HOST_SERVER_OFF || info.state == D3_HOST_SERVER_ERROR) ? HOST_ACTION_START
                                                                                       : HOST_ACTION_DETAILS;
    }
    return row == 1 ? HOST_ACTION_JOIN_BOT : HOST_ACTION_NONE;
}

const char * HostRowLabel(int row, const D3HostServerInfo & info)
{
    if (info.state == D3_HOST_SERVER_READY)
    {
        if (row == 0) return "Server details";
        if (row == 1) return "Edit server";
        if (row == 2) return "Stop online server";
        if (row == 3) return "Join this server on this PC";
        return "Join with bot code";
    }
    if (row == 0)
    {
        if (info.state == D3_HOST_SERVER_STARTING) return "Starting online server";
        if (info.state == D3_HOST_SERVER_STOPPING) return "Stopping online server";
        return "Host online server";
    }
    return "Join with bot code";
}

int HostActionAt(int index)
{
    D3HostServerInfo info;
    memset(&info, 0, sizeof info);
    D3HostServerStatus(&info);
    return HostRowAction(index - HostBase((int)g_list.size()), info);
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

std::string g_hostEditName;

bool HostEditInfo(D3HostServerInfo & info)
{
    memset(&info, 0, sizeof info);
    D3HostServerStatus(&info);
    if (info.state == D3_HOST_SERVER_READY)
    {
        return true;
    }
    Tell("Edit server", "The server is not live.", Button<Nothing>(), NULL);
    return false;
}

void OnHostEditPasscode(bool accepted, const char * text)
{
    if (!accepted)
    {
        return;
    }
    D3HostServerInfo info;
    if (!HostEditInfo(info))
    {
        return;
    }
    const std::string passcode = Clean(text);
    if (g_hostEditName == info.name && (passcode.empty() || passcode == info.passcode))
    {
        Tell("Edit server", "Nothing changed.", Button<Nothing>(), NULL);
        return;
    }
    char error[256] = "";
    if (!D3HostServerEdit(g.controller, g_hostEditName.c_str(), passcode.c_str(), error, sizeof error))
    {
        Tell("Cannot edit server", error[0] ? error : "Cannot change the server settings.", Button<Nothing>(), NULL);
        return;
    }
    Tell("Edit server", "The server is restarting with the new settings.", Button<Nothing>(), NULL);
}

void OnHostEditName(bool accepted, const char * text)
{
    if (!accepted)
    {
        return;
    }
    D3HostServerInfo info;
    if (!HostEditInfo(info))
    {
        return;
    }
    const std::string name = Clean(text);
    if (name.empty())
    {
        Tell("Edit server", "Type a server name.", Button<Nothing>(), NULL);
        return;
    }
    g_hostEditName = name;
    if (!D3TextPromptShow(g.controller, "Edit server",
                          "Type a new passcode, or leave it empty to keep the current one.", "", 64, true,
                          OnHostEditPasscode))
    {
        Tell("Edit server", "Cannot show the passcode dialog now.", Button<Nothing>(), NULL);
    }
}

void EditHostServer()
{
    D3HostServerInfo info;
    if (!HostEditInfo(info))
    {
        return;
    }
    g_hostEditName = info.name;
    if (!D3TextPromptShow(g.controller, "Edit server",
                          "Type the new server name. The server restarts and connected players are disconnected.",
                          info.name, 32, false, OnHostEditName))
    {
        Tell("Edit server", "Cannot show the server name dialog now.", Button<Nothing>(), NULL);
    }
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
    case HOST_ACTION_EDIT:
        EditHostServer();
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
