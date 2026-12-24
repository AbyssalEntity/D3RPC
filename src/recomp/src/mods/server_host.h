// Host and join an online server from the game's Network Settings (D3_MOD_HOST_SERVER).
// The game starts the headless server copy as a hidden child process, reads its ldn:
// lines for the join details, and can join it through 127.0.0.1. See
// host-changes-plan.txt section 3.
#pragma once

#ifdef __cplusplus
extern "C" {
#endif

enum {
    D3_HOST_SERVER_OFF = 0,
    D3_HOST_SERVER_STARTING,
    D3_HOST_SERVER_READY,
    D3_HOST_SERVER_STOPPING,
    D3_HOST_SERVER_ERROR,
};

struct D3HostServerInfo {
    int state;
    int port;
    char name[64];
    char publicAddress[160];   // address:port#key, when the router gave one
    char localAddress[64];     // this computer's address on the router's network
    char fingerprint[24];      // XXXX-XXXX-XXXX-XXXX
    char passcode[128];        // for the game UI only; never write it to a log
    char joinCode[16];         // bot join code, when the host session is registered
    char router[512];          // router result or error, for the details screen
    char error[256];           // why start or join failed
};

// Starts the server. If the name or passcode file is missing, asks for it with the
// game's text dialog first. Returns 1 when the start is under way, 0 on an error.
int D3HostServerStart(int controllerIndex);

// Changes the live server's name or passcode and restarts it. An empty passcode keeps
// the current one. Returns 1 on success; on failure writes why to szError and returns 0.
int D3HostServerEdit(int controllerIndex, const char * name, const char * passcode, char * szError, int nErrorSize);

// Stops the server: writes "stop" to its stdin, waits up to 10 seconds, then ends it.
void D3HostServerStop();

// Call every frame while the Network Settings dialog is open. Checks the child process
// and the local join check.
void D3HostServerPoll();

// Fills out with the current state and details. Returns 1 when filled.
int D3HostServerStatus(struct D3HostServerInfo * out);

// Stops the server if it is running. Safe to call twice and from exit handlers.
void D3HostServerShutdown();

// Joins this computer's own server through 127.0.0.1. Returns 1 when the check starts.
int D3HostServerJoin(int controllerIndex);

#ifdef __cplusplus
}
#endif
