// Headless server control (D3_HEADLESS_HOST): a small thread reads stdin lines. On
// "stop" or end of file (the parent closed the pipe because it died), it closes the
// router's ports, says "server: stopped", and asks the game to exit through its normal
// path. Every other exit also closes the router's ports through d3_at_quit.
#include "server_control.h"

#include "nn/ldn/portmap.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <atomic>
#include <string>
#include <thread>

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#else
#include <sys/stat.h>
#include <unistd.h>
#endif

extern "C" void D3ModRequestExit();
extern "C" void d3_at_quit(void (*handler)(void));

namespace {

std::atomic<bool> g_started(false);

void StopPorts()
{
    d3portmap::Stop();
}

bool IsStopLine(const char * line)
{
    if (!line)
    {
        return false;
    }
    std::string text(line);
    while (!text.empty() && (text[text.size() - 1] == '\n' || text[text.size() - 1] == '\r' ||
                             text[text.size() - 1] == ' ' || text[text.size() - 1] == '\t'))
    {
        text.erase(text.size() - 1);
    }
    return text == "stop";
}

}  // namespace

void D3ServerControlStart()
{
    if (g_started.exchange(true))
    {
        return;
    }
    d3_at_quit(StopPorts);
#ifdef _WIN32
    const DWORD inputType = GetFileType(GetStdHandle(STD_INPUT_HANDLE));
    if (inputType != FILE_TYPE_PIPE && inputType != FILE_TYPE_CHAR)
    {
        return;     // no pipe or terminal: nothing can send "stop"
    }
#else
    struct stat st;
    if (fstat(STDIN_FILENO, &st) != 0 || (!S_ISFIFO(st.st_mode) && !S_ISSOCK(st.st_mode) && !isatty(STDIN_FILENO)))
    {
        return;     // /dev/null, a plain file or a closed stdin: no parent pipe to close
    }
#endif
    std::thread([]() {
        char line[256];
        for (;;)
        {
            if (!std::fgets(line, sizeof line, stdin))
            {
                break;
            }
            if (IsStopLine(line))
            {
                break;
            }
        }
        d3portmap::Stop();
        std::fputs("server: stopped\n", stderr);
        std::fflush(stderr);
        D3ModRequestExit();
    }).detach();
}
