// Host session with the D3RPC board bot (host_url, host_key, host_invites, host_passcode).
// The host registers its server, sends a heartbeat every 30 seconds, and sends a stop
// notice when the server stops. A guest can fetch a server's details with a short code.
// The host sends a hashed owner tag instead of the Discord user id, and no router text.
// The passcode is sent only when host_passcode is on; it is off by default.
#ifndef D3_HOST_SESSION_H
#define D3_HOST_SESSION_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

struct D3HostSessionStart
{
    const char * szName;
    const char * szAddress;
    int nPort;
    const char * szKey;
    const char * szFingerprint;
    const char * szPasscode;
};

struct D3HostSessionInfo
{
    char szSession[65];
    char szCode[16];
    long long nCodeExpires;
    char szError[160];
};

struct D3HostJoin
{
    char szName[64];
    char szAddress[256];
    int nPort;
    char szKey[65];
    char szFingerprint[24];
    char szPasscode[128];
    char szError[160];
};

// Registers the server with the bot. Returns 1 on success and fills ptInfo.
// Discord must be running on this computer so the bot knows the Discord user id.
int d3_host_session_start(const struct D3HostSessionStart * ptStart, struct D3HostSessionInfo * ptInfo);

// Sends the stop notice and stops the heartbeat thread. Safe to call twice.
void d3_host_session_stop(void);

// Sends one heartbeat now. The background thread calls this every 30 seconds.
int d3_host_session_heartbeat(void);

// Guest side: fetches the server's details for a short join code. Returns 1 on success.
int d3_host_session_join(const char * szCode, const char * szUser, struct D3HostJoin * ptJoin);

// 1 when host_url and host_key are both set, so host sessions can work.
int d3_host_session_configured(void);

// 1 while a host session is registered.
int d3_host_session_active(void);

// Reserved for a game update hook; does nothing today.
void d3_host_session_poll(void);

#ifdef __cplusplus
}
#endif

#endif
