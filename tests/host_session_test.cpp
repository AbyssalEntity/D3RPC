#include "host_session.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

#include <chrono>
#include <string>
#include <thread>

extern "C" const char * d3_mod_str(const char * name)
{
    if (strcmp(name, "host_url") == 0)
    {
        return getenv("TEST_HOST_URL") ? getenv("TEST_HOST_URL") : "";
    }
    if (strcmp(name, "host_key") == 0)
    {
        return getenv("TEST_HOST_KEY") ? getenv("TEST_HOST_KEY") : "";
    }
    if (strcmp(name, "host_invites") == 0)
    {
        return getenv("TEST_HOST_INVITES") ? getenv("TEST_HOST_INVITES") : "";
    }
    if (strcmp(name, "host_passcode") == 0)
    {
        return getenv("TEST_HOST_PASSCODE") ? getenv("TEST_HOST_PASSCODE") : "";
    }
    return "";
}

extern "C" int d3_mod_on(const char * name)
{
    const char * szValue = d3_mod_str(name);
    if (!szValue || !*szValue)
    {
        return 0;
    }
    return strcmp(szValue, "0") != 0 && strcmp(szValue, "-") != 0 &&
           strcasecmp(szValue, "off") != 0 && strcasecmp(szValue, "false") != 0;
}

extern "C" size_t d3_discord_user_id(char * szOut, size_t cbOut)
{
    const char * szUser = getenv("TEST_DISCORD_USER");
    if (!szOut || cbOut < 2)
    {
        return 0;
    }
    if (!szUser || !*szUser)
    {
        szOut[0] = 0;
        return 0;
    }
    size_t cb = strlen(szUser);
    if (cb >= cbOut)
    {
        cb = cbOut - 1;
    }
    memcpy(szOut, szUser, cb);
    szOut[cb] = 0;
    return cb;
}

static int s_bad;

static void Check(bool bOk, const char * szWhat)
{
    if (!bOk)
    {
        printf("FAIL: %s\n", szWhat);
        s_bad++;
    }
}

int main()
{
    D3HostSessionStart tStart = {"My Host", "192.0.2.5", 6112, "server-key", "fp-host", "pw"};
    D3HostSessionInfo tInfo = {};
    D3HostJoin tJoin = {};

    unsetenv("TEST_DISCORD_USER");
    Check(!d3_host_session_start(&tStart, &tInfo) &&
              strstr(tInfo.szError, "Discord is not running") != NULL,
          "start without Discord names the problem");
    Check(d3_host_session_active() == 0, "inactive before start");
    Check(!d3_host_session_join("GOOD", "", &tJoin) &&
              strstr(tJoin.szError, "Discord is not running") != NULL,
          "join without Discord names the problem");
    Check(!d3_host_session_join("", "", &tJoin) && strcmp(tJoin.szError, "type a join code") == 0,
          "empty join code is refused");

    setenv("TEST_DISCORD_USER", "246810121416182022", 1);
    const char * szOldUrl = getenv("TEST_HOST_URL");
    const std::string sUrl = szOldUrl ? szOldUrl : "";
    const char * szOldKey = getenv("TEST_HOST_KEY");
    const std::string sKey = szOldKey ? szOldKey : "";
    Check(d3_host_session_configured() == 1, "configured with host_url and host_key");

    unsetenv("TEST_HOST_URL");
    Check(d3_host_session_configured() == 0, "not configured without host_url");
    Check(!d3_host_session_start(&tStart, &tInfo) && strstr(tInfo.szError, "host_url") != NULL,
          "start without host_url names the setting");
    setenv("TEST_HOST_URL", sUrl.c_str(), 1);

    unsetenv("TEST_HOST_KEY");
    Check(d3_host_session_configured() == 0, "not configured without host_key");
    Check(!d3_host_session_start(&tStart, &tInfo) && strstr(tInfo.szError, "host_key") != NULL,
          "start without host_key names the setting");
    setenv("TEST_HOST_KEY", sKey.c_str(), 1);
    Check(d3_host_session_configured() == 1, "configured after both settings are set");

    Check(d3_host_session_start(&tStart, &tInfo) == 1, "start succeeds");
    Check(strcmp(tInfo.szSession, "sess-1") == 0, "start returns the session");
    Check(strcmp(tInfo.szCode, "ABC123") == 0, "start returns the code");
    Check(tInfo.nCodeExpires == 123456, "start returns the code expiry");
    Check(d3_host_session_active() == 1, "active after start");

    std::this_thread::sleep_for(std::chrono::milliseconds(2200));
    Check(d3_host_session_active() == 1, "active after the heartbeat thread runs");
    Check(d3_host_session_heartbeat() == 1, "manual heartbeat succeeds");

    Check(d3_host_session_join("GOOD", "", &tJoin) == 1, "join with a good code succeeds");
    Check(strcmp(tJoin.szName, "Hosty") == 0, "join returns the server name");
    Check(strcmp(tJoin.szAddress, "192.0.2.10") == 0, "join returns the address");
    Check(tJoin.nPort == 6112, "join returns the port");
    Check(strcmp(tJoin.szKey, "join-key") == 0, "join returns the key");
    Check(strcmp(tJoin.szFingerprint, "fp123") == 0, "join returns the fingerprint");
    Check(strcmp(tJoin.szPasscode, "join-pw") == 0, "join returns the passcode");
    Check(d3_host_session_join("NOPW", "", &tJoin) == 1, "join with no passcode succeeds");
    Check(strcmp(tJoin.szAddress, "192.0.2.10") == 0, "join with no passcode returns the address");
    Check(tJoin.szPasscode[0] == 0, "join with no passcode returns an empty passcode");
    Check(!d3_host_session_join("NOPE", "", &tJoin) &&
              strstr(tJoin.szError, "unknown code") != NULL,
          "join with an unknown code fails clearly");
    Check(!d3_host_session_join("BAD", "", &tJoin) &&
              strstr(tJoin.szError, "bad server details") != NULL,
          "join refuses control characters from the bot");
    Check(!d3_host_session_join("NOFP", "", &tJoin) &&
              strstr(tJoin.szError, "fingerprint") != NULL,
          "join refuses a missing fingerprint");
    Check(!d3_host_session_join("OFF", "", &tJoin) &&
              strcmp(tJoin.szError, "the host has invites off") == 0,
          "join explains when invites are off");

    d3_host_session_stop();
    Check(d3_host_session_active() == 0, "inactive after stop");
    Check(d3_host_session_heartbeat() == 0, "heartbeat is off after stop");

    setenv("TEST_HOST_INVITES", "0", 1);
    setenv("TEST_HOST_PASSCODE", "1", 1);
    Check(d3_host_session_start(&tStart, &tInfo) == 1, "start with invites off succeeds");
    d3_host_session_stop();
    d3_host_session_stop();
    Check(d3_host_session_active() == 0, "double stop is safe");

    setenv("TEST_HOST_INVITES", "1", 1);
    setenv("TEST_HOST_PASSCODE", "1", 1);
    Check(d3_host_session_start(&tStart, &tInfo) == 1, "start with passcode on succeeds");
    d3_host_session_stop();
    setenv("TEST_HOST_PASSCODE", "0", 1);
    Check(d3_host_session_start(&tStart, &tInfo) == 1, "start with passcode off succeeds");
    d3_host_session_stop();

    if (s_bad)
    {
        return 1;
    }
    printf("host session test: client ok\n");
    return 0;
}
